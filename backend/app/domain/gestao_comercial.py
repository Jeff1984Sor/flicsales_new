"""Gestão comercial (visão do gestor): meta, previsão, alertas, equipe e próxima ação. Funções puras, sem relógio.

    ganho     = Σ valor fechado das oportunidades ganhas no mês
    ponderado = Σ valor do contrato das abertas previstas para o mês × probabilidade da etapa
    previsão  = ganho + ponderado
    falta     = max(0, meta − ganho) · descoberto = max(0, meta − previsão)
Sem meta (ou sem base para dividir) o resultado é None: a tela diz "não definida", nunca um 0% inventado.
"""

import calendar
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.domain import RegraViolada
from app.domain.dinheiro import ZERO, arredondar, dinheiro, formatar_brl
from app.domain.funil import ItemForecast, alem_do_limite, dias_na_etapa, forecast_ponderado

INDICADOR_META = "receita_unica_ganha"
LIMITE_ASSUNTO = 180
_MES = re.compile(r"([0-9]{4})-([0-9]{2})")

FORMULAS = {
    "meta": "Σ metas de vendas ganhas com o mês completo, o mesmo responsável e o mesmo funil (as de pessoa; as de "
            "equipe só quando não há nenhuma de pessoa)",
    "ganho": "Σ valor fechado das oportunidades com data de ganho no mês",
    "falta": "meta − vendas ganhas (mínimo zero)",
    "ponderado": "Σ valor do contrato das abertas com fechamento previsto no mês × probabilidade da etapa",
    "previsao": "vendas ganhas no mês + funil ponderado do mês",
    "descoberto": "meta − previsão (mínimo zero)",
    "conversao": "ganhas ÷ (ganhas + perdidas) no mês",
    "limite": "Probabilidade é parâmetro da etapa, não previsão de IA. Recebimentos ficam no Financeiro e não são "
              "somados aqui.",
}


# ------------------------------------------------------------------------------------------------ período e contas
def periodo_do_mes(mes: str | None, hoje: date) -> tuple[str, date, date]:
    """("AAAA-MM", primeiro dia, último dia). Vazio = mês de `hoje`."""
    texto = (mes or "").strip() or f"{hoje.year:04d}-{hoje.month:02d}"
    m = _MES.fullmatch(texto)
    ano, numero = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    if not (2000 <= ano <= 2100 and 1 <= numero <= 12):
        raise RegraViolada("Mês inválido. Informe no formato AAAA-MM, por exemplo 2026-11.")
    return texto, date(ano, numero, 1), date(ano, numero, calendar.monthrange(ano, numero)[1])


