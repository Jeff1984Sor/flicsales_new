"""Fluxos de trabalho (T01–T03): definição, conflitos, execução idempotente, decisões, distribuição, tarefas e
permissões. Critérios de aceite do lado de fluxos: AC01, AC11, AC12, AC13, AC14, AC16, AC17, AC20."""

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.core.db import hoje
from app.core.models import Usuario
from app.domain import fluxos as dom
from app.modules.comercial import servico_playbook
from app.modules.comercial.models import Atividade, Etapa, Funil, Oportunidade, PlaybookAplicacao, Proposta
from app.modules.financeiro.models import Cobranca, Titulo
from app.modules.financeiro.tarefas import varrer_titulos_vencidos
from app.modules.nucleo.models import Empresa, Pessoa
from app.modules.orquestracao import fluxos_servico as srv
from app.modules.orquestracao.fluxos_seed import FLUXO_DISCOVERY, semear_fluxos
from app.modules.orquestracao.models import Fluxo, FluxoExecucao
from tests.conftest import auth, criar_usuario, entrar
from tests.orquestracao.conftest import token

API = "/api/orquestracao/fluxos"


def _token_novo(client, login: str) -> dict:
    return auth(entrar(client, login).json()["access_token"])


def _u(db, login: str) -> Usuario:
    return db.scalar(select(Usuario).where(Usuario.login == login))


def _funil(db):
    f = db.scalar(select(Funil).where(Funil.nome == "Serviços B2B"))
    etapas = {e.nome: e for e in db.scalars(select(Etapa).where(Etapa.funil_id == f.id))}
    return f, etapas


def _fluxo(db, nome: str) -> Fluxo:
    return db.scalar(select(Fluxo).where(Fluxo.nome == nome))


