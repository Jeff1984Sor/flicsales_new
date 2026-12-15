"""Domínio da parte 4 do Comercial (testes de mesa): condições comerciais, valores da oportunidade, perda, anotação,
forecast por mês, unidade da meta, variáveis de modelo, leitura sem próxima ação e Cco no envio."""

from datetime import date
from decimal import Decimal as D

import pytest

from app.domain import RegraViolada
from app.domain import condicoes as c
from app.domain import envio as dom_envio
from app.domain import leitura as lei
from app.domain import oportunidade as dop
from app.domain import painel_comercial as pc
from app.domain import variaveis_modelo as vm


# ------------------------------------------------------------------------------------------------ condições comerciais
def test_calcular_tabela_de_mesa():
    itens = [c.Item(D("1"), D("10000")),  # implantação (único)
             c.Item(D("2"), D("1500"), D("10"), True, "mensal", "Fidelidade 12 meses")]  # 2 × 1500 − 10% = 2700
    r = c.calcular(itens, 12)
    assert (r.valor_unico, r.valor_recorrente, r.frequencia, r.valor_recorrente_mensal) == (
        D("10000.00"), D("2700.00"), "mensal", D("2700.00"))
    assert r.valor_contrato == D("42400.00")  # 10000 + 2700 × 12
    assert "vigência" in r.formula


@pytest.mark.parametrize(("freq", "valor", "mensal"), [
    ("diaria", "10", "300.00"), ("semanal", "100", "433.33"), ("mensal", "500", "500.00"),
    ("semestral", "600", "100.00"), ("anual", "1200", "100.00")])
def test_mensal_equivalente_por_frequencia(freq, valor, mensal):
    assert c.mensal_equivalente(D(valor), freq) == D(mensal)
    r = c.calcular([c.Item(D("1"), D(valor), recorrente=True, frequencia=freq)], 10)
    assert r.frequencia == freq and r.valor_recorrente == D(valor).quantize(D("0.01"))
    assert r.valor_contrato == D(mensal) * 10


def test_frequencias_misturadas_viram_mensal():
    r = c.calcular([c.Item(D("1"), D("12000"), recorrente=True, frequencia="anual"),
                    c.Item(D("1"), D("500"), recorrente=True, frequencia="mensal")], 12)
    assert r.frequencia == "mensal" and r.valor_recorrente == r.valor_recorrente_mensal == D("1500.00")
    assert r.valor_contrato == D("18000.00")


def test_sem_itens_zera_e_validacoes_do_item():
    r = c.calcular([], 12)
    assert (r.valor_unico, r.valor_recorrente, r.frequencia, r.valor_contrato) == (D("0"), D("0"), None, D("0"))
    with pytest.raises(RegraViolada, match="justificativa do desconto"):
        c.calcular([c.Item(D("1"), D("100"), D("5"))], 12)
    with pytest.raises(RegraViolada, match="Quantidade deve ser positiva"):
        c.calcular([c.Item(D("0"), D("100"))], 12)
    with pytest.raises(RegraViolada, match="Quantidade deve ser positiva"):
        c.calcular([c.Item(D("1"), D("100"), D("101"), justificativa_desconto="x")], 12)
    with pytest.raises(RegraViolada, match="frequência"):
        c.calcular([c.Item(D("1"), D("100"), recorrente=True)], 12)
    with pytest.raises(RegraViolada, match="Frequência inválida"):
        c.calcular([c.Item(D("1"), D("100"), recorrente=True, frequencia="quinzenal")], 12)
    for vig in (0, 121, None):
        with pytest.raises(RegraViolada, match="1 a 120 meses"):
            c.calcular([], vig)
    with pytest.raises(RegraViolada, match="Venda ganha"):
        c.validar_edicao("ganha")
    c.validar_edicao("aberta")
    c.validar_edicao("perdida")


