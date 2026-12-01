"""Playbooks versionados (T04), card da etapa (T05), aplicação do roteiro (T06) e tarefas (T07).

Spec Workflows/Playbooks 01/12/2026 — AC02–AC10, AC15, AC18, AC19 do lado do Comercial. Onde o percurso depende do
workflow (B-Fluxos), a tarefa vinculada é criada direto no teste, como o fluxo faria.
"""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app import seed
from app.core.db import hoje
from app.modules.comercial import servico_playbook as spb
from app.modules.comercial.models import (
    Atividade,
    OportunidadeEtapaEntrada,
    Playbook,
    PlaybookAplicacao,
    PlaybookVersao,
)
from tests.comercial.conftest import _cab, etapa, funil_demo, oportunidade, usuario

API = "/api/comercial"
MSG_CONSULTA = "Confirme a consulta ao playbook indicado antes de concluir esta tarefa."


@pytest.fixture
def disparos(monkeypatch):
    """Chamadas a fluxos_servico.disparar (o B-Fluxos implementa; aqui só conferimos os pontos de encaixe)."""
    chamadas: list[dict] = []

    def falso(db, **kw):
        chamadas.append(kw)
        return []

    monkeypatch.setattr("app.modules.orquestracao.fluxos_servico.disparar", falso)
    return chamadas


def _discovery(db) -> Playbook:
    return db.scalar(select(Playbook).where(Playbook.nome == seed.PLAYBOOK_DEMO))


def _tarefa_do_fluxo(db, *, exige=True, assunto="Consultar playbook e preparar discovery de Horizonte Gestão"):
    """O que o workflow "Orientar discovery com playbook" faz: entrada da ocorrência + aplicação + tarefa vinculada."""
    op = oportunidade(db, "Diagnóstico estratégico")
    marina = usuario(db, "marina")
    entrada = spb.registrar_entrada_etapa(db, op, usuario_id=None, ocorrencia=f"teste-op{op.id}-discovery")
    versao = spb.versao_ativa(db, op.funil_id, op.etapa_id)
    apl = spb.obter_ou_criar_aplicacao(db, op, entrada, versao)
    t = Atividade(assunto=assunto, tipo="tarefa", responsavel_id=marina.id, empresa_id=op.empresa_id,
                  oportunidade_id=op.id, prazo=hoje() + timedelta(days=2), origem="automacao", modulo="comercial",
                  playbook_versao_id=versao.id, playbook_aplicacao_id=apl.id, exige_consulta=exige)
    db.add(t)
    db.commit()
    return op, apl, t


# ================================================================================================ serviço (assinatura fixa)
def test_servico_entrada_versao_e_aplicacao_idempotentes(demo):
    db = demo
    op = oportunidade(db, "Diagnóstico estratégico")
    assert spb.entrada_atual(db, op) is None  # oportunidade anterior à 0011
    e1 = spb.registrar_entrada_etapa(db, op, usuario_id=None, ocorrencia="evt-1")
    assert spb.registrar_entrada_etapa(db, op, usuario_id=None, ocorrencia="evt-1").id == e1.id  # reentrega
    assert spb.entrada_atual(db, op).id == e1.id
    e2 = spb.registrar_entrada_etapa(db, op, usuario_id=None)  # sem ocorrência: nova entrada legítima
    assert e2.id != e1.id and spb.entrada_atual(db, op).id == e2.id
    v = spb.versao_ativa(db, op.funil_id, op.etapa_id)
    assert v.nome == "Discovery consultivo" and v.versao == 1 and len(v.criterios) == 3
    assert spb.versao_ativa(db, op.funil_id, etapa(db, "Proposta").id) is None
    assert spb.versao_ativa(db, None, None) is None
    a1 = spb.obter_ou_criar_aplicacao(db, op, e2, v)
    assert spb.obter_ou_criar_aplicacao(db, op, e2, v).id == a1.id  # oportunidade e tarefa compartilham
    assert spb.obter_ou_criar_aplicacao(db, op, e1, v).id != a1.id  # outra entrada = outro contexto (AC14)


