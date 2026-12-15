"""Comercial parte 4 (rotas): condições comerciais, novos campos da oportunidade, anotações e histórico, perda com
motivo da lista, atividades por responsável, Hoje com forecast, metas (unidade/taxa de conversão/composição), forecast
em tabela, desempenho com filtros, variáveis de modelo, e-mail pelo card (Para/CC/BCC) e proposta dos itens."""

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.db import hoje
from app.core.models import Auditoria, Equipe, EquipeUsuario, PerfilAcesso
from app.modules.comercial.models import Comunicacao, Meta, OportunidadeItem
from app.modules.nucleo.models import CampoCustom, OpcaoLista, Pessoa, Produto
from tests.comercial.conftest import funil_demo, oportunidade, usuario

API = "/api/comercial"


def _itens(op_id):
    return f"{API}/oportunidades/{op_id}/itens"


def _cond(client, cab, op_id):
    return client.get(f"{API}/oportunidades/{op_id}/condicoes", headers=cab).json()


def _hist(client, cab, op_id, **params):
    return client.get(f"{API}/oportunidades/{op_id}/historico", headers=cab, params=params).json()


# ================================================================================================ condições comerciais
def test_itens_recalculam_valores_e_historico(client, marina, demo):
    op = oportunidade(demo, "Projeto de consultoria")
    prod = demo.scalar(select(Produto).where(Produto.nome == "Consultoria estratégica"))
    # produto do catálogo preenche descrição e preço; não recorrente
    r = client.post(_itens(op.id), headers=marina, json={"produto_id": prod.id})
    assert r.status_code == 201, r.text
    it = r.json()
    assert it["descricao"] == "Consultoria estratégica" and it["total"] == "24000.00"
    assert it["produto_nome"] == "Consultoria estratégica"
    c = _cond(client, marina, op.id)
    assert c["valor_unico"] == "24000.00" and c["valor_contrato"] == "24000.00" and not c["bloqueado"]
    assert "vigência" in c["formula"]
    # recorrente mensal com desconto justificado: 2 × 1.500 − 10% = 2.700/mês
    r = client.post(_itens(op.id), headers=marina, json={
        "descricao": "Acompanhamento", "quantidade": "2", "preco_unitario": "1500", "desconto_pct": "10",
        "justificativa_desconto": "Contrato de 12 meses", "recorrente": True, "frequencia": "mensal"})
    assert r.status_code == 201, r.text
    item_id = r.json()["id"]
    c = _cond(client, marina, op.id)
    assert len(client.get(_itens(op.id), headers=marina).json()) == 2
    assert (c["valor_recorrente"], c["frequencia"], c["valor_recorrente_mensal"], c["valor_contrato"]) == (
        "2700.00", "mensal", "2700.00", "56400.00")  # 24000 + 2700 × 12
    o = client.get(f"{API}/oportunidades/{op.id}", headers=marina).json()
    assert o["tem_itens"] and o["itens_qtd"] == 2 and o["valor_contrato"] == "56400.00"
    assert o["valor_recorrente_mensal"] == "2700.00"

    r = client.patch(f"{_itens(op.id)}/{item_id}", headers=marina, json={"frequencia": "anual", "preco_unitario": "6000",
                                                                         "desconto_pct": "0"})
    assert r.status_code == 200, r.text
    assert r.json()["frequencia"] == "anual" and r.json()["total"] == "12000.00"
    c = _cond(client, marina, op.id)
    assert (c["valor_recorrente"], c["frequencia"], c["valor_recorrente_mensal"]) == ("12000.00", "anual", "1000.00")

    # vigência no bloco de condições: recalcula o contrato
    r = client.patch(f"{API}/oportunidades/{op.id}", headers=marina, json={"vigencia_meses": 24})
    assert r.status_code == 200 and r.json()["valor_contrato"] == "48000.00"  # 24000 + 1000 × 24
    # com itens, os valores ficam somente leitura (mandar o mesmo valor passa)
    r = client.patch(f"{API}/oportunidades/{op.id}", headers=marina, json={"valor_unico": "1"})
    assert r.status_code == 400 and "Condições comerciais" in r.json()["detail"]
    assert client.patch(f"{API}/oportunidades/{op.id}", headers=marina,
                        json={"valor_unico": "24000.00", "titulo": "Projeto de consultoria"}).status_code == 200

    r = client.delete(f"{_itens(op.id)}/{item_id}", headers=marina)
    assert r.status_code == 200 and len(r.json()) == 1
    assert _cond(client, marina, op.id)["valor_recorrente"] == "0.00"
    assert demo.scalar(select(Auditoria).where(Auditoria.acao == "oportunidade.item_remover")) is not None
    textos = [e["texto"] for e in _hist(client, marina, op.id, tipo="item")]
    assert len(textos) == 4 and textos[0].startswith("Condições comerciais: removido")