def _criar_e_ativar(client, h, corpo: dict) -> dict:
    r = client.post(API, json=corpo, headers=h)
    assert r.status_code == 201, r.text
    r = client.post(f"{API}/{r.json()['id']}/ativar", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _execucoes(db, **filtro) -> list[FluxoExecucao]:
    db.expire_all()
    q = select(FluxoExecucao)
    for k, v in filtro.items():
        q = q.where(getattr(FluxoExecucao, k) == v)
    return list(db.scalars(q.order_by(FluxoExecucao.id)))


def _tarefas(db, exe_id: int) -> list[Atividade]:
    db.expire_all()
    return list(db.scalars(select(Atividade).where(Atividade.fluxo_execucao_id == exe_id).order_by(Atividade.id)))


# ================================================================================================ definição (AC01)
def test_ac01_criar_e_recuperar_nas_tres_aplicacoes(client, demo, gestor):
    db = demo
    marina, francine, fin = _u(db, "marina"), _u(db, "francine"), _u(db, "fin")
    funil, etapas = _funil(db)
    corpos = [
        {"nome": "Aprovar descontos", "modelo": "aprovacao", "aplicacao": "comercial",
         "config": {"comercial": {"regra": {"desconto_pct": "5"}, "responsavel_id": marina.id,
                                  "tarefa": "Aprovar desconto de {{empresa}}", "prazo_dias": 1}}},
        {"nome": "Aprovar pagamentos", "modelo": "aprovacao", "aplicacao": "financeiro",
         "config": {"financeiro": {"regra": {"valor_limite": "3000"}, "responsavel_id": francine.id,
                                   "tarefa": "Aprovar pagamento de {{empresa}}", "prazo_dias": 1}}},
        {"nome": "Próximas ações", "modelo": "tarefa", "aplicacao": "geral",
         "config": {"comercial": {"regra": {"funil_id": funil.id, "etapa_id": etapas["Negociação"].id},
                                  "tarefa": "Confirmar próximos passos com {{empresa}}", "prazo_dias": 2,
                                  "playbook": {"modo": "automatico"}},
                    "financeiro": {"regra": {"atraso_minimo_dias": 1}, "responsavel_id": fin.id,
                                   "tarefa": "Revisar cobrança de {{empresa}}", "prazo_dias": 2,
                                   "playbook": {"modo": "automatico"}}}},
    ]
    ids = []
    for c in corpos:
        r = client.post(API, json=c, headers=gestor)
        assert r.status_code == 201, r.text
        assert r.json()["situacao"] == "rascunho" and r.json()["versao"] == 1
        ids.append(r.json()["id"])
    for i, c in zip(ids, corpos, strict=True):
        o = client.get(f"{API}/{i}", headers=gestor).json()
        assert (o["nome"], o["modelo"], o["aplicacao"]) == (c["nome"], c["modelo"], c["aplicacao"])
        assert set(o["config"]) == set(dom.ramos(c["aplicacao"]))
    geral = client.get(f"{API}/{ids[2]}", headers=gestor).json()
    assert geral["config"]["financeiro"]["responsavel_id"] == fin.id
    assert geral["config"]["financeiro"]["playbook"]["modo"] == "nenhum"  # ramo financeiro sem roteiro comercial
    assert geral["config"]["comercial"]["responsavel"] == "registro"
    assert geral["frase"]["regra"].startswith("Comercial: Etapa: Negociação")
    # lista filtrada pela aplicação
    lista = client.get(API, params={"aplicacao": "geral"}, headers=gestor).json()
    assert [f["id"] for f in lista["itens"]] == [ids[2]]
    assert lista["pode_criar"] == {"comercial": True, "financeiro": True, "geral": True}
    # auditoria da criação
    r = client.get("/api/auditoria", params={"entidade": "fluxo"}, headers=gestor)
    assert r.status_code == 200


def test_validacoes_400_e_422(client, demo, gestor):
    db = demo
    r = client.post(API, json={"nome": "X", "modelo": "aprovacao", "aplicacao": "comercial",
                               "config": {"comercial": {"regra": {"desconto_pct": "150"}}}}, headers=gestor)
    assert r.status_code == 400 and "entre 0 e 100" in r.json()["detail"]
    r = client.post(API, json={"nome": "X", "modelo": "magica", "aplicacao": "comercial"}, headers=gestor)
    assert r.status_code == 422
    r = client.post(API, json={"nome": "  ", "modelo": "revisao", "aplicacao": "comercial"}, headers=gestor)
    assert r.status_code == 400 and r.json()["detail"] == "Informe o nome do fluxo."
    # rascunho incompleto salva; ativar exige tudo
    r = client.post(API, json={"nome": "Incompleto", "modelo": "aprovacao", "aplicacao": "financeiro"}, headers=gestor)
    assert r.status_code == 201
    r = client.post(f"{API}/{r.json()['id']}/ativar", headers=gestor)
    assert r.status_code == 400 and "limite" in r.json()["detail"]
    # responsável sem alçada/acesso: Fernanda (Financeiro) não aprova pagamentos
    r = client.post(API, json={"nome": "Pagamentos", "modelo": "aprovacao", "aplicacao": "financeiro", "config": {
        "financeiro": {"regra": {"valor_limite": "100"}, "responsavel_id": _u(db, "fin").id, "tarefa": "x",
                       "prazo_dias": 1}}}, headers=gestor)
    assert r.status_code == 400 and "não está ativo ou não tem acesso" in r.json()["detail"]
    # variável não permitida
    r = client.post(API, json={"nome": "T", "modelo": "revisao", "aplicacao": "comercial",
                               "config": {"comercial": {"tarefa": "Ligar {{cpf}}"}}}, headers=gestor)
    assert r.status_code == 400 and "{{cpf}}" in r.json()["detail"]


def test_conferir_mostra_frase_e_conflitos_sem_gravar(client, demo, gestor):
    db = demo
    marina, lucas = _u(db, "marina"), _u(db, "lucas")
    base = {"modelo": "distribuicao", "aplicacao": "comercial"}
    _criar_e_ativar(client, gestor, {**base, "nome": "Leads do site", "config": {"comercial": {
        "regra": {"origem": "Site"}, "participantes": [marina.id, lucas.id], "tarefa": "Contato com {{contato}}",
        "prazo_dias": 1}}})
    corpo = {**base, "nome": "Todos os leads", "config": {"comercial": {
        "regra": {"origem": "Todas"}, "participantes": [lucas.id], "tarefa": "Contato", "prazo_dias": 1}}}
    antes = db.scalar(select(func.count(Fluxo.id)))
    r = client.post(f"{API}/conferir", json=corpo, headers=gestor)
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["valido"] and not o["pode_ativar"]
    assert o["conflitos"][0]["fluxo_nome"] == "Leads do site"
    assert "Todas" in o["conflitos"][0]["motivo"]
    assert o["frase"]["regra"] == "Todas as origens"
    assert db.scalar(select(func.count(Fluxo.id))) == antes
    # ativar o conflitante é recusado e aponta qual fluxo revisar
    novo = client.post(API, json=corpo, headers=gestor).json()
    r = client.post(f"{API}/{novo['id']}/ativar", headers=gestor)
    assert r.status_code == 400 and "Pause “Leads do site”" in r.json()["detail"]
    # Evento não conflita com Site
    corpo["config"]["comercial"]["regra"]["origem"] = "Evento"
    assert client.post(f"{API}/conferir", json=corpo, headers=gestor).json()["pode_ativar"]
    # conferir inválido devolve o erro sem 400
    corpo["config"]["comercial"]["prazo_dias"] = 40
    o = client.post(f"{API}/conferir", json=corpo, headers=gestor).json()
    assert not o["valido"] and "0 a 30" in o["erro"]


# ================================================================================================ permissões (AC20)
def test_ac20_permissoes_no_servidor(client, demo, gestor, comercial, financeiro):
    db = demo
    semear_fluxos(db)
    db.commit()
    corpo = {"nome": "X", "modelo": "revisao", "aplicacao": "comercial"}
    # Comercial e Financeiro padrão veem, mas não configuram
    assert client.post(API, json=corpo, headers=comercial).status_code == 403
    assert client.get(API, headers=comercial).status_code == 200
    f = _fluxo(db, "Aprovar pagamentos acima de R$ 3.000")
    assert client.post(f"{API}/{f.id}/pausar", headers=financeiro).status_code == 403
    # o Comercial não enxerga fluxo só do Financeiro (nem por URL direta)
    nomes = [x["nome"] for x in client.get(API, headers=comercial).json()["itens"]]
    assert "Aprovar pagamentos acima de R$ 3.000" not in nomes and FLUXO_DISCOVERY in nomes
    assert client.get(f"{API}/{f.id}", headers=comercial).status_code == 404
    # perfil sem a permissão de fluxos
    criar_usuario(db, "Somente leitura", email="leitor@x.com")
    h = _token_novo(client, "leitor")
    assert client.get(API, headers=h).status_code == 403
    assert client.get(f"{API}/pendencias", headers=h).status_code == 403
    # Geral exige configurar os dois módulos: perfil com fluxos.editar + só comercial
    from app.core.models import PerfilAcesso

    p = PerfilAcesso(nome="Gestão comercial", permissoes=["orquestracao.fluxos.ver", "orquestracao.fluxos.editar",
                                                          "comercial.recursos.ver", "comercial.recursos.editar",
                                                          "comercial.atividades.ver"])
    db.add(p)
    db.commit()
    gc = criar_usuario(db, "Somente leitura", email="gc@x.com")
    gc.perfil_acesso_id = p.id
    db.commit()
    h = _token_novo(client, "gc")
    r = client.post(API, json={**corpo, "aplicacao": "geral"}, headers=h)
    assert r.status_code == 403 and "dois módulos" in r.json()["detail"]
    assert client.post(API, json=corpo, headers=h).status_code == 201
    assert client.post(API, json={**corpo, "aplicacao": "financeiro"}, headers=h).status_code == 403


def test_404(client, demo, gestor):
    assert client.get(f"{API}/9999", headers=gestor).status_code == 404
    assert client.get(f"{API}/execucoes/9999", headers=gestor).status_code == 404
    assert client.post(f"{API}/execucoes/9999/decidir", json={"acao": "aprovar"}, headers=gestor).status_code == 404
    assert client.post(f"{API}/9999/ativar", headers=gestor).status_code == 404
    assert client.post(f"{API}/simular", json={"fluxo_id": 9999, "modulo": "comercial", "objeto_id": 1},
                       headers=gestor).status_code == 404


def test_modelos_e_opcoes(client, demo, gestor):
    m = client.get(f"{API}/modelos", headers=gestor).json()
    assert [x["modelo"] for x in m] == ["revisao", "aprovacao", "distribuicao", "tarefa"]
    apr = next(x for x in m if x["modelo"] == "aprovacao")
    assert apr["areas"]["comercial"]["quando"] == "Proposta encaminhada para aprovação"
    assert apr["areas"]["financeiro"]["quando"] == "Pagamento encaminhado para aprovação"
    assert not apr["areas"]["financeiro"]["aceita_playbook"]
    o = client.get(f"{API}/opcoes", headers=gestor).json()
    nomes_aprov = [p["nome"] for p in o["pessoas"]["aprovacao_financeira"]]
    assert "Francine Alves" in nomes_aprov and "Fernanda Souza" not in nomes_aprov
    assert o["calendario"].startswith("Calendário: segunda a sexta")
    assert "Todas" in o["origens"]


# ================================================================================================ tarefa comercial
def test_exemplo_horizonte_tarefa_com_playbook(client, demo, gestor, comercial):
    """Seção 13, passo 1: execução e tarefa para Marina com o roteiro da etapa e consulta exigida."""
    db = demo
    semear_fluxos(db)
    db.commit()
    op = db.scalar(select(Oportunidade).where(Oportunidade.titulo == "Diagnóstico estratégico"))
    exes = _execucoes(db, objeto_tipo="oportunidade", objeto_id=op.id)
    assert len(exes) == 1 and exes[0].situacao == "tarefa_criada"
    [t] = _tarefas(db, exes[0].id)
    marina = _u(db, "marina")
    assert t.assunto == "Consultar playbook e preparar discovery de Horizonte Gestão"
    assert t.responsavel_id == marina.id and t.modulo == "comercial" and t.oportunidade_id == op.id
    assert t.playbook_versao_id and t.playbook_aplicacao_id and t.exige_consulta
    assert t.prazo == dom.somar_dias_uteis(hoje(), 2)
    ap = db.get(PlaybookAplicacao, t.playbook_aplicacao_id)
    assert ap.oportunidade_id == op.id and ap.playbook_versao_id == t.playbook_versao_id
    db.refresh(op)
    assert op.proxima_acao == t.assunto and op.proxima_acao_prazo == t.prazo
    # semear de novo não duplica (idempotente)
    semear_fluxos(db)
    db.commit()
    assert len(_execucoes(db, objeto_tipo="oportunidade", objeto_id=op.id)) == 1
    # detalhe da execução visto pela Marina (tarefas geradas + histórico)
    d = client.get(f"{API}/execucoes/{exes[0].id}", headers=comercial).json()
    assert d["tarefas"][0]["playbook_aplicacao_id"] == ap.id and d["tarefas"][0]["exige_consulta"]
    assert any("Roteiro indicado: Discovery consultivo" in h["texto"] for h in d["historico"])
    assert d["fluxo_versao"] == 1 and d["situacao_rotulo"] == "Tarefa criada"


def test_ac13_ac14_reentrega_e_nova_entrada_na_etapa(client, demo):
    db = demo
    semear_fluxos(db)
    db.commit()
    op = db.scalar(select(Oportunidade).where(Oportunidade.titulo == "Diagnóstico estratégico"))
    [exe] = _execucoes(db, objeto_tipo="oportunidade", objeto_id=op.id)
    # AC13: mesma ocorrência entregue de novo → mesma execução, sem nova tarefa
    de_novo = srv.disparar(db, evento="etapa_entrada", modulo="comercial", objeto_tipo="oportunidade",
                           objeto_id=op.id, ocorrencia=exe.ocorrencia)
    db.commit()
    assert [e.id for e in de_novo] == [exe.id]
    assert len(_tarefas(db, exe.id)) == 1
    tarefas_op = db.scalar(select(func.count(Atividade.id)).where(Atividade.oportunidade_id == op.id,
                                                                  Atividade.fluxo_execucao_id.is_not(None)))
    assert tarefas_op == 1
    # AC14: nova entrada legítima na mesma etapa → nova execução, nova tarefa e nova aplicação; a anterior fica
    entrada = servico_playbook.registrar_entrada_etapa(db, op, usuario_id=None)
    [nova] = srv.disparar(db, evento="etapa_entrada", modulo="comercial", objeto_tipo="oportunidade",
                          objeto_id=op.id, ocorrencia=entrada.ocorrencia)
    db.commit()
    assert nova.id != exe.id
    t1, t2 = _tarefas(db, exe.id)[0], _tarefas(db, nova.id)[0]
    assert t1.playbook_aplicacao_id != t2.playbook_aplicacao_id
    assert db.get(PlaybookAplicacao, t2.playbook_aplicacao_id).entrada_id == entrada.id
    assert t1.status == "pendente"


def test_mudar_etapa_pela_api_dispara_tarefa_da_etapa(client, demo, gestor):
    """Integração com o Comercial: mover a oportunidade para Negociação aciona o ramo comercial do fluxo Geral."""
    db = demo
    semear_fluxos(db)
    db.commit()
    funil, etapas = _funil(db)
    op = db.scalar(select(Oportunidade).where(Oportunidade.titulo == "Diagnóstico estratégico"))
    r = client.patch(f"/api/comercial/oportunidades/{op.id}", json={"etapa_id": etapas["Negociação"].id},
                     headers=gestor)
    assert r.status_code == 200, r.text
    geral = _fluxo(db, "Próximas ações no Comercial e Financeiro")
    [exe] = _execucoes(db, fluxo_id=geral.id, objeto_id=op.id)
    assert exe.modulo == "comercial"
    [t] = _tarefas(db, exe.id)
    assert t.assunto == "Confirmar próximos passos com Horizonte Gestão" and t.exige_consulta is False


def test_ac17_roteiro_exigido_ausente_vira_excecao_e_e_tratado(client, demo, gestor):
    db = demo
    funil, etapas = _funil(db)
    _criar_e_ativar(client, gestor, {"nome": "Tarefa na proposta", "modelo": "tarefa", "aplicacao": "comercial",
                                     "config": {"comercial": {
                                         "regra": {"funil_id": funil.id, "etapa_id": etapas["Proposta"].id},
                                         "tarefa": "Revisar {{oportunidade}}", "prazo_dias": 1,
                                         "playbook": {"modo": "automatico"}, "exigir_consulta": True}}})
    op = db.scalar(select(Oportunidade).where(Oportunidade.etapa_id == etapas["Proposta"].id))
    entrada = servico_playbook.registrar_entrada_etapa(db, op, usuario_id=None)
    [exe] = srv.disparar(db, evento="etapa_entrada", modulo="comercial", objeto_tipo="oportunidade",
                         objeto_id=op.id, ocorrencia=entrada.ocorrencia)
    db.commit()
    assert exe.situacao == "excecao" and "Roteiro exigido não encontrado" in exe.motivo
    assert _tarefas(db, exe.id) == []
    pend = client.get(f"{API}/pendencias", headers=gestor).json()
    assert exe.id in [p["id"] for p in pend]
    # reprocessar sem resolver a configuração continua recusando, sem perder a entrada
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "reprocessar"}, headers=gestor)
    assert r.status_code == 400 and "Roteiro" in r.json()["detail"]