def test_seed_do_playbook_e_idempotente(demo):
    seed.semear(demo, hoje())
    assert demo.scalar(select(func.count()).select_from(Playbook).where(Playbook.nome == seed.PLAYBOOK_DEMO)) == 1
    p = _discovery(demo)
    v = spb.versao_atual(demo, p)
    assert (p.etapa_id, p.ativo, p.versao) == (etapa(demo, "Discovery").id, True, 1)
    assert [c["id"] for c in v.criterios] == ["c1", "c2", "c3"] and len(v.perguntas) == 4
    assert v.proxima_acao == "Agendar validação do diagnóstico com o decisor" and v.objecoes


# ================================================================================================ T04 — catálogo
def test_playbook_criar_com_listas_e_conflito_de_ativo(client, gestor, leitura, demo):
    f, disc, prop = funil_demo(demo), etapa(demo, "Discovery"), etapa(demo, "Proposta")
    corpo = {"nome": "Discovery técnico", "funil_id": f.id, "etapa_id": disc.id, "objetivo": "Mapear a operação",
             "perguntas": ["Quais sistemas usam?"], "criterios": [{"texto": "Sistemas mapeados"}],
             "proxima_acao": "Agendar demonstração"}
    # AC15: outro roteiro ativo na mesma etapa → conflito apontado antes de salvar
    r = client.post(f"{API}/playbooks", headers=gestor, json=corpo)
    assert r.status_code == 400 and "Discovery consultivo" in r.json()["detail"]
    # pausado pode ser salvo; ativar depois volta a apontar o conflito
    r = client.post(f"{API}/playbooks", headers=gestor, json={**corpo, "ativo": False})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["situacao"] == "pausado" and p["versao"] == 1 and p["criterios"] == [{"id": "c1",
                                                                                   "texto": "Sistemas mapeados"}]
    assert p["responsavel_nome"] == "Francine Alves" and p["versao_autor_nome"] == "Francine Alves"
    r = client.patch(f"{API}/playbooks/{p['id']}", headers=gestor, json={"ativo": True})
    assert r.status_code == 400 and "Discovery consultivo" in r.json()["detail"]
    # mudar o vínculo para uma etapa livre e ativar: ok (nova versão, porque mudou o vínculo)
    r = client.patch(f"{API}/playbooks/{p['id']}", headers=gestor, json={"etapa_id": prop.id, "ativo": True})
    assert r.status_code == 200, r.text
    assert r.json()["situacao"] == "ativo" and r.json()["versao"] == 2 and r.json()["etapa_nome"] == "Proposta"
    # validações (400 com mensagem) e 422
    r = client.post(f"{API}/playbooks", headers=gestor, json={**corpo, "ativo": False, "etapa_id": None})
    assert r.status_code == 400 and r.json()["detail"].startswith("Escolha a etapa")
    r = client.post(f"{API}/playbooks", headers=gestor, json={**corpo, "ativo": False, "criterios": []})
    assert r.status_code == 400 and "pelo menos um critério" in r.json()["detail"]
    r = client.post(f"{API}/playbooks", headers=gestor, json={**corpo, "ativo": False, "proxima_acao": " "})
    assert r.status_code == 400 and "próxima ação sugerida" in r.json()["detail"]
    outro_funil = client.post(f"{API}/funis", headers=gestor, json={"nome": "Parcerias", "etapas": ["A", "B"]}).json()
    r = client.post(f"{API}/playbooks", headers=gestor, json={**corpo, "ativo": False,
                                                              "etapa_id": outro_funil["etapas"][0]["id"]})
    assert r.status_code == 400 and r.json()["detail"] == "A etapa não pertence ao funil escolhido."
    assert client.post(f"{API}/playbooks", headers=gestor, json={"nome": ""}).status_code == 422
    # permissão e 404
    assert client.post(f"{API}/playbooks", headers=leitura, json=corpo).status_code == 403
    assert client.patch(f"{API}/playbooks/{p['id']}", headers=leitura, json={"ativo": False}).status_code == 403
    assert client.get(f"{API}/playbooks/{p['id']}", headers=leitura).status_code == 200
    assert client.get(f"{API}/playbooks/999", headers=gestor).status_code == 404
    assert client.patch(f"{API}/playbooks/999", headers=gestor, json={"ativo": False}).status_code == 404
    assert client.get(f"{API}/playbooks/999/versoes", headers=gestor).status_code == 404