def test_itens_validacao_permissao_404_e_ganha(client, marina, leitura, demo):
    op = oportunidade(demo, "Diagnóstico estratégico")
    r = client.post(_itens(op.id), headers=marina, json={"descricao": "X", "preco_unitario": "100",
                                                         "desconto_pct": "5"})
    assert r.status_code == 400 and r.json()["detail"] == "Registre a justificativa do desconto"
    r = client.post(_itens(op.id), headers=marina, json={"descricao": "X", "preco_unitario": "100", "recorrente": True})
    assert r.status_code == 400 and "frequência" in r.json()["detail"]
    r = client.post(_itens(op.id), headers=marina, json={"descricao": "X"})
    assert r.status_code == 400 and "preço unitário" in r.json()["detail"]
    assert client.post(_itens(op.id), headers=marina, json={"quantidade": "abc"}).status_code == 422
    assert client.post(_itens(op.id), headers=marina, json={"produto_id": 9999}).status_code == 400
    assert client.post(_itens(op.id), headers=leitura, json={"descricao": "X", "preco_unitario": "1"}).status_code == 403
    assert client.get(_itens(op.id), headers=leitura).status_code == 200
    assert client.post(_itens(9999), headers=marina, json={"descricao": "X", "preco_unitario": "1"}).status_code == 404
    assert client.patch(f"{_itens(op.id)}/9999", headers=marina, json={"quantidade": "2"}).status_code == 404
    assert client.delete(f"{_itens(op.id)}/9999", headers=marina).status_code == 404

    r = client.post(_itens(op.id), headers=marina, json={"descricao": "Diagnóstico", "preco_unitario": "12000"})
    item_id = r.json()["id"]
    r = client.post(f"{API}/oportunidades/{op.id}/ganhar", headers=marina, json={"valor": "12000",
                    "primeiro_vencimento": (hoje() + timedelta(days=5)).isoformat()})
    assert r.status_code == 200, r.text
    c = _cond(client, marina, op.id)
    assert c["bloqueado"] and "Venda ganha" in c["aviso"]
    for resp in (client.post(_itens(op.id), headers=marina, json={"descricao": "Y", "preco_unitario": "1"}),
                 client.patch(f"{_itens(op.id)}/{item_id}", headers=marina, json={"quantidade": "2"}),
                 client.delete(f"{_itens(op.id)}/{item_id}", headers=marina),
                 client.patch(f"{API}/oportunidades/{op.id}", headers=marina, json={"vigencia_meses": 6})):
        assert resp.status_code == 400 and "Venda ganha" in resp.json()["detail"], resp.text


# ================================================================================================ formulário
def test_criar_com_novos_campos_e_interesse(client, marina, demo):
    base = {"titulo": "Contrato anual", "funil_id": funil_demo(demo).id}
    r = client.post(f"{API}/oportunidades", headers=marina, json={
        **base, "valor_unico": "5000", "valor_recorrente": "12000", "frequencia": "anual", "interesse": "alto",
        "vigencia_meses": 24})
    assert r.status_code == 201, r.text
    o = r.json()
    assert (o["valor_recorrente"], o["frequencia"], o["valor_recorrente_mensal"], o["vigencia_meses"]) == (
        "12000.00", "anual", "1000.00", 24)
    assert o["valor_contrato"] == "24000.00" and not o["tem_itens"]  # soma da recorrência: 1000 × 24
    assert o["interesse"] == "alto" and o["interesse_rotulo"] == "Alto"
    # valor do contrato digitado prevalece
    r = client.patch(f"{API}/oportunidades/{o['id']}", headers=marina, json={"valor_contrato": "30000"})
    assert r.json()["valor_contrato"] == "30000.00"
    r = client.post(f"{API}/oportunidades", headers=marina, json={**base, "interesse": "Altíssimo"})
    assert r.status_code == 400 and "Baixo, Médio ou Alto" in r.json()["detail"]
    r = client.post(f"{API}/oportunidades", headers=marina, json={**base, "valor_recorrente": "10"})
    assert r.status_code == 400 and "frequência" in r.json()["detail"]
    r = client.post(f"{API}/oportunidades", headers=marina, json={**base, "vigencia_meses": 0})
    assert r.status_code == 400 and "1 a 120" in r.json()["detail"]
    opcoes = client.get(f"{API}/oportunidades/opcoes", headers=marina).json()
    assert opcoes["interesse"] == ["Baixo", "Médio", "Alto"] and opcoes["frequencias"][0]["valor"] == "diaria"