def test_preencher_do_produto():
    prod = c.ProdutoRef(nome="Consultoria mensal", preco_referencia=D("1500"), recorrente=True, frequencia=None)
    campos = c.preencher_do_produto({}, prod)
    assert campos == {"descricao": "Consultoria mensal", "preco_unitario": D("1500.00"), "recorrente": True,
                      "frequencia": "mensal"}  # recorrente sem frequência = mensal
    campos = c.preencher_do_produto({"descricao": "Sob medida", "preco_unitario": "900", "frequencia": "anual"}, prod)
    assert campos["descricao"] == "Sob medida" and campos["preco_unitario"] == D("900.00")
    assert campos["frequencia"] == "anual"
    assert c.preencher_do_produto({"recorrente": False}, prod)["frequencia"] is None
    sem_preco = c.ProdutoRef(nome="X", preco_referencia=None, recorrente=False, frequencia=None)
    with pytest.raises(RegraViolada, match="preço unitário"):
        c.preencher_do_produto({}, sem_preco)
    with pytest.raises(RegraViolada, match="descrição"):
        c.preencher_do_produto({"preco_unitario": "10"}, None)


def _v(**kw):
    base = dict(valor_unico=D("0"), valor_recorrente=D("0"), frequencia=None, valor_recorrente_mensal=D("0"),
                valor_contrato=D("0"), vigencia_meses=12)
    return c.Valores(**{**base, **kw})


def test_novos_valores_manuais():
    v = c.novos_valores(_v(), {"valor_unico": "5000", "valor_recorrente": "1200", "frequencia": "anual"},
                        com_itens=False, criando=True)
    assert (v.valor_recorrente, v.frequencia, v.valor_recorrente_mensal, v.valor_contrato) == (
        D("1200.00"), "anual", D("100.00"), D("1200.00"))  # contrato = soma da recorrência (não soma o valor único)
    # legado: só valor_recorrente_mensal → frequência mensal
    v = c.novos_valores(_v(), {"valor_recorrente_mensal": "900"}, com_itens=False)
    assert (v.valor_recorrente, v.frequencia, v.valor_recorrente_mensal) == (D("900.00"), "mensal", D("900.00"))
    # contrato digitado prevalece; nada mudou = contrato mantido
    v = c.novos_valores(_v(valor_unico=D("10")), {"valor_unico": "10", "valor_contrato": "777"}, com_itens=False)
    assert v.valor_contrato == D("777.00")
    atual = _v(valor_unico=D("10"), valor_contrato=D("0"))
    assert c.novos_valores(atual, {"valor_unico": "10"}, com_itens=False) == atual
    with pytest.raises(RegraViolada, match="frequência"):
        c.novos_valores(_v(), {"valor_recorrente": "100"}, com_itens=False)
    with pytest.raises(RegraViolada, match="negativos"):
        c.novos_valores(_v(), {"valor_unico": "-1"}, com_itens=False)
    with pytest.raises(RegraViolada, match="contrato não pode ser negativo"):
        c.novos_valores(_v(), {"valor_contrato": "-1"}, com_itens=False)


def test_novos_valores_com_itens_sao_somente_leitura():
    atual = _v(valor_unico=D("100"), frequencia="mensal", valor_recorrente=D("10"), valor_recorrente_mensal=D("10"),
               valor_contrato=D("220"))
    assert c.novos_valores(atual, {"valor_unico": "100.00", "frequencia": "Mensal"}, com_itens=True) == atual
    with pytest.raises(RegraViolada, match="Condições comerciais"):
        c.novos_valores(atual, {"valor_unico": "101"}, com_itens=True)
    assert c.novos_valores(atual, {"vigencia_meses": 24}, com_itens=True).vigencia_meses == 24