def test_versionamento_preserva_conteudo_e_ids(client, gestor, demo):
    p = _discovery(demo)
    r = client.get(f"{API}/playbooks/{p.id}", headers=gestor).json()
    assert r["versao"] == 1 and r["uso"]["oportunidades_na_etapa"] == 1
    # pausar/ativar e trocar responsável não geram versão
    r = client.patch(f"{API}/playbooks/{p.id}", headers=gestor,
                     json={"responsavel_id": usuario(demo, "marina").id})
    assert r.json()["versao"] == 1 and r.json()["responsavel_nome"] == "Marina Costa"
    # editar um critério e acrescentar outro → versão 2; ids antigos estáveis, novo id inédito
    crit = r.json()["criterios"]
    novos = [crit[0], {"id": "c2", "texto": "Decisor e orçamento identificados"}, crit[2], {"texto": "Prazo combinado"}]
    r = client.patch(f"{API}/playbooks/{p.id}", headers=gestor, json={"criterios": novos})
    assert r.status_code == 200 and r.json()["versao"] == 2
    assert [c["id"] for c in r.json()["criterios"]] == ["c1", "c2", "c3", "c4"]
    vs = client.get(f"{API}/playbooks/{p.id}/versoes", headers=gestor).json()
    assert [(v["versao"], v["atual"], len(v["criterios"])) for v in vs] == [(2, True, 4), (1, False, 3)]
    assert vs[1]["criterios"][1]["texto"] == "Decisor e processo de compra identificados"  # v1 intacta
    # mesmo conteúdo de novo: nada muda
    assert client.patch(f"{API}/playbooks/{p.id}", headers=gestor,
                        json={"criterios": r.json()["criterios"]}).json()["versao"] == 2
    lista = client.get(f"{API}/playbooks", headers=gestor, params={"incluir_inativos": True}).json()
    assert [x["nome"] for x in lista] == ["Discovery consultivo"]


# ================================================================================================ entradas e eventos
def test_criar_mover_reabrir_e_proposta_disparam_eventos(client, gestor, demo, disparos):
    f = funil_demo(demo)
    r = client.post(f"{API}/oportunidades", headers=gestor, json={
        "titulo": "Implantação", "funil_id": f.id, "empresa_nome": "Nova Empresa", "origem": "Site"})
    assert r.status_code == 201, r.text
    op_id = r.json()["id"]
    # a empresa nova nasce na oportunidade → revisão de cadastro (workflows) antes dos eventos da oportunidade
    assert disparos[0]["evento"] == "cadastro_salvo" and disparos[0]["objeto_tipo"] == "empresa"
    del disparos[0]
    assert [d["evento"] for d in disparos] == ["lead_recebido", "etapa_entrada"]
    assert disparos[0]["dados"] == {"origem": "Site"} and disparos[0]["objeto_id"] == op_id
    entradas = list(demo.scalars(select(OportunidadeEtapaEntrada).where(
        OportunidadeEtapaEntrada.oportunidade_id == op_id)))
    assert len(entradas) == 1 and disparos[1]["ocorrencia"] == entradas[0].ocorrencia
    disc = etapa(demo, "Discovery")
    client.post(f"{API}/oportunidades/{op_id}/mover", headers=gestor, json={"etapa_id": disc.id})
    assert disparos[-1]["evento"] == "etapa_entrada" and disparos[-1]["dados"]["etapa_id"] == disc.id
    n = len(disparos)
    client.post(f"{API}/oportunidades/{op_id}/mover", headers=gestor, json={"etapa_id": disc.id})  # mesma etapa
    assert len(disparos) == n
    client.post(f"{API}/oportunidades/{op_id}/perder", headers=gestor, json={"motivo": "Preço"})
    client.post(f"{API}/oportunidades/{op_id}/reabrir", headers=gestor)
    assert disparos[-1]["evento"] == "etapa_entrada"  # reabrir = nova entrada legítima
    ocorrencias = [d["ocorrencia"] for d in disparos if d["evento"] == "etapa_entrada"]
    assert len(set(ocorrencias)) == len(ocorrencias) == 3
    # proposta encaminhada para aprovação
    r = client.post(f"{API}/propostas", headers=gestor, json={
        "oportunidade_id": op_id, "titulo": "Proposta", "quantidade": "1", "preco_unitario": "20000",
        "desconto_pct": "10", "justificativa_desconto": "Volume", "escopo": "Diagnóstico",
        "validade": (hoje() + timedelta(days=15)).isoformat(), "condicao": "2 parcelas"})
    assert r.status_code == 201, r.text
    assert disparos[-1]["evento"] != "proposta_aprovacao"
    r = client.patch(f"{API}/propostas/{r.json()['id']}", headers=gestor, json={"status": "em_aprovacao"})
    assert r.status_code == 200, r.text
    assert disparos[-1]["evento"] == "proposta_aprovacao" and disparos[-1]["objeto_tipo"] == "proposta"