def test_troca_de_responsavel_e_atividade_geram_eventos(client, gestor, marina, demo):
    op = oportunidade(demo, "Projeto de consultoria")
    lucas = usuario(demo, "lucas")
    assert client.patch(f"{API}/oportunidades/{op.id}", headers=gestor,
                        json={"responsavel_id": lucas.id}).status_code == 200
    ev = _hist(client, gestor, op.id, tipo="responsavel")
    assert ev[0]["texto"] == "Responsável: Marina Costa → Lucas Ribeiro"
    r = client.post(f"{API}/atividades", headers=gestor, json={
        "assunto": "Enviar contrato", "tipo": "tarefa", "oportunidade_id": op.id, "prazo": hoje().isoformat()})
    assert r.status_code == 201
    assert client.post(f"{API}/atividades/{r.json()['id']}/concluir", headers=gestor, json={}).status_code == 200
    textos = [e["texto"] for e in _hist(client, gestor, op.id, tipo="atividade,atividade_concluida")]
    assert textos[0] == "Tarefa concluída: Enviar contrato" and textos[1].startswith("Atividade criada: Tarefa")


# ================================================================================================ anotações e histórico
def test_anotacoes_e_historico_filtrado(client, marina, leitura, demo):
    op = oportunidade(demo, "Projeto de consultoria")
    url = f"{API}/oportunidades/{op.id}/anotacoes"
    r = client.post(url, headers=marina, json={"texto": "  Cliente pediu revisão do prazo.  "})
    assert r.status_code == 201 and r.json()["tipo"] == "anotacao" and r.json()["usuario_nome"] == "Marina Costa"
    assert r.json()["texto"] == "Cliente pediu revisão do prazo."
    r = client.post(url, headers=marina, json={"texto": "   "})
    assert r.status_code == 400 and r.json()["detail"] == "Escreva a anotação."
    r = client.post(url, headers=marina, json={"texto": "x" * 5001})
    assert r.status_code == 400 and "5000" in r.json()["detail"]
    assert client.post(url, headers=leitura, json={"texto": "x"}).status_code == 403
    assert client.post(f"{API}/oportunidades/9999/anotacoes", headers=marina, json={"texto": "x"}).status_code == 404
    so = _hist(client, marina, op.id, tipo="anotacao")
    assert [e["tipo"] for e in so] == ["anotacao"]
    varios = _hist(client, marina, op.id, tipo="anotacao,etapa")
    assert {e["tipo"] for e in varios} == {"anotacao", "etapa"}
    assert len(_hist(client, marina, op.id, limite=1)) == 1
    assert _hist(client, marina, op.id, limite=1, offset=1)[0]["tipo"] == "etapa"


