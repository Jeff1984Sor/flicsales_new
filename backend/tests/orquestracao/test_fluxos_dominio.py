"""Testes de mesa do domínio dos fluxos de trabalho (app/domain/fluxos.py)."""

from datetime import date
from decimal import Decimal

import pytest

from app.domain import RegraViolada
from app.domain import fluxos as dom


# ------------------------------------------------------------------------------------------------ validação
@pytest.mark.parametrize("v", ["0", "100", "5", "12.5", 7])
def test_percentual_aceita_0_a_100(v):
    assert dom.validar_percentual(v) == Decimal(str(v)).quantize(Decimal("0.01"))


@pytest.mark.parametrize("v", ["-1", "100.01", "abc", "", None])
def test_percentual_fora_da_faixa(v):
    with pytest.raises(RegraViolada):
        dom.validar_percentual(v)


def test_limite_nao_negativo():
    assert dom.validar_limite("0") == Decimal("0.00")
    assert dom.validar_limite("3000") == Decimal("3000.00")
    with pytest.raises(RegraViolada, match="negativo"):
        dom.validar_limite("-0.01")


@pytest.mark.parametrize("v,ok", [(1, True), ("3", True), (0, False), (-2, False), ("1.5", False), ("x", False)])
def test_atraso_minimo_inteiro_positivo(v, ok):
    if ok:
        assert dom.validar_atraso(v) == int(v)
    else:
        with pytest.raises(RegraViolada):
            dom.validar_atraso(v)


@pytest.mark.parametrize("v,ok", [(0, True), (30, True), (2, True), (31, False), (-1, False), ("2.5", False)])
def test_prazo_0_a_30(v, ok):
    if ok:
        assert dom.validar_prazo(v) == v
    else:
        with pytest.raises(RegraViolada, match="0 a 30"):
            dom.validar_prazo(v)


def test_nome_da_tarefa_obrigatorio_e_variaveis_permitidas():
    assert dom.validar_tarefa(" Revisar {{empresa}} com {{contato}} ") == "Revisar {{empresa}} com {{contato}}"
    with pytest.raises(RegraViolada, match="nome da tarefa"):
        dom.validar_tarefa("  ")
    with pytest.raises(RegraViolada, match=r"\{\{cpf\}\}"):
        dom.validar_tarefa("Ligar {{cpf}}")


def test_renderizar_tarefa():
    assert dom.renderizar_tarefa("Primeiro contato com {{contato}} · {{empresa}}",
                                 {"empresa": "Brisa", "contato": None}) == "Primeiro contato com contato · Brisa"


def test_maior_que_e_estrito():
    assert dom.maior_que(Decimal("5.01"), "5")
    assert not dom.maior_que(Decimal("5"), "5")
    assert not dom.maior_que(Decimal("3000.00"), Decimal("3000"))
    assert dom.maior_que(Decimal("4200"), Decimal("3000"))


def test_normalizar_config_rascunho_aceita_incompleto_ativacao_exige():
    cfg = dom.normalizar_config("aprovacao", "comercial", {"comercial": {"tarefa": "Aprovar {{empresa}}"}},
                                completo=False)
    assert cfg["comercial"]["tarefa"] == "Aprovar {{empresa}}"
    with pytest.raises(RegraViolada, match="desconto"):
        dom.normalizar_config("aprovacao", "comercial", {"comercial": {"tarefa": "x"}}, completo=True)
    with pytest.raises(RegraViolada, match="entre 0 e 100"):
        dom.normalizar_config("aprovacao", "comercial", {"comercial": {"regra": {"desconto_pct": "120"}}},
                              completo=False)


def test_geral_valida_os_dois_ramos_e_aponta_a_area():
    comercial = {"regra": {"desconto_pct": "5"}, "responsavel_id": 1, "tarefa": "Aprovar", "prazo_dias": 1}
    with pytest.raises(RegraViolada, match="^Financeiro: "):
        dom.normalizar_config("aprovacao", "geral", {"comercial": comercial, "financeiro": {"responsavel_id": 2}},
                              completo=True)
    cfg = dom.normalizar_config("aprovacao", "geral", {
        "comercial": comercial,
        "financeiro": {"regra": {"valor_limite": "3000"}, "responsavel_id": 2, "tarefa": "Pagar", "prazo_dias": 1}},
        completo=True)
    assert cfg["financeiro"]["regra"] == {"valor_limite": "3000.00"}
    assert set(cfg) == {"comercial", "financeiro"}


def test_ramo_financeiro_nunca_recebe_playbook():
    cfg = dom.normalizar_config("tarefa", "geral", {
        "comercial": {"regra": {"funil_id": 1, "etapa_id": 2}, "tarefa": "A", "prazo_dias": 2,
                      "playbook": {"modo": "automatico"}, "exigir_consulta": True},
        "financeiro": {"regra": {"atraso_minimo_dias": 1}, "responsavel_id": 5, "tarefa": "B", "prazo_dias": 2,
                       "playbook": {"modo": "especifico", "playbook_id": 9}, "exigir_consulta": True}},
        completo=True)
    assert cfg["comercial"]["playbook"]["modo"] == "automatico" and cfg["comercial"]["exigir_consulta"] is True
    assert cfg["financeiro"]["playbook"] == {"modo": "nenhum", "playbook_id": None}
    assert cfg["financeiro"]["exigir_consulta"] is False
    assert cfg["comercial"]["responsavel"] == "registro"