# ================================================================================================ T05 — card da etapa
def test_card_abrir_nao_cria_nada_e_sem_roteiro(client, marina, leitura, demo):
    op = oportunidade(demo, "Diagnóstico estratégico")
    r = client.get(f"{API}/oportunidades/{op.id}/playbook", headers=marina)
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["situacao"] == "com_roteiro" and c["playbook"]["nome"] == "Discovery consultivo"
    assert c["playbook"]["versao"] == 1 and c["etapa_nome"] == "Discovery" and c["funil_nome"] == "Serviços B2B"
    assert c["consulta"]["situacao"] == "pendente" and c["criterios"] == {"feitos": 0, "total": 3}
    assert c["aplicacao_id"] is None and c["tarefa"] is None and c["workflow"] is None
    # abrir a ficha não cria aplicação, entrada nem tarefa
    assert demo.scalar(select(func.count()).select_from(PlaybookAplicacao)) == 0
    assert demo.scalar(select(func.count()).select_from(OportunidadeEtapaEntrada)) == 0
    # etapa sem roteiro: quem mantém pode criar; os demais veem quem resolve
    vert = oportunidade(demo, "Expansão de operação")  # Proposta
    c = client.get(f"{API}/oportunidades/{vert.id}/playbook", headers=_cab(client, "francine")).json()
    assert c["situacao"] == "sem_roteiro" and c["etapa_nome"] == "Proposta" and c["pode_criar_roteiro"]
    c = client.get(f"{API}/oportunidades/{vert.id}/playbook", headers=leitura).json()
    assert not c["pode_criar_roteiro"] and "Francine Alves" in [m["nome"] for m in c["mantenedores"]]
    assert client.get(f"{API}/oportunidades/9999/playbook", headers=marina).status_code == 404
    assert client.get(f"{API}/oportunidades/9999/playbook/historico", headers=marina).status_code == 404


def test_so_meus_registros_nao_ve_roteiro_de_outro(client, demo, so_meus):
    op, apl, t = _tarefa_do_fluxo(demo)
    lucas = _cab(client, "lucas")
    assert client.get(f"{API}/oportunidades/{op.id}/playbook", headers=lucas).status_code == 404
    assert client.get(f"{API}/playbook-aplicacoes/{apl.id}", headers=lucas).status_code == 404
    assert client.put(f"{API}/playbook-aplicacoes/{apl.id}", headers=lucas,
                      json={"revisao": 1, "observacoes": "x"}).status_code == 404