# ================================================================================================ distribuição
def test_ac12_distribui_tres_leads_em_alternancia(client, demo, gestor):
    db = demo
    semear_fluxos(db)
    db.commit()
    funil, _ = _funil(db)
    marina, lucas = _u(db, "marina"), _u(db, "lucas")
    resultados = []
    for nome, empresa in (("Beatriz Rocha", "Brisa Consultoria"), ("Diego Lima", "Conecta Serviços"),
                          ("Lara Mendes", "Órbita Tecnologia")):
        p = Pessoa(nome=nome, emails=[], telefones=[], campos_custom={})
        db.add(p)
        db.commit()
        r = client.post("/api/comercial/oportunidades", json={
            "titulo": f"Lead {nome}", "funil_id": funil.id, "empresa_nome": empresa, "contato_id": p.id,
            "origem": "Site"}, headers=gestor)
        assert r.status_code == 201, r.text
        db.expire_all()
        op = db.get(Oportunidade, r.json()["id"])
        resultados.append((op, db.get(Pessoa, p.id)))
    assert [op.responsavel_id for op, _ in resultados] == [marina.id, lucas.id, marina.id]
    assert [c.responsavel_id for _, c in resultados] == [marina.id, lucas.id, marina.id]
    dist = _fluxo(db, "Distribuir leads do site")
    exes = _execucoes(db, fluxo_id=dist.id)
    assert [e.situacao for e in exes] == ["distribuido"] * 3
    for (op, contato), exe in zip(resultados, exes, strict=True):
        [t] = _tarefas(db, exe.id)
        assert t.responsavel_id == op.responsavel_id and t.oportunidade_id == op.id
        assert t.assunto == f"Fazer primeiro contato com {contato.nome} · {db.get(Empresa, op.empresa_id).nome}"
    # AC13: reprocessar a mesma ocorrência recupera a atribuição anterior, sem nova tarefa nem nova distribuição
    op1 = resultados[0][0]
    again = srv.disparar(db, evento="lead_recebido", modulo="comercial", objeto_tipo="oportunidade",
                         objeto_id=op1.id, ocorrencia=exes[0].ocorrencia, dados={"origem": "Site"})
    db.commit()
    assert [e.id for e in again] == [exes[0].id]
    assert len(_execucoes(db, fluxo_id=dist.id)) == 3 and len(_tarefas(db, exes[0].id)) == 1
    db.refresh(dist)
    assert dist.estado["comercial"]["ultimo_id"] == marina.id
    # indicadores
    ind = client.get(API, headers=gestor).json()["indicadores"]
    assert ind["registros_distribuidos"] >= 3 and ind["tarefas_geradas"] >= 3