def test_ramo_fora_da_aplicacao_e_descartado():
    cfg = dom.normalizar_config("revisao", "comercial", {"comercial": {"responsavel_id": 1}, "financeiro": {"x": 1}},
                                completo=False)
    assert set(cfg) == {"comercial"}


def test_distribuicao_exige_participantes_e_forma_valida():
    with pytest.raises(RegraViolada, match="participa"):
        dom.normalizar_config("distribuicao", "comercial", {"comercial": {
            "regra": {"origem": "Site"}, "tarefa": "x", "prazo_dias": 1}}, completo=True)
    with pytest.raises(RegraViolada, match="forma"):
        dom.normalizar_config("distribuicao", "comercial", {"comercial": {"forma": "sorteio"}}, completo=False)
    with pytest.raises(RegraViolada, match="origem"):
        dom.normalizar_config("distribuicao", "comercial", {"comercial": {"regra": {"origem": "Feira"}}},
                              completo=False)


# ------------------------------------------------------------------------------------------------ conflitos
def _d(i, modelo, aplicacao, config, nome=None):
    return dom.DefFluxo(i, nome or f"F{i}", modelo, aplicacao, config)


def test_conflito_distribuicao_todas_conflita_com_qualquer_origem():
    site = _d(1, "distribuicao", "comercial", {"comercial": {"regra": {"origem": "Site"}}}, "Leads do site")
    evento = _d(2, "distribuicao", "comercial", {"comercial": {"regra": {"origem": "Evento"}}})
    todas = _d(3, "distribuicao", "comercial", {"comercial": {"regra": {"origem": "Todas"}}})
    assert dom.conflitos(evento, [site]) == []
    cs = dom.conflitos(todas, [site])
    assert cs and cs[0].fluxo_nome == "Leads do site" and "Pause “Leads do site”" in cs[0].mensagem()
    assert dom.conflitos(site, [todas])


def test_conflito_tarefa_compara_funil_e_etapa():
    a = _d(1, "tarefa", "comercial", {"comercial": {"regra": {"funil_id": 1, "etapa_id": 2}}})
    b = _d(2, "tarefa", "comercial", {"comercial": {"regra": {"funil_id": 1, "etapa_id": 3}}})
    c = _d(3, "tarefa", "comercial", {"comercial": {"regra": {"funil_id": 1, "etapa_id": 2}}})
    assert dom.conflitos(b, [a]) == []
    assert dom.conflitos(c, [a])[0].fluxo_id == 1


def test_conflito_aprovacao_revisao_e_financeiro_sempre_sobrepoem():
    a = _d(1, "aprovacao", "comercial", {"comercial": {"regra": {"desconto_pct": "5"}}})
    b = _d(2, "aprovacao", "comercial", {"comercial": {"regra": {"desconto_pct": "20"}}})
    assert dom.conflitos(b, [a])
    pag = _d(3, "aprovacao", "financeiro", {"financeiro": {"regra": {"valor_limite": "3000"}}})
    assert dom.conflitos(b, [pag]) == []  # áreas diferentes
    assert dom.conflitos(_d(4, "revisao", "financeiro", {}), [_d(5, "revisao", "comercial", {})]) == []


def test_conflito_geral_valida_os_dois_ramos():
    pag = _d(3, "aprovacao", "financeiro", {"financeiro": {"regra": {"valor_limite": "3000"}}}, "Pagamentos")
    geral = _d(9, "aprovacao", "geral", {"comercial": {"regra": {"desconto_pct": "5"}},
                                          "financeiro": {"regra": {"valor_limite": "1000"}}})
    cs = dom.conflitos(geral, [pag])
    assert [(c.fluxo_nome, c.modulo) for c in cs] == [("Pagamentos", "financeiro")]
    # e um fluxo do mesmo modelo e outro modelo não conflitam; ele mesmo também não
    assert dom.conflitos(geral, [geral]) == []
    assert dom.conflitos(geral, [_d(4, "tarefa", "financeiro", {})]) == []