# ================================================================================================ percurso da Horizonte
def test_percurso_horizonte_secao_13(client, marina, demo):
    """Passos 1–10 da seção 13 (AC02–AC06, AC08, AC09, AC19)."""
    db = demo
    op, apl, tarefa = _tarefa_do_fluxo(db)  # passo 1 (o workflow cria a tarefa para Marina)
    # 2. Marina abre a oportunidade: card com Discovery consultivo, consulta pendente e a tarefa (AC02)
    c = client.get(f"{API}/oportunidades/{op.id}/playbook", headers=marina).json()
    assert c["playbook"]["nome"] == "Discovery consultivo" and c["consulta"]["situacao"] == "pendente"
    assert c["aplicacao_id"] == apl.id and c["tarefa"]["id"] == tarefa.id
    assert c["tarefa"]["responsavel_nome"] == "Marina Costa" and c["tarefa"]["exige_consulta"]
    # 3. abre o roteiro (pela tarefa e pelo negócio = mesma aplicação, AC03)
    pela_tarefa = client.post(f"{API}/playbook-aplicacoes/contexto", headers=marina,
                              json={"atividade_id": tarefa.id}).json()
    pelo_negocio = client.post(f"{API}/playbook-aplicacoes/contexto", headers=marina,
                               json={"oportunidade_id": op.id}).json()
    assert pela_tarefa["id"] == pelo_negocio["id"] == apl.id
    rot = pela_tarefa["playbook"]
    assert len(rot["perguntas"]) == 4 and len(rot["criterios"]) == 3 and rot["objecoes"]
    assert rot["proxima_acao"] == "Agendar validação do diagnóstico com o decisor"
    assert pela_tarefa["empresa_nome"] == "Horizonte Gestão" and pela_tarefa["etapa_atual"]
    assert pela_tarefa["responsavel_nome"] == "Marina Costa"
    # 4. salva respostas e marca dois critérios: 2 de 3, consulta pendente (AC04)
    r = client.put(f"{API}/playbook-aplicacoes/{apl.id}", headers=marina, json={
        "revisao": pela_tarefa["revisao"], "criterios_marcados": ["c1", "c2"],
        "respostas": {"p1": "A equipe perde retornos porque acompanha negociações em planilhas separadas.",
                      "p3": "Propostas sem acompanhamento e dificuldade para prever os próximos fechamentos."}})
    assert r.status_code == 200, r.text
    salvo = r.json()
    assert salvo["criterios_contagem"] == {"feitos": 2, "total": 3} and salvo["consulta"]["situacao"] == "pendente"
    # AC19: recarregar/outro dispositivo recupera o mesmo preenchimento
    de_novo = client.get(f"{API}/playbook-aplicacoes/{apl.id}", headers=_cab(client, "marina")).json()
    assert de_novo["respostas"] == salvo["respostas"] and de_novo["criterios_marcados"] == ["c1", "c2"]
    # revisão antiga → 409 com o preenchimento atual (nada é sobrescrito)
    r = client.put(f"{API}/playbook-aplicacoes/{apl.id}", headers=marina,
                   json={"revisao": pela_tarefa["revisao"], "observacoes": "versão velha"})
    assert r.status_code == 409 and r.json()["atual"]["revisao"] == salvo["revisao"]
    assert r.json()["detail"].startswith("O roteiro foi alterado")
    # 5. tenta concluir a tarefa com consulta exigida pendente (AC06)
    r = client.post(f"{API}/atividades/{tarefa.id}/concluir", headers=marina, json={})
    assert r.status_code == 400 and r.json()["detail"] == MSG_CONSULTA
    # 6. confirma a consulta: usuário, horário e versão; critérios continuam 2 de 3 (AC05)
    r = client.post(f"{API}/playbook-aplicacoes/{apl.id}/confirmar", headers=marina,
                    json={"origem": "tarefa", "revisao": salvo["revisao"], "observacoes": "Decisor é a Camila."})
    assert r.status_code == 200, r.text
    conf = r.json()
    assert conf["consulta"]["situacao"] == "confirmada" and conf["consulta"]["confirmada_por_nome"] == "Marina Costa"
    assert conf["consulta"]["origem"] == "tarefa" and conf["consulta"]["confirmada_em"]
    assert conf["criterios_contagem"] == {"feitos": 2, "total": 3} and conf["observacoes"] == "Decisor é a Camila."
    # reflete na oportunidade, na tarefa e no histórico
    c = client.get(f"{API}/oportunidades/{op.id}/playbook", headers=marina).json()
    assert c["consulta"]["situacao"] == "confirmada" and c["consulta"]["confirmada_por_nome"] == "Marina Costa"
    at = client.get(f"{API}/atividades/{tarefa.id}", headers=marina).json()
    assert at["consulta_situacao"] == "confirmada" and at["playbook_nome"] == "Discovery consultivo"
    assert at["playbook_versao"] == 1 and at["playbook_aplicacao_id"] == apl.id and at["exige_consulta"]
    hist = client.get(f"{API}/oportunidades/{op.id}/historico", headers=marina).json()
    assert any(e["tipo"] == "playbook" and "confirmada por Marina Costa" in e["texto"] for e in hist)
    # 7. conclui a tarefa de preparação (registra quem concluiu)
    r = client.post(f"{API}/atividades/{tarefa.id}/concluir", headers=marina, json={"resultado": "Discovery feito"})
    assert r.status_code == 200 and r.json()["status"] == "concluida"
    assert r.json()["concluida_por_nome"] == "Marina Costa"
    # 8. prepara a próxima atividade: rascunho preenchido, nada gravado
    antes = db.scalar(select(func.count()).select_from(Atividade))
    r = client.post(f"{API}/playbook-aplicacoes/{apl.id}/proxima-atividade", headers=marina)
    assert r.status_code == 200, r.text
    rasc = r.json()
    assert rasc["assunto"] == "Agendar validação do diagnóstico com o decisor" and rasc["tipo"] == "reuniao"
    assert rasc["empresa_nome"] == "Horizonte Gestão" and rasc["oportunidade_id"] == op.id
    assert rasc["responsavel_nome"] == "Marina Costa" and rasc["etapa_atual"] and rasc["objetivo"]
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Atividade)) == antes
    # 9. confirma a reunião: vínculo ao roteiro e próxima ação da etapa atual atualizada (AC08)
    corpo = {k: rasc[k] for k in ("assunto", "tipo", "responsavel_id", "empresa_id", "oportunidade_id", "objetivo",
                                  "prazo", "hora_inicio", "hora_fim", "fuso", "participantes_ids",
                                  "playbook_aplicacao_id", "playbook_versao_id", "oportunidade_carimbo")}
    r = client.post(f"{API}/atividades", headers=marina, json=corpo)
    assert r.status_code == 201, r.text
    nova = r.json()
    assert nova["proxima_acao_atualizada"] is True and nova["aviso"] is None
    assert nova["playbook_aplicacao_id"] == apl.id and nova["playbook_nome"] == "Discovery consultivo"
    det = client.get(f"{API}/oportunidades/{op.id}", headers=marina).json()
    assert det["proxima_acao"] == "Agendar validação do diagnóstico com o decisor"
    assert det["proxima_acao_prazo"] == rasc["prazo"]
    # 10. move para Proposta: roteiro da nova etapa (ainda não definido) e Discovery no histórico (AC09)
    r = client.post(f"{API}/oportunidades/{op.id}/mover", headers=marina, json={"etapa_id": etapa(db, "Proposta").id})
    assert r.status_code == 200, r.text
    c = client.get(f"{API}/oportunidades/{op.id}/playbook", headers=marina).json()
    assert c["situacao"] == "sem_roteiro" and c["etapa_nome"] == "Proposta" and c["historico_qtd"] == 1
    h = client.get(f"{API}/oportunidades/{op.id}/playbook/historico", headers=marina).json()
    assert len(h) == 1 and h[0]["etapa_nome"] == "Discovery" and h[0]["respostas_qtd"] == 2
    assert h[0]["consulta"]["situacao"] == "confirmada" and not h[0]["etapa_atual"]
    assert {t["id"] for t in h[0]["tarefas"]} == {tarefa.id, nova["id"]}
    # a tarefa antiga continua abrindo o roteiro que recebeu, avisando a mudança de etapa
    antiga = client.post(f"{API}/playbook-aplicacoes/contexto", headers=marina,
                         json={"atividade_id": nova["id"]}).json()
    assert antiga["id"] == apl.id and not antiga["etapa_atual"] and "Proposta" in antiga["aviso_etapa"]
    # rascunho de uma etapa anterior não substitui o plano da etapa atual
    rasc2 = client.post(f"{API}/playbook-aplicacoes/{apl.id}/proxima-atividade", headers=marina).json()
    assert not rasc2["etapa_atual"] and rasc2["aviso"]
    r = client.post(f"{API}/atividades", headers=marina, json={**corpo, "assunto": "Outra reunião",
                                                               "oportunidade_carimbo": rasc2["oportunidade_carimbo"]})
    assert r.status_code == 201 and r.json()["proxima_acao_atualizada"] is False and "etapa anterior" in r.json()["aviso"]
    assert client.get(f"{API}/oportunidades/{op.id}", headers=marina).json()["proxima_acao"] == corpo["assunto"]