def test_ac17_sem_participante_elegivel_vira_excecao_e_atribuir_trata(client, demo, gestor):
    db = demo
    semear_fluxos(db)
    marina, lucas = _u(db, "marina"), _u(db, "lucas")
    marina.ativo, lucas.ativo = False, False
    db.commit()
    op = db.scalar(select(Oportunidade).where(Oportunidade.titulo == "Diagnóstico estratégico"))
    [exe] = srv.disparar(db, evento="lead_recebido", modulo="comercial", objeto_tipo="oportunidade", objeto_id=op.id,
                         ocorrencia="lead-teste-1", dados={"origem": "Site"})
    db.commit()
    assert exe.situacao == "excecao" and "Sem responsável elegível" in exe.motivo and exe.responsavel_atual_id is None
    pend = client.get(f"{API}/pendencias", headers=gestor).json()
    p = next(x for x in pend if x["id"] == exe.id)
    assert p["acoes"] == ["reprocessar", "atribuir"] and p["pode_decidir"]
    lucas.ativo = True
    db.commit()
    francine = _u(db, "francine")
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "atribuir", "responsavel_id": francine.id},
                    headers=gestor)
    assert r.status_code == 200, r.text
    assert r.json()["situacao"] == "distribuido" and r.json()["responsavel_atual_id"] == francine.id
    assert r.json()["tarefas"][0]["responsavel_id"] == francine.id
    assert any(h["acao"] == "excecao" for h in r.json()["historico"])  # a entrada e o histórico ficam


