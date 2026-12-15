"""Hoje do Comercial e Metas (contrato parte 4, §2.1 e §2.7). Funções puras, com fórmula visível.

Forecast por mês (Hoje): mês atual + os 3 seguintes.
    Realizado (R$) = Σ valor do contrato das oportunidades GANHAS no mês
    Previsão (R$)  = Σ valor do contrato das ABERTAS com previsão de fechamento no mês (sem ponderar)
    Oportunidade   = nomes das que compõem o mês (ganhas e previstas), truncados com "+N"
Próximas vendas (KPI) = a Previsão do mês atual.

Metas (§2.7): unidade (moeda|numero|percentual) segue o indicador; `taxa_conversao` = ganhas ÷ (ganhas + perdidas) no
período, em %, só com unidade percentual (alvo de 0 a 100).
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.domain import RegraViolada
from app.domain.dinheiro import ZERO, arredondar, dinheiro, somar_meses

MESES = ("Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro")
MAX_NOMES = 3

FORMULAS_HOJE = {
    "pipeline_aberto": "Σ valor do contrato das oportunidades abertas (exclui ganhos e perdas)",
    "em_negociacao": "Σ valor do contrato das abertas na última etapa do funil",
    "atividades_pendentes": "atividades pendentes com prazo hoje ou em atraso",
    "proximas_vendas": "Σ valor do contrato das abertas com previsão de fechamento no mês atual",
    "forecast_realizado": "Σ valor do contrato das oportunidades ganhas no mês",
    "forecast_previsao": "Σ valor do contrato das abertas com previsão de fechamento no mês (sem ponderar)",
}


@dataclass(frozen=True)
class OportunidadeMes:
    id: int
    titulo: str
    resultado: str  # aberta | ganha | perdida
    valor_contrato: Decimal
    ganha_em: date | None = None
    previsao_fechamento: date | None = None
    empresa: str | None = None


def nome_mes(d: date) -> str:
    return MESES[d.month - 1]


def resumo_nomes(nomes: list[str], maximo: int = MAX_NOMES) -> str:
    """"A, B, C +2" (vazio → "")."""
    if len(nomes) <= maximo:
        return ", ".join(nomes)
    return ", ".join(nomes[:maximo]) + f" +{len(nomes) - maximo}"


def _mesmo_mes(d: date | None, ref: date) -> bool:
    return d is not None and d.year == ref.year and d.month == ref.month


def forecast_mensal(hoje: date, oportunidades: list[OportunidadeMes], meses_a_frente: int = 3) -> list[dict]:
    """Linhas do mês atual + `meses_a_frente`: {mes, mes_nome, ano, realizado, previsao, oportunidades[],
    oportunidades_resumo}. Ordem estável (valor desc, id)."""
    linhas = []
    inicio = hoje.replace(day=1)
    for i in range(meses_a_frente + 1):
        ref = somar_meses(inicio, i)
        ganhas = [o for o in oportunidades if o.resultado == "ganha" and _mesmo_mes(o.ganha_em, ref)]
        previstas = [o for o in oportunidades if o.resultado == "aberta" and _mesmo_mes(o.previsao_fechamento, ref)]
        compoem = sorted(ganhas, key=lambda o: (-o.valor_contrato, o.id)) + sorted(
            previstas, key=lambda o: (-o.valor_contrato, o.id))
        linhas.append({
            "mes": ref.month, "mes_nome": nome_mes(ref), "ano": ref.year,
            "realizado": arredondar(sum((dinheiro(o.valor_contrato) for o in ganhas), ZERO)),
            "previsao": arredondar(sum((dinheiro(o.valor_contrato) for o in previstas), ZERO)),
            "oportunidades": [{"id": o.id, "titulo": o.titulo, "empresa": o.empresa,
                               "situacao": "ganha" if o.resultado == "ganha" else "prevista"} for o in compoem],
            "oportunidades_resumo": resumo_nomes([o.titulo for o in compoem]),
        })
    return linhas


# ------------------------------------------------------------------------------------------------ metas
UNIDADE_DO_INDICADOR = {
    "receita_unica_ganha": "moeda",
    "mrr_novo": "moeda",
    "vendas_ganhas": "numero",
    "atividades_concluidas": "numero",
    "taxa_conversao": "percentual",
}
UNIDADES = ("moeda", "numero", "percentual")
ROTULO_UNIDADE = {"moeda": "valor (R$)", "numero": "número", "percentual": "percentual (%)"}


def validar_unidade_meta(indicador: str, unidade: str | None, alvo) -> str:
    """Unidade da meta: a do indicador (vazia = a do indicador). Percentual: alvo de 0 a 100."""
    esperada = UNIDADE_DO_INDICADOR.get(indicador)
    if esperada is None:
        raise RegraViolada("Indicador de meta desconhecido.")
    u = (unidade or "").strip().lower() or esperada
    if u not in UNIDADES:
        raise RegraViolada("Unidade da meta inválida. Use moeda, número ou percentual.")
    if u != esperada:
        raise RegraViolada(f"Este indicador é medido em {ROTULO_UNIDADE[esperada]}: ajuste a unidade da meta.")
    if u == "percentual" and alvo is not None and Decimal(str(alvo)) > 100:
        raise RegraViolada("Meta em percentual vai de 0 a 100%.")
    return u