def test_proxima_acao_com_mudanca_concorrente_e_preservada(client, marina, demo):
    op, apl, _ = _tarefa_do_fluxo(demo, exige=False)
    rasc = client.post(f"{API}/playbook-aplicacoes/{apl.id}/proxima-atividade", headers=marina).json()
    # alguém muda a próxima ação depois que o rascunho foi preparado
    client.patch(f"{API}/oportunidades/{op.id}", headers=_cab(client, "francine"),
                 json={"proxima_acao": "Ligar para Camila"})
    r = client.post(f"{API}/atividades", headers=marina, json={
        "assunto": rasc["assunto"], "tipo": "tarefa", "prazo": rasc["prazo"], "oportunidade_id": op.id,
        "playbook_aplicacao_id": apl.id, "oportunidade_carimbo": rasc["oportunidade_carimbo"]})
    assert r.status_code == 201 and r.json()["proxima_acao_atualizada"] is False
    assert "mudou depois que o rascunho" in r.json()["aviso"]
    assert client.get(f"{API}/oportunidades/{op.id}", headers=marina).json()["proxima_acao"] == "Ligar para Camila"
    # aplicação de outra oportunidade → recusado
    outra = oportunidade(demo, "Projeto de consultoria")
    r = client.post(f"{API}/atividades", headers=marina, json={
        "assunto": "x", "tipo": "tarefa", "prazo": rasc["prazo"], "oportunidade_id": outra.id,
        "playbook_aplicacao_id": apl.id})
    assert r.status_code == 400 and r.json()["detail"].startswith("Preserve a oportunidade")
    r = client.post(f"{API}/atividades", headers=marina, json={
        "assunto": "x", "tipo": "tarefa", "prazo": rasc["prazo"], "playbook_aplicacao_id": 9999})
    assert r.status_code == 400 and "Roteiro de origem não encontrado" in r.json()["detail"]