def test_distribuicao_e_ac11_ramo_financeiro_do_geral(client, demo, gestor, financeiro):
    """Título vencido: o ramo financeiro do fluxo Geral cria tarefa no Financeiro, sem playbook comercial."""
    db = demo
    semear_fluxos(db)
    db.commit()
    fin = _u(db, "fin")
    emp = db.scalar(select(Empresa).where(Empresa.nome == "Horizonte Gestão"))
    t = Titulo(direcao="receber", empresa_id=emp.id, descricao="Parcela vencida", vencimento=hoje() - timedelta(days=3),
               valor_original=Decimal("1500.00"), saldo=Decimal("1500.00"), status="aberto", responsavel_id=fin.id)
    db.add(t)
    db.commit()
    assert varrer_titulos_vencidos(db, hoje()) >= 1
    geral = _fluxo(db, "Próximas ações no Comercial e Financeiro")
    [exe] = _execucoes(db, fluxo_id=geral.id, objeto_tipo="titulo", objeto_id=t.id)
    assert exe.modulo == "financeiro" and exe.situacao == "tarefa_criada"
    [tarefa] = _tarefas(db, exe.id)
    assert tarefa.modulo == "financeiro" and tarefa.titulo_id == t.id and tarefa.responsavel_id == fin.id
    assert tarefa.assunto == "Revisar cobrança de Horizonte Gestão"
    assert tarefa.playbook_versao_id is None and tarefa.playbook_aplicacao_id is None and not tarefa.exige_consulta
    db.refresh(t)
    assert t.saldo == Decimal("1500.00")  # nada de baixa
    # rodar o worker de novo não duplica
    varrer_titulos_vencidos(db, hoje())
    assert len(_execucoes(db, fluxo_id=geral.id, objeto_tipo="titulo", objeto_id=t.id)) == 1
    # Financeiro › Tarefas: lista e concluir fecha a execução
    r = client.get("/api/financeiro/tarefas", headers=financeiro)
    assert r.status_code == 200
    item = next(x for x in r.json()["itens"] if x["id"] == tarefa.id)
    assert item["fluxo_nome"] == geral.nome and item["titulo_descricao"] == "Parcela vencida"
    assert client.get(f"/api/financeiro/tarefas/{tarefa.id}", headers=financeiro).json()["id"] == tarefa.id
    r = client.post(f"/api/financeiro/tarefas/{tarefa.id}/concluir", json={"resultado": "Cliente prometeu pagar"},
                    headers=financeiro)
    assert r.status_code == 200 and r.json()["status"] == "concluida" and r.json()["concluida_por_id"] == fin.id
    db.expire_all()
    assert db.get(FluxoExecucao, exe.id).situacao == "concluido"
    r = client.post(f"/api/financeiro/tarefas/{tarefa.id}/concluir", json={}, headers=financeiro)
    assert r.status_code == 400 and "já foi concluída" in r.json()["detail"]


def test_distribuicao_financeira_cria_cobranca(client, demo, gestor):
    db = demo
    fin = _u(db, "fin")
    _criar_e_ativar(client, gestor, {"nome": "Distribuir cobranças", "modelo": "distribuicao",
                                     "aplicacao": "financeiro", "config": {"financeiro": {
                                         "regra": {"atraso_minimo_dias": 2}, "participantes": [fin.id],
                                         "forma": "menor_carteira", "tarefa": "Contatar {{empresa}}",
                                         "prazo_dias": 1}}})
    emp = db.scalar(select(Empresa).where(Empresa.nome == "Horizonte Gestão"))
    novo = Titulo(direcao="receber", empresa_id=emp.id, descricao="Vence ontem", vencimento=hoje() - timedelta(days=1),
                  valor_original=Decimal("900"), saldo=Decimal("900"), status="aberto", responsavel_id=fin.id)
    velho = Titulo(direcao="receber", empresa_id=emp.id, descricao="Atrasado", vencimento=hoje() - timedelta(days=5),
                   valor_original=Decimal("700"), saldo=Decimal("700"), status="aberto", responsavel_id=fin.id)
    db.add_all([novo, velho])
    db.commit()
    varrer_titulos_vencidos(db, hoje())
    f = _fluxo(db, "Distribuir cobranças")
    assert _execucoes(db, fluxo_id=f.id, objeto_id=novo.id) == []  # atraso mínimo ainda não atingido
    [exe] = _execucoes(db, fluxo_id=f.id, objeto_id=velho.id)
    cob = db.scalar(select(Cobranca).where(Cobranca.titulo_id == velho.id))
    assert exe.situacao == "distribuido" and cob.responsavel_id == fin.id and cob.situacao == "em_acompanhamento"
    db.refresh(velho)
    assert velho.saldo == Decimal("700.00") and velho.valor_original == Decimal("700.00")


# ================================================================================================ aprovação financeira
def _titulo_pagar(client, h, db, valor="4200.00") -> dict:
    emp = db.scalar(select(Empresa).where(Empresa.nome == "Espaço Compartilhado"))
    r = client.post("/api/financeiro/titulos", json={
        "direcao": "pagar", "empresa_id": emp.id, "descricao": "Aluguel", "vencimento": str(hoje() + timedelta(days=5)),
        "valor_original": valor, "responsavel_id": _u(db, "fin").id, "rascunho": False,
        "aprovacao": "pendente"}, headers=h)  # sem aprovação por padrão desde 30/12/2026: o fluxo só roda se pedirem
    assert r.status_code == 201, r.text
    return r.json()