# ================================================================================================ perda
def test_perder_com_motivo_da_lista_e_observacao(client, marina, demo):
    ativos = list(demo.scalars(select(OpcaoLista).where(OpcaoLista.tipo == "motivo_perda")))
    if not ativos:  # banco de teste sem a semente da 0006
        demo.add_all([OpcaoLista(tipo="motivo_perda", nome="Preço", ordem=1),
                      OpcaoLista(tipo="motivo_perda", nome="Sem orçamento", ordem=2)])
    demo.add(OpcaoLista(tipo="motivo_perda", nome="Antigo", ordem=99, ativo=False))
    demo.commit()
    motivos = client.get(f"{API}/oportunidades/opcoes", headers=marina).json()["motivos_perda"]
    assert "Preço" in motivos and "Antigo" not in motivos
    op = oportunidade(demo, "Diagnóstico estratégico")
    url = f"{API}/oportunidades/{op.id}/perder"
    r = client.post(url, headers=marina, json={"motivo": "Outro motivo"})
    assert r.status_code == 400 and "Motivos de perda" in r.json()["detail"]
    r = client.post(url, headers=marina, json={"motivo": "Antigo"})
    assert r.status_code == 400  # inativo não vale
    r = client.post(url, headers=marina, json={"motivo": "preco", "observacao": "Concorrente cobrou 20% menos."})
    assert r.status_code == 200, r.text
    assert r.json()["motivo_perda"] == "Preço" and r.json()["perda_observacao"] == "Concorrente cobrou 20% menos."
    assert "Concorrente cobrou" in _hist(client, marina, op.id, tipo="perdida")[0]["texto"]


# ================================================================================================ atividades
def test_atividades_por_responsavel_e_visao(client, demo, marina, gestor):
    lucas = usuario(demo, "lucas")
    r = client.get(f"{API}/atividades/responsaveis", headers=marina).json()
    assert r["todos"] is True and {"Marina Costa", "Lucas Ribeiro"} <= {x["nome"] for x in r["usuarios"]}
    assert {"marina", "lucas"} <= {x["login"] for x in r["usuarios"]}
    so_lucas = client.get(f"{API}/atividades", headers=marina, params={"responsavel_id": lucas.id}).json()
    assert so_lucas and {a["responsavel_id"] for a in so_lucas} == {lucas.id}

    perfil = demo.scalar(select(PerfilAcesso).where(PerfilAcesso.nome == "Comercial"))
    perfil.ver_atividades_outros = False
    demo.commit()
    r = client.get(f"{API}/atividades/responsaveis", headers=marina).json()
    assert r["todos"] is False and [x["nome"] for x in r["usuarios"]] == ["Marina Costa"]
    assert {a["responsavel_nome"] for a in client.get(f"{API}/atividades", headers=marina).json()} == {"Marina Costa"}
    da_lucas = client.get(f"{API}/atividades", headers=gestor, params={"responsavel_id": lucas.id}).json()[0]
    assert client.get(f"{API}/atividades/{da_lucas['id']}", headers=marina).status_code == 404
    assert client.post(f"{API}/atividades/{da_lucas['id']}/concluir", headers=marina, json={}).status_code == 404
    # gestora de uma equipe com o Lucas volta a ver as atividades dele
    marina_u = usuario(demo, "marina")
    e = Equipe(nome="Time Marina", lider_id=marina_u.id, ativo=True)
    demo.add(e)
    demo.flush()
    demo.add(EquipeUsuario(equipe_id=e.id, usuario_id=lucas.id))
    demo.commit()
    assert client.get(f"{API}/atividades/{da_lucas['id']}", headers=marina).status_code == 200


# ================================================================================================ Hoje
def test_hoje_com_forecast_e_proximas_vendas(client, gestor, demo):
    op = oportunidade(demo, "Projeto de consultoria")
    op.previsao_fechamento = hoje()
    demo.commit()
    h = client.get(f"{API}/hoje", headers=gestor).json()
    assert len(h["forecast"]) == 4 and h["forecast"][0]["ano"] == hoje().year
    mes = h["forecast"][0]
    assert "Projeto de consultoria" in mes["oportunidades_resumo"]
    assert h["proximas_vendas"] == mes["previsao"] and h["proximas_vendas_qtd"] >= 1
    assert h["proximas_vendas_mes"] == mes["mes_nome"] and "contrato" in h["formulas"]["proximas_vendas"]
    assert h["atividades_pendentes"] == h["tarefas_do_dia"]
    # sem próxima ação = sem atividade pendente vinculada: só a "Consultoria recorrente" (sem atividade)
    trechos = " | ".join(e["trecho"] for e in h["leitura"]["evidencias"])
    assert "Consultoria recorrente" in trechos and "sem atividade pendente vinculada" in trechos


