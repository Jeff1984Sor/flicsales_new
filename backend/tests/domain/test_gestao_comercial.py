"""Testes de mesa da Gestão comercial (docs/contrato-gestao-comercial.md), com os números do protótipo."""

from datetime import date
from decimal import Decimal as D

import pytest

from app.domain import RegraViolada
from app.domain import gestao_comercial as dom
from app.domain.funil import ItemForecast
from app.domain.gestao_comercial import LinhaEquipe, MetaMes

HOJE = date(2026, 11, 7)
MARINA, LUCAS = 1, 2
PESSOAS = [MetaMes(1, D("50000"), MARINA, 1), MetaMes(2, D("30000"), LUCAS, 1)]
ABERTAS = [ItemForecast(D("24000"), 75), ItemForecast(D("18000"), 50), ItemForecast(D("12000"), 25),
           ItemForecast(D("9600"), 10)]


def test_periodo_do_mes():
    assert dom.periodo_do_mes(None, HOJE) == ("2026-11", date(2026, 11, 1), date(2026, 11, 30))
    assert dom.periodo_do_mes("2028-02", HOJE)[2] == date(2028, 2, 29)


@pytest.mark.parametrize("mes", ["2026-13", "2026-00", "11/2026", "2026-1", "0000-01", "2026-11-01", "abc"])
def test_mes_invalido(mes):
    with pytest.raises(RegraViolada, match="AAAA-MM"):
        dom.periodo_do_mes(mes, HOJE)


def test_numeros_do_prototipo():
    r = dom.apurar(metas=PESSOAS, ganhos=[D("20000"), D("12000")], abertas=ABERTAS)
    assert (r.meta, r.ganho, r.falta) == (D("80000.00"), D("32000.00"), D("48000.00"))
    assert r.ponderado == D("30960.00")  # 18000 + 9000 + 3000 + 960
    assert (r.previsao, r.descoberto) == (D("62960.00"), D("17040.00"))
    assert (r.realizado_pct, r.previsto_pct) == (40, 79)


def test_sem_meta_e_none_e_nao_zero():
    r = dom.apurar(metas=[], ganhos=[D("100")], abertas=[])
    assert (r.meta, r.falta, r.descoberto, r.realizado_pct, r.previsto_pct) == (None,) * 5
    assert (r.ganho, r.previsao) == (D("100.00"), D("100.00"))


def test_meta_superada_nao_fica_negativa():
    r = dom.apurar(metas=[MetaMes(1, D("100"), 1)], ganhos=[D("150")], abertas=[])
    assert (r.falta, r.descoberto, r.realizado_pct) == (D("0.00"), D("0.00"), 150)


def test_percentual():
    assert dom.percentual(D("1"), D("0")) is None and dom.percentual(1, None) is None
    assert dom.percentual(1, 8) == 13  # 12,5 → meio para cima
    assert dom.percentual(0, 5) == 0


def test_metas_pessoa_e_equipe_nao_somam_em_dobro():
    equipe = MetaMes(3, D("80000"), None, None)
    assert dom.metas_consideradas([*PESSOAS, equipe]) == PESSOAS
    assert dom.metas_consideradas([equipe]) == [equipe]
    assert dom.metas_consideradas([*PESSOAS, equipe], responsavel_id=LUCAS) == [PESSOAS[1]]
    assert dom.metas_consideradas([equipe], responsavel_id=LUCAS) == []


def test_metas_por_funil():
    equipe_f2 = MetaMes(3, D("10"), None, 2)
    assert dom.metas_consideradas([*PESSOAS, equipe_f2], funil_id=2) == [equipe_f2]
    assert dom.metas_consideradas([MetaMes(4, D("10"), MARINA, None)], funil_id=1) == []


def _alertas(**kw):
    return dom.alertas_do_negocio(**{"prazo_pendente": HOJE, "entrou_etapa_em": HOJE, "limite_dias": 10,
                                     "etapa": "Proposta", "hoje": HOJE, **kw})


def test_alertas():
    assert _alertas() == []  # prazo hoje não é atraso
    assert [a.tipo for a in _alertas(prazo_pendente=None)] == ["sem_proxima_acao"]
    atrasada = _alertas(prazo_pendente=date(2026, 11, 5))[0]
    assert atrasada.tipo == "acao_atrasada" and "05/11/2026; 2 dias de atraso" in atrasada.motivo
    assert "1 dia de atraso" in _alertas(prazo_pendente=date(2026, 11, 6))[0].motivo