def test_aprovacao_financeira_e_ac16_dados_alterados(client, demo, gestor, financeiro):
    db = demo
    semear_fluxos(db)
    db.commit()
    t = _titulo_pagar(client, financeiro, db)
    [exe] = _execucoes(db, objeto_tipo="titulo", objeto_id=t["id"])
    francine = _u(db, "francine")
    assert exe.situacao == "aguardando_aprovacao" and exe.responsavel_atual_id == francine.id
    # quem não é o responsável não decide (403), nem por URL direta
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "aprovar", "revisao": exe.objeto_revisao},
                    headers=financeiro)
    assert r.status_code == 403
    # título abaixo do limite não entra; igual ao limite também não (maior que estrito)
    t2 = _titulo_pagar(client, financeiro, db, valor="3000.00")
    assert _execucoes(db, objeto_tipo="titulo", objeto_id=t2["id"]) == []
    # AC16: o valor muda depois do encaminhamento → decisão com a revisão antiga é interrompida
    revisao_antiga = exe.objeto_revisao
    r = client.patch(f"/api/financeiro/titulos/{t['id']}", json={"valor_original": "4500.00"}, headers=financeiro)
    assert r.status_code == 200, r.text
    assert len(_execucoes(db, objeto_tipo="titulo", objeto_id=t["id"])) == 1  # mesma solicitação aberta
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "aprovar", "revisao": revisao_antiga},
                    headers=gestor)
    assert r.status_code == 409
    atual = r.json()["revisao_atual"]
    assert atual and atual != revisao_antiga and "mudou" in r.json()["detail"]
    d = client.get(f"{API}/execucoes/{exe.id}", headers=gestor).json()
    assert d["situacao"] == "aguardando_aprovacao" and d["objeto_revisao"] == atual
    assert any(h["acao"] == "dados_alterados" for h in d["historico"])
    # decisão com a versão atual vale: aprovado, tarefa de programação, saldo intacto
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "aprovar", "revisao": atual}, headers=gestor)
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["situacao"] == "aprovado" and o["decidido_por_id"] == francine.id
    [tarefa] = o["tarefas"]
    assert tarefa["assunto"].startswith("Programar pagamento · Aluguel") and tarefa["modulo"] == "financeiro"
    assert tarefa["titulo_id"] == t["id"] and tarefa["responsavel_id"] == _u(db, "fin").id
    db.expire_all()
    tit = db.get(Titulo, t["id"])
    assert tit.aprovacao == "aprovado" and tit.saldo == Decimal("4500.00")
    # decidir de novo: ação não se aplica
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "aprovar", "revisao": atual}, headers=gestor)
    assert r.status_code == 400


def test_aprovar_pela_tela_aprovacoes_fecha_a_execucao(client, demo, gestor, financeiro):
    db = demo
    semear_fluxos(db)
    db.commit()
    t = _titulo_pagar(client, financeiro, db)
    r = client.post(f"/api/financeiro/titulos/{t['id']}/aprovar", headers=gestor)
    assert r.status_code == 200, r.text
    [exe] = _execucoes(db, objeto_tipo="titulo", objeto_id=t["id"])
    assert exe.situacao == "aprovado"
    assert any("decidido em Aprovações" in h["texto"] for h in exe.historico)
    assert [a.assunto.split(" · ")[0] for a in _tarefas(db, exe.id)] == ["Programar pagamento"]


def test_ajustes_e_reprovar_exigem_motivo(client, demo, gestor, financeiro):
    db = demo
    semear_fluxos(db)
    db.commit()
    t = _titulo_pagar(client, financeiro, db)
    [exe] = _execucoes(db, objeto_tipo="titulo", objeto_id=t["id"])
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "reprovar", "revisao": exe.objeto_revisao},
                    headers=gestor)
    assert r.status_code == 400 and "motivo" in r.json()["detail"]
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "ajustes", "motivo": "Confira o vencimento",
                                                               "revisao": exe.objeto_revisao}, headers=gestor)
    assert r.status_code == 200
    o = r.json()
    assert o["situacao"] == "em_ajustes" and o["responsavel_atual_id"] == _u(db, "fin").id
    assert o["motivo"] == "Confira o vencimento" and o["acoes"] == ["reenviar"]
    # o responsável do título corrige e reenvia → volta para a Francine
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "reenviar"}, headers=financeiro)
    assert r.status_code == 200, r.text
    assert r.json()["situacao"] == "aguardando_aprovacao"
    assert r.json()["responsavel_atual_id"] == _u(db, "francine").id


# ================================================================================================ aprovação comercial
def _proposta(db, desconto="10") -> Proposta:
    op = db.scalar(select(Oportunidade).where(Oportunidade.titulo == "Expansão de operação"))
    versao = (db.scalar(select(func.max(Proposta.versao)).where(Proposta.oportunidade_id == op.id)) or 0) + 1
    p = Proposta(titulo="Expansão", oportunidade_id=op.id, empresa_id=op.empresa_id, versao=versao, escopo="Escopo",
                 quantidade=Decimal("1"), preco_unitario=Decimal("20000"), desconto_pct=Decimal(desconto),
                 validade=hoje() + timedelta(days=15), condicao="à vista", responsavel_id=_u(db, "lucas").id,
                 status="em_aprovacao", justificativa_desconto="Volume", total=Decimal("18000"), itens=[])
    db.add(p)
    db.commit()
    return p


