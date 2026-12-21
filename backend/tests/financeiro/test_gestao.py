"""Financeiro › Gestão financeira (GET /financeiro/gestao): KPIs, fila de decisões e compromissos de cobrança."""

from datetime import timedelta

from tests.conftest import auth, criar_usuario, entrar
from tests.financeiro.conftest import novo_titulo


def test_gestao_kpis_fila_e_compromissos(client, cen):
    vencido = novo_titulo(client, cen, valor="6000.00", vencimento=cen.hoje - timedelta(days=3),
                          descricao="Parcela 1")
    novo_titulo(client, cen, valor="18300.00", vencimento=cen.hoje + timedelta(days=10))
    pagar = novo_titulo(client, cen, direcao="pagar", valor="4200.00", descricao="Aluguel")
    r = client.post("/api/financeiro/cobrancas", headers=cen.h_admin, json={
        "assunto": "Acompanhar parcela Ponto Norte", "titulo_id": vencido["id"], "responsavel_id": cen.fin_id,
        "canal": "email", "situacao": "promessa_pagamento", "data_prometida": str(cen.hoje + timedelta(days=2)),
        "valor_prometido": "6000.00", "historico": "Cliente prometeu pagar."})
    assert r.status_code == 201, r.text

    g = client.get("/api/financeiro/gestao", headers=cen.h_fin)
    assert g.status_code == 200, g.text
    g = g.json()
    assert g["recebiveis_abertos"]["valor"] == "24300.00"
    assert g["vencidos"]["valor"] == "6000.00" and g["vencidos_qtd"] == 1
    assert g["pagamentos_pendentes"]["valor"] == "4200.00" and g["aprovacoes_pendentes"] == 1
    assert g["pagamentos_pendentes"]["detalhe"] == "1 aguardam aprovação"
    assert g["saldo_gerencial"] is not None
    tipos = {(d["tipo"], d["titulo_id"], d["acao"]) for d in g["decisoes"]}
    assert ("vencido", vencido["id"], "Revisar recebível") in tipos
    assert ("aprovacao", pagar["id"], "Conferir aprovação") in tipos
    [c] = g["compromissos"]
    assert c["assunto"] == "Acompanhar parcela Ponto Norte" and c["valor_prometido"] == "6000.00"

    # aprovado sai da fila de decisões
    client.post(f"/api/financeiro/titulos/{pagar['id']}/aprovar", headers=cen.h_admin)
    g = client.get("/api/financeiro/gestao", headers=cen.h_fin).json()
    assert g["aprovacoes_pendentes"] == 0 and all(d["tipo"] != "aprovacao" for d in g["decisoes"])


def test_gestao_respeita_o_perfil(client, db, cen):
    novo_titulo(client, cen, direcao="pagar", valor="4200.00")
    criar_usuario(db, "Comercial", email="com@exemplo.com")
    h = auth(entrar(client, "com").json()["access_token"])
    g = client.get("/api/financeiro/gestao", headers=h)
    assert g.status_code == 200, g.text
    g = g.json()
    assert g["pagamentos_pendentes"] is None and g["saldo_gerencial"] is None and g["aprovacoes_pendentes"] is None
    assert all(d["tipo"] != "aprovacao" for d in g["decisoes"])