def test_contrato_nao_dobra_quando_valor_unico_ja_era_o_total():
    """Oportunidades de antes da parte 4: valor único = total da recorrência, contrato gravado zerado."""
    antiga = _v(valor_unico=D("216000"), valor_recorrente=D("18000"), frequencia="mensal",
                valor_recorrente_mensal=D("18000"))
    ver = lambda v: c.contrato_efetivo(valor_contrato=v.valor_contrato, valor_unico=v.valor_unico,  # noqa: E731
                                       valor_recorrente_mensal=v.valor_recorrente_mensal, vigencia_meses=v.vigencia_meses)
    assert ver(antiga) == D("216000.00")
    assert ver(c.novos_valores(antiga, {"vigencia_meses": 24}, com_itens=False)) == D("432000.00")
    assert ver(_v(valor_unico=D("5000"))) == D("5000.00")  # sem recorrência, vale o valor digitado


def test_contrato_efetivo_e_itens_para_proposta():
    assert c.contrato_efetivo(valor_contrato=D("0"), valor_unico=D("100"), valor_recorrente_mensal=D("10"),
                              vigencia_meses=12) == D("120.00")
    assert c.contrato_efetivo(valor_contrato=D("50"), valor_unico=D("100"), valor_recorrente_mensal=D("10"),
                              vigencia_meses=12) == D("50.00")
    copia, soma = c.itens_para_proposta([
        {"descricao": "A", "quantidade": D("2"), "preco_unitario": D("10"), "desconto_pct": D("0"), "total": D("20")},
        {"descricao": "B", "quantidade": D("1.5"), "preco_unitario": D("100"), "desconto_pct": D("10"),
         "justificativa_desconto": "volume", "recorrente": True, "frequencia": "mensal", "total": D("135")}])
    assert soma == D("155.00")
    assert copia[1] == {"descricao": "B", "quantidade": "1.5", "preco_unitario": "100.00", "desconto_pct": "10",
                        "justificativa_desconto": "volume", "recorrente": True, "frequencia": "mensal",
                        "total": "135.00"}
    assert "Consultoria · qtd 2 · R$ 3.000,00 (mensal)" == c.texto_item("Consultoria", D("2"), D("3000"), True,
                                                                         "mensal")


# ------------------------------------------------------------------------------------------------ oportunidade
def test_interesse_perda_anotacao_e_para():
    assert [dop.normalizar_interesse(x) for x in ("Alto", "médio", "MEDIO", "baixo", "", None)] == [
        "alto", "medio", "medio", "baixo", None, None]
    with pytest.raises(RegraViolada, match="Baixo, Médio ou Alto"):
        dop.normalizar_interesse("Altíssimo")
    assert dop.rotulo_interesse("medio") == "Médio" and dop.rotulo_interesse(None, "Alto") == "Alto"
    assert dop.interesse_de("Médio") == "medio" and dop.interesse_de("Muito alto") is None
    assert dop.interesse_de(None) is None

    lista = ["Preço", "Sem orçamento"]
    assert dop.validar_motivo_perda("  preco ", lista) == "Preço"
    assert dop.validar_motivo_perda("Qualquer texto", []) == "Qualquer texto"  # sem lista = compatível
    with pytest.raises(RegraViolada, match="Informe o motivo da perda"):
        dop.validar_motivo_perda(" ", lista)
    with pytest.raises(RegraViolada, match="Motivos de perda"):
        dop.validar_motivo_perda("Outro", lista)
    assert dop.validar_observacao_perda("  ") is None
    with pytest.raises(RegraViolada, match="5000"):
        dop.validar_observacao_perda("x" * 5001)

    assert dop.validar_anotacao("  Cliente pediu revisão  ") == "Cliente pediu revisão"
    with pytest.raises(RegraViolada, match="Escreva a anotação"):
        dop.validar_anotacao("   ")
    with pytest.raises(RegraViolada, match="5000"):
        dop.validar_anotacao("x" * 5001)

    assert dop.sem_proxima_acao(resultado="aberta", atividades_pendentes=0)
    assert not dop.sem_proxima_acao(resultado="aberta", atividades_pendentes=1)
    assert not dop.sem_proxima_acao(resultado="ganha", atividades_pendentes=0)

    assert dop.validar_para_contatos([3, 2, 3], {2, 3}) == [3, 2]
    with pytest.raises(RegraViolada, match="ao menos um contato"):
        dop.validar_para_contatos([], {1})
    with pytest.raises(RegraViolada, match="associados a esta oportunidade"):
        dop.validar_para_contatos([9], {1})
    assert dop.emails_dos_contatos([("Ana", "ana@x.com")]) == ["ana@x.com"]
    with pytest.raises(RegraViolada, match="Beto sem e-mail"):
        dop.emails_dos_contatos([("Ana", "ana@x.com"), ("Beto", None)])