def test_aprovacao_comercial_vertice(client, demo, gestor, comercial):
    db = demo
    semear_fluxos(db)
    db.commit()
    p = _proposta(db)
    [exe] = srv.disparar(db, evento="proposta_aprovacao", modulo="comercial", objeto_tipo="proposta", objeto_id=p.id,
                         ocorrencia=f"proposta{p.id}-1")
    db.commit()
    marina, lucas = _u(db, "marina"), _u(db, "lucas")
    assert exe.situacao == "aguardando_aprovacao" and exe.responsavel_atual_id == marina.id
    h_lucas = token(client, "lucas")
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "aprovar", "revisao": exe.objeto_revisao},
                    headers=h_lucas)
    assert r.status_code == 403
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "aprovar", "revisao": exe.objeto_revisao},
                    headers=comercial)
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["situacao"] == "aprovado"
    [tarefa] = o["tarefas"]
    assert tarefa["assunto"] == "Enviar proposta aprovada para Vértice Serviços"
    assert tarefa["responsavel_id"] == lucas.id and tarefa["oportunidade_id"] == p.oportunidade_id
    db.expire_all()
    assert db.get(Proposta, p.id).status == "aprovada_internamente"
    # desconto igual ao limite não pede aprovação (“maior que” é estrito)
    p5 = _proposta(db, desconto="5")
    assert srv.disparar(db, evento="proposta_aprovacao", modulo="comercial", objeto_tipo="proposta",
                        objeto_id=p5.id, ocorrencia=f"proposta{p5.id}-1") == []


def test_aprovacao_comercial_ajustes_volta_ao_vendedor_e_reenvio_reabre(client, demo, comercial):
    db = demo
    semear_fluxos(db)
    db.commit()
    p = _proposta(db)
    [exe] = srv.disparar(db, evento="proposta_aprovacao", modulo="comercial", objeto_tipo="proposta", objeto_id=p.id,
                         ocorrencia=f"proposta{p.id}-a")
    db.commit()
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "ajustes", "motivo": "Reduza o desconto",
                                                               "revisao": exe.objeto_revisao}, headers=comercial)
    assert r.status_code == 200, r.text
    assert r.json()["situacao"] == "em_ajustes" and r.json()["responsavel_atual_id"] == _u(db, "lucas").id
    db.expire_all()
    p = db.get(Proposta, p.id)
    assert p.status == "rascunho"
    # vendedor encaminha de novo (nova ocorrência) → a mesma solicitação reabre para a Marina
    p.status = "em_aprovacao"
    db.commit()
    [de_novo] = srv.disparar(db, evento="proposta_aprovacao", modulo="comercial", objeto_tipo="proposta",
                             objeto_id=p.id, ocorrencia=f"proposta{p.id}-b")
    db.commit()
    assert de_novo.id == exe.id and de_novo.situacao == "aguardando_aprovacao"
    assert de_novo.responsavel_atual_id == _u(db, "marina").id
    # reprovar encerra com motivo
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "reprovar", "motivo": "Sem margem",
                                                               "revisao": de_novo.objeto_revisao}, headers=comercial)
    assert r.status_code == 200 and r.json()["situacao"] == "reprovado" and r.json()["tarefas"] == []


def test_ac16_proposta_com_nova_versao_interrompe_decisao(client, demo, comercial):
    db = demo
    semear_fluxos(db)
    db.commit()
    p = _proposta(db)
    [exe] = srv.disparar(db, evento="proposta_aprovacao", modulo="comercial", objeto_tipo="proposta", objeto_id=p.id,
                         ocorrencia=f"proposta{p.id}-x")
    db.commit()
    rev = exe.objeto_revisao
    p.desconto_pct, p.total = Decimal("12"), Decimal("17600")
    db.commit()
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "aprovar", "revisao": rev}, headers=comercial)
    assert r.status_code == 409
    db.expire_all()
    assert db.get(Proposta, p.id).status == "em_aprovacao"  # nada aplicado sobre o conteúdo desatualizado


# ================================================================================================ revisão de cadastro
def test_revisao_de_cadastro_pelo_nucleo(client, demo, gestor):
    db = demo
    semear_fluxos(db)
    f = _fluxo(db, "Revisar cadastros incompletos")
    db.commit()
    assert client.post(f"{API}/{f.id}/ativar", headers=gestor).status_code == 200
    h_lucas = token(client, "lucas")
    r = client.post("/api/nucleo/empresas", json={"nome": "Nova Cliente Ltda"}, headers=h_lucas)
    assert r.status_code == 201, r.text
    emp_id = r.json()["id"]
    [exe] = _execucoes(db, objeto_tipo="empresa", objeto_id=emp_id)
    assert exe.situacao == "aguardando_revisao" and exe.modulo == "comercial"
    # salvar de novo sem mudança não abre outra revisão
    client.patch(f"/api/nucleo/empresas/{emp_id}", json={"segmento": "Serviços"}, headers=h_lucas)
    assert len(_execucoes(db, objeto_tipo="empresa", objeto_id=emp_id)) == 1
    # concluir sem e-mail financeiro é recusado; ajustes devolve ao responsável do cadastro
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "concluir", "revisao": exe.objeto_revisao},
                    headers=gestor)
    assert r.status_code == 400 and "e-mail financeiro" in r.json()["detail"]
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "ajustes", "motivo": "Falta o e-mail",
                                                               "revisao": exe.objeto_revisao}, headers=gestor)
    assert r.json()["situacao"] == "em_ajustes" and r.json()["responsavel_atual_id"] == _u(db, "lucas").id
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "reenviar",
                                                               "email_financeiro": "financeiro@nova.com.br"},
                    headers=h_lucas)
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["situacao"] == "aguardando_revisao" and o["responsavel_atual_id"] == _u(db, "francine").id
    r = client.post(f"{API}/execucoes/{exe.id}/decidir", json={"acao": "concluir", "revisao": o["revisao_atual"]},
                    headers=gestor)
    assert r.status_code == 200 and r.json()["situacao"] == "revisado"
    db.expire_all()
    assert db.get(Empresa, emp_id).email_financeiro == "financeiro@nova.com.br"