def test_etapa_prolongada_so_depois_do_limite():
    assert _alertas(entrou_etapa_em=date(2026, 10, 28)) == []  # exatamente 10 dias
    a = _alertas(entrou_etapa_em=date(2026, 10, 27))[0]
    assert a.tipo == "etapa_prolongada" and a.motivo == "11 dias em Proposta; referência configurada de 10 dias."
    assert _alertas(entrou_etapa_em=date(2020, 1, 1), limite_dias=None) == []


def test_ordem_prioridade():
    sem, atraso = _alertas(prazo_pendente=None), _alertas(prazo_pendente=date(2026, 11, 1))
    negocios = [("ok", [], D("99")), ("atraso", atraso, D("50")), ("sem", sem, D("1")), ("sem maior", sem, D("2"))]
    ordem = sorted(negocios, key=lambda n: dom.ordem_prioridade(n[1], n[2], 1))
    assert [n[0] for n in ordem] == ["sem maior", "sem", "atraso", "ok"]


def test_equipe_alfabetica_e_sem_divisao_por_zero():
    linhas = [LinhaEquipe(MARINA, "Marina", ganhos=[D("20000")], carteira=[D("24000"), D("12000")]),
              LinhaEquipe(LUCAS, "Lucas", ganhos=[D("12000")], perdidas_qtd=1, atencao_qtd=2),
              LinhaEquipe(3, "ana")]
    ana, lucas, marina = dom.resumo_equipe(linhas, PESSOAS)
    assert [p["nome"] for p in (ana, lucas, marina)] == ["ana", "Lucas", "Marina"]
    assert (ana["meta"], ana["atingimento_pct"], ana["conversao_pct"]) == (None, None, None)
    assert (lucas["atingimento_pct"], lucas["conversao_pct"], lucas["encerradas_qtd"]) == (40, 50, 2)
    assert (marina["carteira"], marina["conversao_pct"]) == (D("36000.00"), 100)


def test_leitura():
    r = dom.apurar(metas=PESSOAS, ganhos=[D("32000")], abertas=ABERTAS)
    t = dom.leitura(r, abertas_qtd=4, abertas_valor=D("63600"), atencao_qtd=1, sem_previsao_qtd=2)
    assert t["titulo"] == "A previsão ainda deixa R$ 17.040,00 para buscar."
    assert t["texto"] == ("4 negócios previstos para o mês somam R$ 63.600,00. 1 precisa de atenção do gestor. "
                          "Outros 2 estão sem previsão e não entram no forecast.")
    sem_meta = dom.apurar(metas=[], ganhos=[], abertas=[])
    assert dom.leitura(sem_meta, abertas_qtd=0, abertas_valor=D("0"), atencao_qtd=0, sem_previsao_qtd=0) == {
        "titulo": "Defina uma meta para acompanhar o resultado.",
        "texto": "Nenhum negócio aberto tem fechamento previsto para o mês."}
    coberta = dom.apurar(metas=[MetaMes(1, D("10"), 1)], ganhos=[D("10")], abertas=[])
    assert "cobre a meta" in dom.leitura(coberta, abertas_qtd=1, abertas_valor=D("1"), atencao_qtd=0,
                                         sem_previsao_qtd=1)["titulo"]


def test_situacao_do_plano():
    assert dom.situacao_do_plano(status="concluida", prazo=date(2026, 1, 1), hoje=HOJE) == "concluida"
    assert dom.situacao_do_plano(status="pendente", prazo=date(2026, 11, 6), hoje=HOJE) == "atrasada"
    assert dom.situacao_do_plano(status="pendente", prazo=HOJE, hoje=HOJE) == "programada"


def test_validar_acao():
    ok = {"resultado": "aberta", "assunto": "  Ligar  ", "prazo": HOJE, "hoje": HOJE}
    assert dom.validar_acao(**ok) == "Ligar"
    for troca, msg in (({"resultado": "ganha"}, "encerrada"), ({"assunto": "  "}, "Informe a próxima ação"),
                       ({"assunto": "x" * 181}, "180"), ({"prazo": date(2026, 11, 6)}, "a partir de hoje")):
        with pytest.raises(RegraViolada, match=msg):
            dom.validar_acao(**{**ok, **troca})