def test_leitura_sem_atividade_pendente():
    hoje = date(2026, 11, 10)
    com = lei.OportunidadeResumo(1, "Com atividade", None, "Entrada", D("10"), proxima_acao=None,
                                 atividade_pendente=True)
    sem = lei.OportunidadeResumo(2, "Sem atividade", None, "Entrada", D("20"), proxima_acao="texto antigo",
                                 atividade_pendente=False)
    legado = lei.OportunidadeResumo(3, "Legado", None, "Entrada", D("5"), proxima_acao=None)
    r = lei.ler_momento(hoje=hoje, oportunidades=[com, sem, legado])
    ids = [e["registro"]["id"] for e in r["evidencias"]]
    assert ids == [2, 3]  # a com atividade pendente não aparece; o texto antigo não conta quando há o dado novo
    assert "sem atividade pendente vinculada" in r["evidencias"][0]["trecho"]
    assert "sem próxima ação" in r["evidencias"][1]["trecho"]


# ------------------------------------------------------------------------------------------------ Hoje e metas
def test_forecast_mensal_e_resumo_de_nomes():
    hoje = date(2026, 11, 20)
    ops = [pc.OportunidadeMes(1, "Ganha nov", "ganha", D("1000"), ganha_em=date(2026, 11, 3)),
           pc.OportunidadeMes(2, "Prevista nov", "aberta", D("500"), previsao_fechamento=date(2026, 11, 30)),
           pc.OportunidadeMes(3, "Prevista jan", "aberta", D("300"), previsao_fechamento=date(2027, 1, 5)),
           pc.OportunidadeMes(4, "Fora", "aberta", D("999"), previsao_fechamento=date(2027, 3, 1)),
           pc.OportunidadeMes(5, "Perdida", "perdida", D("50"), previsao_fechamento=date(2026, 11, 25)),
           pc.OportunidadeMes(6, "Ganha out", "ganha", D("70"), ganha_em=date(2026, 10, 30))]
    linhas = pc.forecast_mensal(hoje, ops)
    assert [(x["mes_nome"], x["ano"]) for x in linhas] == [("Novembro", 2026), ("Dezembro", 2026),
                                                          ("Janeiro", 2027), ("Fevereiro", 2027)]
    nov = linhas[0]
    assert (nov["realizado"], nov["previsao"]) == (D("1000.00"), D("500.00"))
    assert nov["oportunidades_resumo"] == "Ganha nov, Prevista nov"
    assert [o["situacao"] for o in nov["oportunidades"]] == ["ganha", "prevista"]
    assert linhas[2]["previsao"] == D("300.00") and linhas[1]["previsao"] == D("0.00")
    assert pc.resumo_nomes(["A", "B", "C", "D", "E"]) == "A, B, C +2" and pc.resumo_nomes([]) == ""


def test_unidade_da_meta():
    assert pc.validar_unidade_meta("taxa_conversao", None, D("40")) == "percentual"
    assert pc.validar_unidade_meta("receita_unica_ganha", "moeda", D("1000")) == "moeda"
    assert pc.validar_unidade_meta("vendas_ganhas", None, D("3")) == "numero"
    with pytest.raises(RegraViolada, match="percentual"):
        pc.validar_unidade_meta("taxa_conversao", "moeda", D("40"))
    with pytest.raises(RegraViolada, match="0 a 100%"):
        pc.validar_unidade_meta("taxa_conversao", "percentual", D("120"))
    with pytest.raises(RegraViolada, match="valor"):
        pc.validar_unidade_meta("mrr_novo", "numero", D("1"))


