"""Parte 4 §2.9: a ação "Enviar e-mail" da automação usa um modelo de e-mail (`automacao.modelo_id`)."""

import pytest
from sqlalchemy import select

from app.core.db import agora, hoje
from app.core.models import Auditoria
from app.domain import RegraViolada
from app.domain import automacao as dom
from app.modules.comercial.models import ModeloComunicacao
from app.modules.orquestracao import motor
from app.modules.orquestracao.models import Automacao, AutomacaoExecucao

URL = "/api/orquestracao/automacoes"


def _modelo(db, canal="email", ativo=True, nome="Lembrete de vencimento") -> ModeloComunicacao:
    m = ModeloComunicacao(nome=nome, canal=canal, classificacao="financeiro", finalidade="cobranca",
                          assunto="Vencimento de {{titulo.descricao}}",
                          conteudo="Olá! O valor de {{titulo.valor}} venceu.", ativo=ativo)
    db.add(m)
    db.commit()
    return m


def _corpo(**kw):
    c = {"area": "financeiro", "nome": "Avisar vencido", "gatilho": "titulo_vencido", "acao": "enviar_email",
         "destinatario": "contato_principal", "conteudo": ""}
    c.update(kw)
    return c


# ------------------------------------------------------------------------------------------------- domínio
def test_dominio_valida_modelo_email():
    dom.validar_modelo_email("enviar_email", "email", True)
    with pytest.raises(RegraViolada, match="não encontrado"):
        dom.validar_modelo_email("enviar_email", None, False)
    with pytest.raises(RegraViolada, match="canal e-mail"):
        dom.validar_modelo_email("enviar_email", "whatsapp", True)
    with pytest.raises(RegraViolada, match="inativo"):
        dom.validar_modelo_email("enviar_email", "email", False)
    with pytest.raises(RegraViolada, match="só vale"):
        dom.validar_modelo_email("criar_atividade", "email", True)
    assert dom.texto_do_modelo("Oi {{empresa.nome}}", "Corpo {{x}}", {"empresa.nome": "Aurora"}) == \
        "Assunto: Oi Aurora\n\nCorpo —"
    assert dom.texto_do_modelo(None, "Só corpo", {}) == "Só corpo"


def test_dominio_conteudo_vazio_so_com_modelo():
    base = dict(area="financeiro", nome="x", gatilho="titulo_vencido", acao="enviar_email", conteudo="",
                destinatario="contato_principal")
    with pytest.raises(RegraViolada, match="Informe o modelo"):
        dom.validar_configuracao(dom.Configuracao(**base))
    assert dom.validar_configuracao(dom.Configuracao(**base, modelo_id=3)).modelo_id == 3
    # trocar a ação para algo que não é e-mail tira o modelo
    c = dom.validar_configuracao(dom.Configuracao(**{**base, "acao": "notificar", "conteudo": "Avise"}, modelo_id=3))
    assert c.modelo_id is None


# ------------------------------------------------------------------------------------------------- API
def test_criar_com_modelo_e_catalogo(client, demo, gestor, financeiro):
    m = _modelo(demo)
    cat = client.get(f"{URL}/catalogo", headers=financeiro).json()
    assert any(x["id"] == m.id and x["assunto"] == m.assunto for x in cat["modelos_email"])
    lista = client.get(f"{URL}/modelos-email", params={"area": "financeiro"}, headers=financeiro).json()
    assert m.id in {x["id"] for x in lista}

    r = client.post(URL, json=_corpo(modelo_id=m.id), headers=gestor)
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["modelo_id"] == m.id and a["modelo_nome"] == "Lembrete de vencimento"
    assert demo.query(Auditoria).filter_by(acao="automacao.criar", entidade_id=str(a["id"])).count() == 1

    # PATCH tira o modelo exigindo texto
    r = client.patch(f"{URL}/{a['id']}", json={"modelo_id": None}, headers=gestor)
    assert r.status_code == 400 and "Informe o modelo" in r.json()["detail"]
    r = client.patch(f"{URL}/{a['id']}", json={"modelo_id": None, "conteudo": "Texto livre"}, headers=gestor)
    assert r.status_code == 200 and r.json()["modelo_id"] is None


def test_modelo_invalido_recusado(client, demo, gestor):
    zap = _modelo(demo, canal="whatsapp", nome="Zap")
    inativo = _modelo(demo, ativo=False, nome="Velho")
    r = client.post(URL, json=_corpo(modelo_id=zap.id), headers=gestor)
    assert r.status_code == 400 and "canal e-mail" in r.json()["detail"]
    r = client.post(URL, json=_corpo(modelo_id=inativo.id), headers=gestor)
    assert r.status_code == 400 and "inativo" in r.json()["detail"]
    r = client.post(URL, json=_corpo(modelo_id=99999), headers=gestor)
    assert r.status_code == 400 and "não encontrado" in r.json()["detail"]


def test_comercial_nao_cria_automacao_financeira(client, demo, comercial):
    m = _modelo(demo)
    assert client.post(URL, json=_corpo(modelo_id=m.id), headers=comercial).status_code == 403


def test_motor_usa_o_modelo_atual(db, demo):
    m = _modelo(db)
    a = Automacao(area="financeiro", nome="E-mail vencido", gatilho="titulo_vencido", acao="enviar_email",
                  destinatario="contato_principal", conteudo="", modelo_id=m.id, estado="ativa", ativada_em=agora(),
                  responsavel_regra="responsavel_do_registro")
    db.add(a)
    m.conteudo = "Versão nova: {{titulo.valor}} em aberto."  # editar o modelo vale para a próxima execução
    db.commit()
    assert motor.executar(db, hoje()) == {"pendente_conector": 1}
    ex = db.scalar(select(AutomacaoExecucao).where(AutomacaoExecucao.automacao_id == a.id))
    assert "Assunto: Vencimento de" in ex.detalhe and "Versão nova: R$ 6.000,00 em aberto." in ex.detalhe