# ================================================================================================ metas e forecast
def test_meta_taxa_conversao_unidade_e_composicao(client, gestor, demo):
    marina = usuario(demo, "marina")
    inicio = (hoje() - timedelta(days=1)).isoformat()
    base = {"nome": "Conversão", "responsavel_tipo": "pessoa", "responsavel_id": marina.id, "inicio": inicio,
            "fim": (hoje() + timedelta(days=30)).isoformat(), "indicador": "taxa_conversao", "alvo": "40"}
    r = client.post(f"{API}/metas", headers=gestor, json={**base, "unidade": "moeda"})
    assert r.status_code == 400 and "percentual" in r.json()["detail"]
    r = client.post(f"{API}/metas", headers=gestor, json={**base, "alvo": "150"})
    assert r.status_code == 400 and "0 a 100%" in r.json()["detail"]
    r = client.post(f"{API}/metas", headers=gestor, json=base)
    assert r.status_code == 201 and r.json()["unidade"] == "percentual"
    meta_id = r.json()["id"]
    ganhar = oportunidade(demo, "Projeto de consultoria")
    r = client.post(f"{API}/oportunidades/{ganhar.id}/ganhar", headers=gestor, json={
        "valor": "24000", "primeiro_vencimento": (hoje() + timedelta(days=5)).isoformat()})
    assert r.status_code == 200, r.text
    perder = oportunidade(demo, "Diagnóstico estratégico")
    client.post(f"{API}/oportunidades/{perder.id}/perder", headers=gestor, json={"motivo": "Preço"})
    m = client.get(f"{API}/metas/{meta_id}", headers=gestor).json()
    assert m["realizado"] == "50.0" and m["percentual"] == "125.0"  # 1 ÷ 2 = 50% de 40%
    assert m["oportunidades_qtd"] == 2 and m["empresas_qtd"] == 2
    assert {o["titulo"] for o in m["oportunidades"]} == {"Projeto de consultoria", "Diagnóstico estratégico"}
    assert {e["nome"] for e in m["empresas"]} == {"Aurora Consultoria", "Horizonte Gestão"}
    comp = client.get(f"{API}/metas/{meta_id}/composicao", headers=gestor).json()
    assert {o["titulo"] for o in comp["oportunidades"]} == {o["titulo"] for o in m["oportunidades"]}
    assert comp["oportunidades"][0]["valor"] is None and len(comp["empresas"]) == 2  # taxa: sem valor por linha
    assert client.get(f"{API}/metas/9999/composicao", headers=gestor).status_code == 404
    lista = client.get(f"{API}/metas", headers=gestor).json()
    assert lista[0]["oportunidades_qtd"] == 2 and "oportunidades" not in lista[0]
    r = client.patch(f"{API}/metas/{meta_id}", headers=gestor, json={"indicador": "vendas_ganhas", "alvo": "3"})
    assert r.status_code == 200 and r.json()["unidade"] == "numero" and r.json()["realizado"] == "1"


def test_metas_e_forecast_respeitam_ver_todas_equipes(client, gestor, marina, demo):
    lucas = usuario(demo, "lucas")
    marina_u = usuario(demo, "marina")
    inicio, fim = hoje().isoformat(), (hoje() + timedelta(days=30)).isoformat()
    for resp in (marina_u, lucas):
        client.post(f"{API}/metas", headers=gestor, json={"nome": f"Meta {resp.nome}", "responsavel_id": resp.id,
                                                          "inicio": inicio, "fim": fim,
                                                          "indicador": "receita_unica_ganha", "alvo": "1000"})
    f = client.get(f"{API}/forecast", headers=marina).json()
    assert {o["responsavel_nome"] for o in f["oportunidades"]} == {"Marina Costa", "Lucas Ribeiro"}
    previsoes = [o["previsao_fechamento"] for o in f["oportunidades"]]
    assert previsoes[-1] is None and previsoes[0] <= previsoes[1]  # por previsão, sem data no fim
    assert f["oportunidades"][0]["valor_contrato"] and "valor_contrato" in f["formulas"]

    perfil = demo.scalar(select(PerfilAcesso).where(PerfilAcesso.nome == "Comercial"))
    perfil.ver_todas_equipes = False
    demo.commit()
    assert [m["nome"] for m in client.get(f"{API}/metas", headers=marina).json()] == ["Meta Marina Costa"]
    f = client.get(f"{API}/forecast", headers=marina).json()
    assert {o["responsavel_nome"] for o in f["oportunidades"]} == {"Marina Costa"}
    d = client.get(f"{API}/desempenho/filtros", headers=marina).json()
    assert d["todas"] is False and d["equipes"] == [] and [r["nome"] for r in d["responsaveis"]] == ["Marina Costa"]
    assert client.get(f"{API}/desempenho/evidencias", headers=marina,
                      params={"usuario_id": lucas.id}).status_code == 404