# ================================================================================================ AC07 / AC10 / AC18
def test_confirmar_consulta_nao_conclui_tarefa_nem_marca_criterios(client, marina, demo):
    """AC07 (lado Comercial): a leitura não substitui a decisão/conclusão; a tarefa continua pendente."""
    op, apl, t = _tarefa_do_fluxo(demo, assunto="Aprovar desconto da proposta")
    r = client.post(f"{API}/playbook-aplicacoes/{apl.id}/confirmar", headers=marina,
                    json={"origem": "fluxo", "revisao": 1})
    assert r.status_code == 200 and r.json()["criterios_contagem"]["feitos"] == 0
    assert client.get(f"{API}/atividades/{t.id}", headers=marina).json()["status"] == "pendente"
    r = client.post(f"{API}/playbook-aplicacoes/{apl.id}/confirmar", headers=marina,
                    json={"origem": "email", "revisao": 2})
    assert r.status_code == 422


def test_alterar_ou_pausar_preserva_versao_da_tarefa(client, gestor, marina, demo):
    """AC10: tarefas já atribuídas mantêm a versão original; novas atribuições usam a regra atual."""
    op, apl, t = _tarefa_do_fluxo(demo)
    p = _discovery(demo)
    r = client.patch(f"{API}/playbooks/{p.id}", headers=gestor, json={"objetivo": "Objetivo revisado"})
    assert r.json()["versao"] == 2
    a = client.post(f"{API}/playbook-aplicacoes/contexto", headers=marina, json={"atividade_id": t.id}).json()
    assert a["id"] == apl.id and a["playbook"]["versao"] == 1 and a["playbook"]["original"]
    assert "versão 2" in a["aviso_original"] and a["playbook"]["objetivo"] != "Objetivo revisado"
    at = client.get(f"{API}/atividades/{t.id}", headers=marina).json()
    assert at["playbook_versao"] == 1 and at["playbook_original"]
    # o card continua mostrando a aplicação em uso nesta entrada (orientação original da tarefa)
    assert client.get(f"{API}/oportunidades/{op.id}/playbook", headers=marina).json()["aplicacao_id"] == apl.id
    # nova entrada na etapa → nova atribuição com a versão atual
    demo.expire_all()
    e = spb.registrar_entrada_etapa(demo, op, usuario_id=None)
    demo.commit()
    c = client.get(f"{API}/oportunidades/{op.id}/playbook", headers=marina).json()
    assert c["playbook"]["versao"] == 2 and c["aplicacao_id"] is None
    nova = client.post(f"{API}/playbook-aplicacoes/contexto", headers=marina, json={"oportunidade_id": op.id}).json()
    assert nova["id"] != apl.id and nova["playbook"]["versao"] == 2 and nova["entrada_id"] == e.id
    assert nova["consulta"]["situacao"] == "pendente"  # confirmação anterior não é reaproveitada
    # pausar: novas seleções não acontecem; a consulta da tarefa continua disponível
    client.patch(f"{API}/playbooks/{p.id}", headers=gestor, json={"ativo": False})
    demo.expire_all()
    assert spb.versao_ativa(demo, op.funil_id, op.etapa_id) is None
    a = client.get(f"{API}/playbook-aplicacoes/{apl.id}", headers=marina).json()
    assert a["playbook"]["situacao"] == "pausado" and "pausado" in a["aviso_original"]