def percentual(parte: Decimal | int, total: Decimal | int | None) -> int | None:
    """Percentual inteiro (meio para cima). Sem total → None."""
    if not total or total < 0:
        return None
    return int((Decimal(parte) * 100 / Decimal(total)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def somar(valores: Iterable[Decimal]) -> Decimal:
    return arredondar(sum((dinheiro(v) for v in valores), ZERO))


@dataclass(frozen=True)
class MetaMes:
    id: int
    alvo: Decimal
    responsavel_id: int | None  # None = meta de equipe/geral
    funil_id: int | None = None


def metas_consideradas(metas: list[MetaMes], *, responsavel_id: int | None = None,
                       funil_id: int | None = None) -> list[MetaMes]:
    """Metas que compõem a meta do mês, sem somar pessoa e equipe (elas se sobrepõem)."""
    if funil_id is not None:
        metas = [m for m in metas if m.funil_id == funil_id]
    if responsavel_id is not None:
        return [m for m in metas if m.responsavel_id == responsavel_id]
    return [m for m in metas if m.responsavel_id is not None] or metas


@dataclass(frozen=True)
class Resultado:
    meta: Decimal | None
    ganho: Decimal
    ponderado: Decimal
    previsao: Decimal
    falta: Decimal | None
    descoberto: Decimal | None
    realizado_pct: int | None
    previsto_pct: int | None


def apurar(*, metas: list[MetaMes], ganhos: Iterable[Decimal], abertas: list[ItemForecast]) -> Resultado:
    meta = somar(m.alvo for m in metas) if metas else None
    ganho = somar(ganhos)
    ponderado = forecast_ponderado(abertas)
    previsao = ganho + ponderado
    return Resultado(meta=meta, ganho=ganho, ponderado=ponderado, previsao=previsao,
                     falta=None if meta is None else max(ZERO, meta - ganho),
                     descoberto=None if meta is None else max(ZERO, meta - previsao),
                     realizado_pct=percentual(ganho, meta), previsto_pct=percentual(previsao, meta))


# ------------------------------------------------------------------------------------------------ alertas e prioridade
@dataclass(frozen=True)
class Alerta:
    tipo: str  # sem_proxima_acao | acao_atrasada | etapa_prolongada
    rotulo: str
    motivo: str


def _dias(n: int) -> str:
    return f"{n} dia" if n == 1 else f"{n} dias"


def alertas_do_negocio(*, prazo_pendente: date | None, entrou_etapa_em: date | None, limite_dias: int | None,
                       etapa: str | None, hoje: date) -> list[Alerta]:
    """`prazo_pendente` = prazo da atividade pendente mais próxima (None = nenhuma pendente)."""
    out = []
    if prazo_pendente is None:
        out.append(Alerta("sem_proxima_acao", "Sem próxima ação",
                          "Falta registrar um próximo passo com responsável e prazo."))
    elif prazo_pendente < hoje:
        out.append(Alerta("acao_atrasada", "Ação atrasada",
                          f"Contato previsto para {prazo_pendente.strftime('%d/%m/%Y')}; "
                          f"{_dias((hoje - prazo_pendente).days)} de atraso."))
    if alem_do_limite(entrou_etapa_em, limite_dias, hoje):
        out.append(Alerta("etapa_prolongada", "Etapa prolongada",
                          f"{_dias(dias_na_etapa(entrou_etapa_em, hoje))} em {etapa or 'etapa atual'}; "
                          f"referência configurada de {_dias(limite_dias)}."))
    return out


def ordem_prioridade(alertas: list[Alerta], valor: Decimal, id_: int) -> tuple:
    """Chave de ordenação: com alerta, depois sem próxima ação, depois maior valor."""
    return (not alertas, all(a.tipo != "sem_proxima_acao" for a in alertas), -valor, id_)


# ------------------------------------------------------------------------------------------------ equipe
@dataclass
class LinhaEquipe:
    responsavel_id: int
    nome: str
    ganhos: list[Decimal] = field(default_factory=list)
    carteira: list[Decimal] = field(default_factory=list)
    atencao_qtd: int = 0
    perdidas_qtd: int = 0


def resumo_equipe(linhas: list[LinhaEquipe], metas: list[MetaMes]) -> list[dict]:
    """Uma linha por pessoa, em ordem alfabética (sem ranking)."""
    out = []
    for p in sorted(linhas, key=lambda p: (p.nome.casefold(), p.responsavel_id)):
        alvos = [m.alvo for m in metas if m.responsavel_id == p.responsavel_id]
        meta, ganho = somar(alvos) if alvos else None, somar(p.ganhos)
        ganhas = len(p.ganhos)
        out.append({"responsavel_id": p.responsavel_id, "nome": p.nome, "ganho": ganho, "meta": meta,
                    "atingimento_pct": percentual(ganho, meta), "carteira": somar(p.carteira),
                    "atencao_qtd": p.atencao_qtd, "ganhas_qtd": ganhas, "encerradas_qtd": ganhas + p.perdidas_qtd,
                    "conversao_pct": percentual(ganhas, ganhas + p.perdidas_qtd)})
    return out


# ------------------------------------------------------------------------------------------------ textos e plano
def leitura(r: Resultado, *, abertas_qtd: int, abertas_valor: Decimal, atencao_qtd: int,
            sem_previsao_qtd: int) -> dict[str, str]:
    if r.meta is None:
        titulo = "Defina uma meta para acompanhar o resultado."
    elif r.descoberto:
        titulo = f"A previsão ainda deixa {formatar_brl(r.descoberto)} para buscar."
    else:
        titulo = "A previsão cobre a meta; acompanhe os próximos passos."
    if not abertas_qtd:
        partes = ["Nenhum negócio aberto tem fechamento previsto para o mês."]
    else:
        partes = [f"1 negócio previsto para o mês soma {formatar_brl(abertas_valor)}." if abertas_qtd == 1 else
                  f"{abertas_qtd} negócios previstos para o mês somam {formatar_brl(abertas_valor)}.",
                  "Nenhum precisa de atenção do gestor." if not atencao_qtd else
                  f"{atencao_qtd} {'precisa' if atencao_qtd == 1 else 'precisam'} de atenção do gestor."]
    if sem_previsao_qtd == 1:
        partes.append("Outro está sem previsão e não entra no forecast.")
    elif sem_previsao_qtd:
        partes.append(f"Outros {sem_previsao_qtd} estão sem previsão e não entram no forecast.")
    return {"titulo": titulo, "texto": " ".join(partes)}


def situacao_do_plano(*, status: str, prazo: date, hoje: date) -> str:
    if status == "concluida":
        return "concluida"
    return "atrasada" if prazo < hoje else "programada"


# ------------------------------------------------------------------------------------------------ definir próxima ação
def validar_acao(*, resultado: str, assunto: str | None, prazo: date, hoje: date) -> str:
    """Devolve o assunto limpo."""
    if resultado != "aberta":
        raise RegraViolada("Esta oportunidade já foi encerrada. Reabra a oportunidade antes de definir a próxima ação.")
    limpo = (assunto or "").strip()
    if not limpo:
        raise RegraViolada("Informe a próxima ação.")
    if len(limpo) > LIMITE_ASSUNTO:
        raise RegraViolada(f"A próxima ação tem no máximo {LIMITE_ASSUNTO} caracteres. Resuma o texto.")
    if prazo < hoje:
        raise RegraViolada(f"Escolha um prazo a partir de hoje ({hoje.strftime('%d/%m/%Y')}).")
    return limpo