def test_desempenho_filtros_por_equipe(client, gestor, marina, demo):
    lucas, marina_u = usuario(demo, "lucas"), usuario(demo, "marina")
    e = Equipe(nome="Time Sul", lider_id=marina_u.id, ativo=True)
    demo.add(e)
    demo.flush()
    demo.add(EquipeUsuario(equipe_id=e.id, usuario_id=lucas.id))
    perfil = demo.scalar(select(PerfilAcesso).where(PerfilAcesso.nome == "Comercial"))
    perfil.ver_todas_equipes = False
    demo.commit()
    f = client.get(f"{API}/desempenho/filtros", headers=marina).json()
    assert f["equipe_padrao_id"] == e.id and f["equipes"][0]["gestor_nome"] == "Marina Costa"
    assert [m["nome"] for m in f["equipes"][0]["membros"]] == ["Lucas Ribeiro"]
    assert {r["nome"] for r in f["responsaveis"]} == {"Marina Costa", "Lucas Ribeiro"}
    d = client.get(f"{API}/desempenho", headers=marina, params={"equipe_id": e.id}).json()
    assert d["equipe_id"] == e.id and {v["nome"] for v in d["vendedores"]} == {"Lucas Ribeiro", "Marina Costa"}
    d = client.get(f"{API}/desempenho", headers=marina, params={"responsavel_id": lucas.id}).json()
    assert [v["nome"] for v in d["vendedores"]] == ["Lucas Ribeiro"]
    outra = Equipe(nome="Time Norte", ativo=True)
    demo.add(outra)
    demo.commit()
    assert client.get(f"{API}/desempenho", headers=marina, params={"equipe_id": outra.id}).status_code == 404
    g = client.get(f"{API}/desempenho/filtros", headers=gestor).json()
    assert g["todas"] is True and {x["nome"] for x in g["equipes"]} == {"Time Sul", "Time Norte"}
    assert g["equipe_padrao_id"] is None


# ================================================================================================ modelos de e-mail
def test_variaveis_e_previa_com_novas_chaves(client, gestor, marina, financeiro, demo):
    demo.add(CampoCustom(nome="Setor interno", slug="setor_interno", tipo="texto", objeto="empresa", ordem=2))
    demo.commit()
    r = client.get(f"{API}/modelos/variaveis", headers=marina)
    assert r.status_code == 200
    v = r.json()
    assert [g["nome"] for g in v["grupos"]][0] == "Geral" and v["observacoes"]
    emp = next(g for g in v["grupos"] if g["nome"] == "Empresa")
    assert {"chave": "empresa.custom.setor_interno", "rotulo": "Setor interno"} in emp["secoes"][1]["variaveis"]
    assert client.get(f"{API}/modelos/variaveis", headers=financeiro).status_code == 403

    r = client.post(f"{API}/modelos", headers=gestor, json={
        "nome": "Avulso", "canal": "email", "finalidade": "follow_up", "assunto": "{{oportunidade.titulo}}",
        "conteudo": "De {{usuario.nome}} ({{responsavel.nome}}) para {{contato.nome}} · {{empresa.cidade}} · "
                    "{{produto.nome}} · {{oportunidade.valor_contrato}} · {{oportunidade.interesse}}"})
    assert r.status_code == 201 and r.json()["status"] == "revisado"
    op = oportunidade(demo, "Projeto de consultoria")
    client.post(_itens(op.id), headers=gestor, json={"descricao": "Implantação", "preco_unitario": "100"})
    pv = client.post(f"{API}/modelos/{r.json()['id']}/previa", headers=marina, json={"oportunidade_id": op.id}).json()
    assert pv["assunto"] == "Projeto de consultoria"
    assert pv["conteudo"] == ("De Marina Costa (Marina Costa) para Paula Mendes · São Paulo · Implantação · "
                              "R$ 100,00 · Alto")
    assert pv["faltando"] == []