def test_tarefa_com_roteiro_nao_muda_de_oportunidade(client, marina, demo):
    """AC18."""
    op, apl, t = _tarefa_do_fluxo(demo)
    outra = oportunidade(demo, "Projeto de consultoria")
    r = client.patch(f"{API}/atividades/{t.id}", headers=marina, json={"oportunidade_id": outra.id})
    assert r.status_code == 400 and r.json()["detail"].startswith("Preserve a oportunidade vinculada")
    r = client.patch(f"{API}/atividades/{t.id}", headers=marina, json={"oportunidade_id": None})
    assert r.status_code == 400
    assert client.patch(f"{API}/atividades/{t.id}", headers=marina, json={"assunto": "Novo assunto"}).status_code == 200
    demo.expire_all()
    assert demo.get(Atividade, t.id).oportunidade_id == op.id


def test_lista_do_comercial_exclui_tarefas_financeiras(client, marina, demo):
    marina_u = usuario(demo, "marina")
    fin = Atividade(assunto="Programar pagamento", tipo="tarefa", responsavel_id=marina_u.id, prazo=hoje(),
                    modulo="financeiro")
    demo.add(fin)
    demo.commit()
    assert fin.id not in [a["id"] for a in client.get(f"{API}/atividades", headers=marina).json()]
    assert client.get(f"{API}/atividades/{fin.id}", headers=marina).status_code == 404
    assert client.post(f"{API}/atividades/{fin.id}/concluir", headers=marina, json={}).status_code == 404
    assert all(a["modulo"] == "comercial" for a in client.get(f"{API}/atividades", headers=marina).json())


# ================================================================================================ aplicação: erros
def test_aplicacao_validacoes_permissoes_e_404(client, marina, leitura, demo):
    op, apl, t = _tarefa_do_fluxo(demo)
    assert client.get(f"{API}/playbook-aplicacoes/{apl.id}", headers=leitura).status_code == 200
    assert client.put(f"{API}/playbook-aplicacoes/{apl.id}", headers=leitura, json={"revisao": 1}).status_code == 403
    assert client.post(f"{API}/playbook-aplicacoes/{apl.id}/confirmar", headers=leitura,
                       json={"origem": "oportunidade", "revisao": 1}).status_code == 403
    assert client.post(f"{API}/playbook-aplicacoes/{apl.id}/proxima-atividade", headers=leitura).status_code == 200
    r = client.put(f"{API}/playbook-aplicacoes/{apl.id}", headers=marina,
                   json={"revisao": 1, "respostas": {"p99": "x"}})
    assert r.status_code == 400 and "não pertence a esta versão" in r.json()["detail"]
    r = client.put(f"{API}/playbook-aplicacoes/{apl.id}", headers=marina,
                   json={"revisao": 1, "criterios_marcados": ["c9"]})
    assert r.status_code == 400
    assert client.put(f"{API}/playbook-aplicacoes/{apl.id}", headers=marina, json={}).status_code == 422
    assert client.get(f"{API}/playbook-aplicacoes/9999", headers=marina).status_code == 404
    assert client.put(f"{API}/playbook-aplicacoes/9999", headers=marina, json={"revisao": 1}).status_code == 404
    assert client.post(f"{API}/playbook-aplicacoes/9999/proxima-atividade", headers=marina).status_code == 404
    r = client.post(f"{API}/playbook-aplicacoes/contexto", headers=marina, json={})
    assert r.status_code == 400 and r.json()["detail"].startswith("Informe a oportunidade")
    sem = Atividade(assunto="Sem roteiro", tipo="tarefa", responsavel_id=usuario(demo, "marina").id, prazo=hoje())
    demo.add(sem)
    demo.commit()
    r = client.post(f"{API}/playbook-aplicacoes/contexto", headers=marina, json={"atividade_id": sem.id})
    assert r.status_code == 400 and "não tem roteiro" in r.json()["detail"]
    vert = oportunidade(demo, "Expansão de operação")
    r = client.post(f"{API}/playbook-aplicacoes/contexto", headers=_cab(client, "lucas"),
                    json={"oportunidade_id": vert.id})
    assert r.status_code == 400 and r.json()["detail"].startswith("Roteiro ainda não definido")
    assert client.post(f"{API}/playbook-aplicacoes/contexto", headers=marina,
                       json={"oportunidade_id": 9999}).status_code == 404