# ------------------------------------------------------------------------------------------------ frase e calendário
def test_frase_da_regra_comercial_e_geral():
    nm = dom.Nomes(usuarios={1: "Marina", 2: "Francine", 3: "Lucas"}, etapas={7: "Discovery"}, funis={1: "Serviços B2B"})
    f = dom.frase("aprovacao", "comercial", {"comercial": {"regra": {"desconto_pct": "5.00"}, "responsavel_id": 1,
                                                           "prazo_dias": 1}}, nm)
    assert f["regra"] == "Desconto maior que 5%"
    assert f["quando"] == "Proposta encaminhada para aprovação"
    assert "Marina recebe a aprovação em até 1 dia útil" in f["resumo"]
    assert f["calendario"] == "Calendário: segunda a sexta, sem feriados configurados (America/Sao_Paulo)"
    g = dom.frase("aprovacao", "geral", {"comercial": {"regra": {"desconto_pct": "5"}, "responsavel_id": 1},
                                         "financeiro": {"regra": {"valor_limite": "3000"}, "responsavel_id": 2}}, nm)
    assert g["regra"] == "Comercial: Desconto maior que 5% · Financeiro: Pagamento maior que R$ 3.000,00"
    assert g["quando"] == "Proposta encaminhada para aprovação ou pagamento encaminhado para aprovação"
    assert g["responsavel"] == "Comercial: Marina · Financeiro: Francine"
    d = dom.frase("distribuicao", "comercial", {"comercial": {"regra": {"origem": "Site"}, "participantes": [1, 3],
                                                              "forma": "alternada"}}, nm)
    assert d["responsavel"] == "Marina e Lucas · alternada"
    t = dom.frase("tarefa", "comercial", {"comercial": {"regra": {"funil_id": 1, "etapa_id": 7}, "prazo_dias": 2,
                                                        "tarefa": "Consultar", "responsavel": "registro",
                                                        "playbook": {"modo": "automatico"}, "exigir_consulta": True}}, nm)
    assert t["regra"] == "Etapa: Discovery · funil Serviços B2B"
    assert "Automático conforme funil e etapa · consulta obrigatória" in t["resumo"]


def test_dias_uteis_seg_a_sex():
    sexta = date(2026, 11, 6)
    assert dom.somar_dias_uteis(sexta, 0) == sexta
    assert dom.somar_dias_uteis(sexta, 1) == date(2026, 11, 9)  # segunda
    assert dom.somar_dias_uteis(sexta, 2) == date(2026, 11, 10)
    assert dom.somar_dias_uteis(date(2026, 11, 7), 1) == date(2026, 11, 9)  # sábado → segunda
    assert dom.somar_dias_uteis(date(2026, 11, 2), 5) == date(2026, 11, 9)
    assert dom.dias_texto(0) == "no mesmo dia" and dom.dias_texto(1) == "em até 1 dia útil"


# ------------------------------------------------------------------------------------------------ distribuição
def test_alternancia_marina_lucas_marina():
    marina, lucas = 3, 4
    ultimo = None
    escolhidos = []
    for _ in range(3):
        ultimo = dom.escolher_participante([marina, lucas], {marina, lucas}, "alternada", ultimo_id=ultimo)
        escolhidos.append(ultimo)
    assert escolhidos == [marina, lucas, marina]


def test_alternancia_pula_inativo_e_sem_elegivel_devolve_none():
    assert dom.escolher_participante([1, 2, 3], {1, 3}, "alternada", ultimo_id=1) == 3
    assert dom.escolher_participante([1, 2, 3], {1, 3}, "alternada", ultimo_id=3) == 1
    assert dom.escolher_participante([1, 2], set(), "alternada", ultimo_id=None) is None


def test_menor_carteira_com_desempate_pela_ordem():
    assert dom.escolher_participante([5, 6, 7], {5, 6, 7}, "menor_carteira", ultimo_id=None,
                                     carteira={5: 3, 6: 1, 7: 1}) == 6
    assert dom.escolher_participante([7, 6], {6, 7}, "menor_carteira", ultimo_id=None, carteira={}) == 7


# ------------------------------------------------------------------------------------------------ máquina de situações
def test_acoes_por_situacao_e_motivo_obrigatorio():
    assert dom.acoes_permitidas("aguardando_aprovacao", "aprovacao") == ("aprovar", "ajustes", "reprovar")
    assert dom.acoes_permitidas("aguardando_revisao", "revisao") == ("concluir", "ajustes")
    assert dom.acoes_permitidas("excecao", "distribuicao") == ("reprocessar", "atribuir")
    assert dom.acoes_permitidas("excecao", "aprovacao") == ("reprocessar",)
    assert dom.acoes_permitidas("aprovado", "aprovacao") == ()
    with pytest.raises(RegraViolada, match="motivo"):
        dom.validar_decisao("aguardando_aprovacao", "aprovacao", "reprovar", "  ")
    with pytest.raises(RegraViolada, match="não se aplica"):
        dom.validar_decisao("aprovado", "aprovacao", "aprovar", None)
    assert dom.validar_decisao("aguardando_aprovacao", "aprovacao", "ajustes", " Rever prazo ") == "Rever prazo"
    assert dom.proxima_situacao("reenviar", "revisao") == "aguardando_revisao"
    assert dom.proxima_situacao("reenviar", "aprovacao") == "aguardando_aprovacao"


def test_carimbo_muda_com_o_conteudo():
    assert dom.carimbo(1, "18000.00", "10") == dom.carimbo(1, "18000.00", "10")
    assert dom.carimbo(1, "18000.00", "10") != dom.carimbo(2, "18000.00", "10")


def test_carimbo_ignora_casas_decimais_do_banco():
    assert dom.carimbo(Decimal("10"), Decimal("18000")) == dom.carimbo(Decimal("10.00"), Decimal("18000.00"))