# ================================================================================================ e-mail pelo card
@pytest.fixture
def envios(monkeypatch):
    enviados: list[dict] = []

    def falso(para, assunto, corpo, **kw):
        enviados.append({"para": para, "assunto": assunto, "corpo": corpo, **kw})
        return True

    monkeypatch.setattr("app.core.email.enviar", falso)
    return enviados


def test_enviar_email_pelo_card(client, marina, leitura, demo, envios):
    op = oportunidade(demo, "Projeto de consultoria")
    paula = demo.get(Pessoa, op.contato_id)
    paula.email = "paula@aurora.demo"
    camila = demo.scalar(select(Pessoa).where(Pessoa.nome == "Camila Rocha"))
    camila.email = "camila@horizonte.demo"
    demo.commit()
    url = f"{API}/oportunidades/{op.id}/enviar-email"
    corpo = {"para_pessoa_ids": [paula.id], "cc": ["gestor@flic.demo"], "bcc": ["arquivo@flic.demo"],
             "assunto": "Escopo revisado", "corpo": "Segue o escopo."}
    r = client.post(url, headers=marina, json=corpo)
    assert r.status_code == 200, r.text
    assert r.json()["enviado_para"] == ["paula@aurora.demo", "gestor@flic.demo", "arquivo@flic.demo"]
    assert envios[0]["para"] == ["paula@aurora.demo"] and envios[0]["cc"] == ["gestor@flic.demo"]
    assert envios[0]["cco"] == ["arquivo@flic.demo"]
    c = demo.scalar(select(Comunicacao).where(Comunicacao.titulo == "Escopo revisado"))
    assert c.oportunidade_id == op.id and c.canal == "email" and "Cco: arquivo@flic.demo" in c.conteudo
    assert _hist(client, marina, op.id, tipo="email")[0]["texto"].startswith("E-mail enviado para paula@aurora.demo")
    emails = client.get(f"{API}/oportunidades/{op.id}/emails", headers=marina).json()
    assert emails[0]["titulo"] == "Escopo revisado"

    r = client.post(url, headers=marina, json={**corpo, "para_pessoa_ids": [camila.id]})
    assert r.status_code == 400 and "associados a esta oportunidade" in r.json()["detail"]
    r = client.post(url, headers=marina, json={**corpo, "para_pessoa_ids": []})
    assert r.status_code == 400
    paula.permissoes_comunicacao = ["opt_out"]
    demo.commit()
    r = client.post(url, headers=marina, json=corpo)
    assert r.status_code == 400 and "opt-out" in r.json()["detail"]
    assert client.post(url, headers=leitura, json=corpo).status_code == 403
    assert client.post(f"{API}/oportunidades/9999/enviar-email", headers=marina, json=corpo).status_code == 404
    assert len(envios) == 1


# ================================================================================================ proposta dos itens
def test_proposta_automatica_copia_itens_e_pdf(client, marina, demo):
    op = oportunidade(demo, "Projeto de consultoria")
    client.post(_itens(op.id), headers=marina, json={"descricao": "Implantação", "preco_unitario": "10000"})
    client.post(_itens(op.id), headers=marina, json={"descricao": "Suporte", "preco_unitario": "500", "quantidade": "2",
                                                     "recorrente": True, "frequencia": "mensal"})
    r = client.post(f"{API}/oportunidades/{op.id}/proposta-automatica", headers=marina, json={})
    assert r.status_code == 201, r.text
    p = r.json()
    assert [i["descricao"] for i in p["itens"]] == ["Implantação", "Suporte"]
    assert p["total"] == "11000.00" and Decimal(p["quantidade"]) == 1
    assert p["preco_unitario"] == "11000.00" and p["mensalidade_adicional"] == "1000.00"
    pdf = client.get(f"{API}/propostas/{p['id']}/pdf", headers=marina)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert demo.scalar(select(OportunidadeItem).where(OportunidadeItem.oportunidade_id == op.id)) is not None
    assert demo.scalar(select(Meta)) is None  # nada de efeito colateral em metas