# ================================================================================================ versões, pausa e simulação
def test_pausar_e_nova_versao_preservam_execucoes(client, demo, gestor):
    db = demo
    semear_fluxos(db)
    db.commit()
    f = _fluxo(db, FLUXO_DISCOVERY)
    op = db.scalar(select(Oportunidade).where(Oportunidade.titulo == "Diagnóstico estratégico"))
    [exe] = _execucoes(db, fluxo_id=f.id)
    cfg = dict(f.config)
    cfg["comercial"] = {**cfg["comercial"], "prazo_dias": 3}
    r = client.patch(f"{API}/{f.id}", json={"config": cfg}, headers=gestor)
    assert r.status_code == 200 and r.json()["versao"] == 2
    d = client.get(f"{API}/execucoes/{exe.id}", headers=gestor).json()
    assert d["fluxo_versao"] == 1 and d["config_usada"]["prazo_dias"] == 2
    r = client.post(f"{API}/{f.id}/pausar", headers=gestor)
    assert r.status_code == 200 and r.json()["situacao"] == "pausado"
    assert client.post(f"{API}/{f.id}/pausar", headers=gestor).status_code == 400
    entrada = servico_playbook.registrar_entrada_etapa(db, op, usuario_id=None)
    assert srv.disparar(db, evento="etapa_entrada", modulo="comercial", objeto_tipo="oportunidade", objeto_id=op.id,
                        ocorrencia=entrada.ocorrencia) == []
    db.commit()
    # reativar com a mesma definição não cria versão nova
    r = client.post(f"{API}/{f.id}/ativar", headers=gestor)
    assert r.status_code == 200 and r.json()["versao"] == 2


def test_simular_nao_grava(client, demo, gestor, comercial):
    db = demo
    semear_fluxos(db)
    db.commit()
    f = _fluxo(db, "Distribuir leads do site")
    op = db.scalar(select(Oportunidade).where(Oportunidade.titulo == "Diagnóstico estratégico"))
    antes = (db.scalar(select(func.count(FluxoExecucao.id))), db.scalar(select(func.count(Atividade.id))),
             db.scalar(select(func.count(PlaybookAplicacao.id))))
    r = client.post(f"{API}/simular", json={"fluxo_id": f.id, "modulo": "comercial", "objeto_id": op.id},
                    headers=gestor)
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["simulacao"] and not o["gravado"]
    assert not o["atende"] and "Origem do lead" in o["motivo"]  # a Horizonte veio de Evento
    fd = _fluxo(db, FLUXO_DISCOVERY)
    o = client.post(f"{API}/simular", json={"fluxo_id": fd.id, "modulo": "comercial", "objeto_id": op.id},
                    headers=gestor).json()
    assert o["atende"] and o["responsavel_nome"] == "Marina Costa"
    assert o["tarefa"] == "Consultar playbook e preparar discovery de Horizonte Gestão"
    assert o["playbook"]["nome"] == "Discovery consultivo" and o["exige_consulta"]
    assert o["prazo"] == dom.somar_dias_uteis(hoje(), 2).isoformat()
    db.expire_all()
    depois = (db.scalar(select(func.count(FluxoExecucao.id))), db.scalar(select(func.count(Atividade.id))),
              db.scalar(select(func.count(PlaybookAplicacao.id))))
    assert depois == antes
    # módulo fora da aplicação e permissão
    r = client.post(f"{API}/simular", json={"fluxo_id": fd.id, "modulo": "financeiro", "objeto_id": 1},
                    headers=gestor)
    assert r.status_code == 400
    assert client.post(f"{API}/simular", json={"fluxo_id": fd.id, "modulo": "comercial", "objeto_id": op.id},
                       headers=comercial).status_code == 403


def test_historico_paginado_e_visibilidade_por_modulo(client, demo, gestor, comercial, financeiro):
    db = demo
    semear_fluxos(db)
    db.commit()
    _titulo_pagar(client, financeiro, db)
    r = client.get(f"{API}/execucoes", params={"por_pagina": 1}, headers=gestor).json()
    assert r["total"] >= 2 and len(r["itens"]) == 1
    # o Comercial não vê execuções do Financeiro; o Financeiro não vê as do Comercial
    mods_c = {e["modulo"] for e in client.get(f"{API}/execucoes", headers=comercial).json()["itens"]}
    mods_f = {e["modulo"] for e in client.get(f"{API}/execucoes", headers=financeiro).json()["itens"]}
    assert mods_c == {"comercial"} and mods_f == {"financeiro"}
    exe_fin = client.get(f"{API}/execucoes", headers=financeiro).json()["itens"][0]
    assert client.get(f"{API}/execucoes/{exe_fin['id']}", headers=comercial).status_code == 404


def test_tarefas_financeiras_permissao_e_404(client, demo, comercial, financeiro):
    assert client.get("/api/financeiro/tarefas", headers=financeiro).status_code == 200
    assert client.post("/api/financeiro/tarefas/9999/concluir", json={}, headers=financeiro).status_code == 404
    assert client.get("/api/financeiro/tarefas/9999", headers=financeiro).status_code == 404
    # o Comercial vê títulos, mas não edita: concluir tarefa financeira é 403
    assert client.post("/api/financeiro/tarefas/1/concluir", json={}, headers=comercial).status_code == 403
    r = client.get("/api/financeiro/tarefas", params={"situacao": "qualquer"}, headers=financeiro)
    assert r.status_code == 422


@pytest.mark.parametrize("aplicacao", ["comercial", "financeiro"])
def test_disparar_nunca_quebra_quem_chamou(demo, aplicacao, monkeypatch):
    """Falha inesperada dentro do fluxo vira execução em exceção; a gravação de quem disparou segue."""
    db = demo
    semear_fluxos(db)
    db.commit()

    def explode(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(srv, "avaliar", explode)
    op = db.scalar(select(Oportunidade).where(Oportunidade.titulo == "Diagnóstico estratégico"))
    exes = srv.disparar(db, evento="lead_recebido", modulo="comercial", objeto_tipo="oportunidade", objeto_id=op.id,
                        ocorrencia=f"lead-boom-{aplicacao}", dados={"origem": "Site"})
    db.commit()
    assert [e.situacao for e in exes] == ["excecao"]
    assert exes[0].motivo == "Falha ao processar a entrada. Tente novamente."