# ------------------------------------------------------------------------------------------------ variáveis de modelo
def test_catalogo_de_variaveis():
    cat = vm.catalogo([vm.CampoCustomInfo("empresa", "setor_x", "Setor X"),
                       vm.CampoCustomInfo("oportunidade", "interesse", "Interesse")])
    nomes = [g["nome"] for g in cat["grupos"]]
    assert nomes == ["Geral", "Oportunidade", "Empresa", "Pessoas (contatos)", "Produtos e serviços"]
    geral = [v["chave"] for v in cat["grupos"][0]["secoes"][0]["variaveis"]]
    assert geral == ["usuario.nome", "responsavel.nome", "usuario.assinatura", "responsavel.assinatura",
                     "assinatura.padrao"]
    emp = cat["grupos"][2]["secoes"]
    assert [s["nome"] for s in emp] == ["Campos padrões", "Campos personalizados"]
    assert {"chave": "empresa.nome", "rotulo": "Nome"} in emp[0]["variaveis"]
    assert emp[1]["variaveis"] == [{"chave": "empresa.custom.setor_x", "rotulo": "Setor X"}]
    op = [v["chave"] for v in cat["grupos"][1]["secoes"][0]["variaveis"]]
    assert "oportunidade.empresa" in op and "oportunidade.valor_contrato" in op and "oportunidade.titulo" in op
    assert len(op) == len(set(op))
    contato = [v["chave"] for v in cat["grupos"][3]["secoes"][0]["variaveis"]]
    assert "contato.nome" in contato and "contato.email" in contato
    assert "produto.total" in [v["chave"] for v in cat["grupos"][4]["secoes"][0]["variaveis"]]


def test_valores_e_formatacao_das_variaveis():
    assert vm.formatar(D("1234.5"), "valor_contrato") == "R$ 1.234,50"
    assert vm.formatar(D("2.50"), "quantidade") == "2,5"
    assert vm.formatar(date(2026, 11, 3)) == "03/11/2026"
    assert vm.formatar(["A", "B"]) == "A, B" and vm.formatar(True) == "Sim" and vm.formatar("  ") is None
    v = vm.valores_objeto("oportunidade", {"titulo": "Projeto", "empresa_id": "Aurora"}, {"interesse": "Alto"},
                          legado_custom=True)
    assert v == {"oportunidade.titulo": "Projeto", "oportunidade.empresa": "Aurora",
                 "oportunidade.custom.interesse": "Alto", "oportunidade.interesse": "Alto"}
    assert vm.assinatura_padrao(" ", "Marina") == "Marina" and vm.assinatura_padrao("Org", "Marina") == "Org"


# ------------------------------------------------------------------------------------------------ envio com Cco
def test_mensagem_com_copia_oculta():
    m = dom_envio.validar_mensagem(para=["a@x.com"], cc=["b@x.com"], bcc=["B@x.com", "c@x.com", "a@x.com", "c@x.com"],
                                   assunto="Oi", corpo="Texto")
    assert m.bcc == ["c@x.com"]  # quem já está em Para/Cc sai do Cco; sem repetir
    assert "Cco: c@x.com" in dom_envio.conteudo_comunicacao(m)
    assert dom_envio.validar_mensagem(para=["a@x.com"], cc=None, assunto="Oi", corpo="x").bcc == []
    with pytest.raises(RegraViolada, match="no máximo 20"):
        dom_envio.validar_mensagem(para=["a@x.com"], cc=[], bcc=[f"p{i}@x.com" for i in range(20)], assunto="Oi",
                                   corpo="x")
