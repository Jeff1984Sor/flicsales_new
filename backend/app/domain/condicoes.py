"""Condições comerciais da oportunidade (contrato parte 4, §2.3). Funções puras, sem banco e sem relógio.

Cada item: total = quantidade × preço unitário × (1 − desconto/100), 2 casas (mesma regra e arredondamento da
proposta, `app.domain.proposta.calcular_total`, para a proposta gerada dos itens bater centavo a centavo).
Desconto > 0 exige justificativa. Item recorrente tem frequência (diaria|semanal|mensal|semestral|anual).

Resumo gravado na oportunidade (`calcular`):
    valor_unico             = Σ total dos itens NÃO recorrentes
    valor_recorrente        = Σ total dos recorrentes, por período da frequência
    frequencia              = a dos recorrentes (todas iguais); frequências misturadas → tudo convertido para mensal
    valor_recorrente_mensal = equivalente mensal (diária ×30 · semanal ×52÷12 · mensal ×1 · semestral ÷6 · anual ÷12)
    valor_contrato          = valor_unico + valor_recorrente_mensal × vigência (meses)

Sem itens, os valores são digitados (`normalizar_manuais`) e o contrato é a soma da recorrência (mensal × vigência);
sem recorrência, é o valor digitado (`contrato_manual`). "Valor único" não aparece mais na tela: é só a parte avulsa. O fechamento (ganho → recebíveis) continua usando
`valor_unico` e `valor_recorrente_mensal`. Oportunidade ganha não muda itens nem valores (`validar_edicao`).
"""

from dataclasses import dataclass
from decimal import Decimal

from app.domain import RegraViolada
from app.domain.dinheiro import ZERO, arredondar, dinheiro, formatar_brl
from app.domain.proposta import validar_proposta

FREQUENCIAS = ("diaria", "semanal", "mensal", "semestral", "anual")
ROTULO_FREQUENCIA = {"diaria": "Diária", "semanal": "Semanal", "mensal": "Mensal", "semestral": "Semestral",
                     "anual": "Anual"}
FATOR_MENSAL: dict[str, Decimal] = {
    "diaria": Decimal(30),
    "semanal": Decimal(52) / Decimal(12),
    "mensal": Decimal(1),
    "semestral": Decimal(1) / Decimal(6),
    "anual": Decimal(1) / Decimal(12),
}
TEXTO_FATOR = {"diaria": "× 30", "semanal": "× 52 ÷ 12", "mensal": "× 1", "semestral": "÷ 6", "anual": "÷ 12"}
VIGENCIA_MIN, VIGENCIA_MAX, VIGENCIA_PADRAO = 1, 120, 12
MAX_DESCRICAO = 200

FORMULA = ("valor recorrente = Σ itens recorrentes (por período) · "
           "mensal equivalente: diária × 30, semanal × 52 ÷ 12, mensal × 1, semestral ÷ 6, anual ÷ 12 · "
           "valor do contrato = mensal equivalente × vigência (meses) + itens sem recorrência")

MSG_GANHA = ("Venda ganha: condições comerciais e valores não mudam por aqui. Ajuste pela revisão financeira dos "
             "recebíveis.")
MSG_COM_ITENS = ("Os valores desta oportunidade vêm das condições comerciais. Ajuste os produtos e serviços em "
                 "Condições comerciais.")


@dataclass(frozen=True)
class Item:
    quantidade: Decimal
    preco_unitario: Decimal
    desconto_pct: Decimal = Decimal("0")
    recorrente: bool = False
    frequencia: str | None = None
    justificativa_desconto: str | None = None


@dataclass(frozen=True)
class Resumo:
    valor_unico: Decimal
    valor_recorrente: Decimal
    frequencia: str | None
    valor_recorrente_mensal: Decimal
    valor_contrato: Decimal
    vigencia_meses: int
    formula: str = FORMULA


def validar_frequencia(frequencia: str | None, *, obrigatoria: bool) -> str | None:
    f = (frequencia or "").strip().lower() or None
    if f is None:
        if obrigatoria:
            raise RegraViolada("Escolha a frequência do valor recorrente (diária, semanal, mensal, semestral ou "
                               "anual).")
        return None
    if f not in FREQUENCIAS:
        raise RegraViolada("Frequência inválida. Use diária, semanal, mensal, semestral ou anual.")
    return f


def validar_vigencia(vigencia_meses: int | None) -> int:
    if vigencia_meses is None or isinstance(vigencia_meses, bool) or not (
            VIGENCIA_MIN <= int(vigencia_meses) <= VIGENCIA_MAX):
        raise RegraViolada(f"A vigência do contrato vai de {VIGENCIA_MIN} a {VIGENCIA_MAX} meses.")
    return int(vigencia_meses)


def validar_descricao(descricao: str | None) -> str:
    d = " ".join((descricao or "").split())
    if not d:
        raise RegraViolada("Informe a descrição do produto ou serviço.")
    if len(d) > MAX_DESCRICAO:
        raise RegraViolada(f"Descrição do item com até {MAX_DESCRICAO} caracteres.")
    return d


def validar_item(item: Item) -> tuple[Decimal, str | None]:
    """(total, frequência efetiva). Quantidade > 0, desconto 0–100 (com justificativa se > 0), preço ≥ 0;
    recorrente exige frequência; não recorrente não guarda frequência."""
    total = validar_proposta(quantidade=item.quantidade, preco_unitario=item.preco_unitario,
                             desconto_pct=item.desconto_pct, justificativa_desconto=item.justificativa_desconto)
    freq = validar_frequencia(item.frequencia, obrigatoria=True) if item.recorrente else None
    return total, freq


def mensal_equivalente(valor: Decimal, frequencia: str | None) -> Decimal:
    """Valor de UM período da `frequencia` convertido para o mês (2 casas)."""
    if frequencia is None:
        return ZERO
    return arredondar(dinheiro(valor) * FATOR_MENSAL[str(validar_frequencia(frequencia, obrigatoria=True))])


def valor_contrato(valor_unico: Decimal, valor_recorrente_mensal: Decimal, vigencia_meses: int) -> Decimal:
    return arredondar(dinheiro(valor_unico) + dinheiro(valor_recorrente_mensal) * validar_vigencia(vigencia_meses))


def contrato_manual(valor_unico: Decimal | None, valor_recorrente_mensal: Decimal | None, vigencia_meses: int) -> Decimal:
    """Contrato sem condições comerciais: a soma da recorrência (mensal × vigência); sem recorrência, o valor digitado.
    Não soma os dois: nas oportunidades antigas o valor único já era o total da recorrência (dobraria)."""
    mensal = dinheiro(valor_recorrente_mensal or ZERO)
    return arredondar(mensal * vigencia_meses if mensal > 0 else dinheiro(valor_unico or ZERO))


def calcular(itens: list[Item], vigencia_meses: int) -> Resumo:
    """Resumo das condições comerciais (ver docstring do módulo). Itens inválidos levantam `RegraViolada`."""
    vig = validar_vigencia(vigencia_meses)
    unico = ZERO
    recorrentes: list[tuple[Decimal, str]] = []
    for it in itens:
        total, freq = validar_item(it)
        if it.recorrente:
            recorrentes.append((total, str(freq)))
        else:
            unico += total
    freqs = {f for _, f in recorrentes}
    if not recorrentes:
        recorrente, frequencia, mensal = ZERO, None, ZERO
    elif len(freqs) == 1:
        frequencia = freqs.pop()
        recorrente = arredondar(sum((t for t, _ in recorrentes), ZERO))
        mensal = mensal_equivalente(recorrente, frequencia)
    else:
        frequencia = "mensal"
        mensal = arredondar(sum((t * FATOR_MENSAL[f] for t, f in recorrentes), ZERO))
        recorrente = mensal
    unico = arredondar(unico)
    return Resumo(valor_unico=unico, valor_recorrente=recorrente, frequencia=frequencia,
                  valor_recorrente_mensal=mensal, valor_contrato=valor_contrato(unico, mensal, vig),
                  vigencia_meses=vig)


def normalizar_manuais(*, valor_recorrente, frequencia: str | None) -> tuple[Decimal, str | None, Decimal]:
    """Valores digitados (sem itens): (valor_recorrente, frequencia, valor_recorrente_mensal).
    Valor recorrente > 0 exige frequência; zero limpa a frequência."""
    v = dinheiro(valor_recorrente if valor_recorrente is not None else ZERO)
    if v < 0:
        raise RegraViolada("O valor recorrente não pode ser negativo.")
    if v == 0:
        return ZERO, validar_frequencia(frequencia, obrigatoria=False), ZERO
    f = validar_frequencia(frequencia, obrigatoria=True)
    return v, f, mensal_equivalente(v, f)


def validar_valor_contrato(valor) -> Decimal:
    v = dinheiro(valor if valor is not None else ZERO)
    if v < 0:
        raise RegraViolada("O valor do contrato não pode ser negativo.")
    return v


def contrato_efetivo(*, valor_contrato: Decimal | None, valor_unico: Decimal | None,
                     valor_recorrente_mensal: Decimal | None, vigencia_meses: int | None) -> Decimal:
    """Valor do contrato para indicadores: o gravado; zerado (oportunidades anteriores à parte 4) = calculado
    (`contrato_manual`)."""
    if valor_contrato is not None and dinheiro(valor_contrato) > 0:
        return dinheiro(valor_contrato)
    vig = vigencia_meses if vigencia_meses and VIGENCIA_MIN <= vigencia_meses <= VIGENCIA_MAX else VIGENCIA_PADRAO
    return contrato_manual(valor_unico, valor_recorrente_mensal, vig)


def validar_edicao(resultado: str) -> None:
    """Itens e valores só mudam com a oportunidade aberta ou perdida (regra 7: ganha não muda valor)."""
    if resultado == "ganha":
        raise RegraViolada(MSG_GANHA)


def texto_item(descricao: str, quantidade: Decimal, total: Decimal, recorrente: bool, frequencia: str | None) -> str:
    """Texto curto do histórico: "Consultoria · 2 × … = R$ 1.000,00 (mensal)"."""
    q = f"{Decimal(quantidade).normalize():f}".replace(".", ",")
    rec = f" ({ROTULO_FREQUENCIA.get(frequencia or '', 'recorrente').lower()})" if recorrente else ""
    return f"{descricao} · qtd {q} · {formatar_brl(total)}{rec}"


# ------------------------------------------------------------------------------------------------ valores da oportunidade
@dataclass(frozen=True)
class Valores:
    """Valores gravados na oportunidade."""

    valor_unico: Decimal
    valor_recorrente: Decimal
    frequencia: str | None
    valor_recorrente_mensal: Decimal
    valor_contrato: Decimal
    vigencia_meses: int


CAMPOS_VALOR = ("valor_unico", "valor_recorrente", "frequencia", "valor_recorrente_mensal", "valor_contrato")


def _igual(campo: str, novo, atual) -> bool:
    if campo == "frequencia":
        return (str(novo or "").strip().lower() or None) == atual
    try:
        return dinheiro(novo) == dinheiro(atual if atual is not None else ZERO)
    except RegraViolada:
        return False


def _nao_negativo(valor, mensagem: str = "Valores da oportunidade não podem ser negativos.") -> Decimal:
    v = dinheiro(valor if valor is not None else ZERO)
    if v < 0:
        raise RegraViolada(mensagem)
    return v


def novos_valores(atual: Valores, enviados: dict, *, com_itens: bool, criando: bool = False) -> Valores:
    """Valores depois de um create/update (`enviados` = só o que veio no corpo).

    - Com condições comerciais (`com_itens`): os valores são calculados — mudar qualquer um → `RegraViolada`
      (enviar o mesmo valor passa); só a vigência muda (quem chama recalcula o contrato pelos itens).
    - Sem itens: `valor_recorrente` + `frequencia` (mensal equivalente calculado); o legado `valor_recorrente_mensal`
      sozinho vira frequência mensal. `valor_contrato` digitado prevalece; ausente, é recalculado quando algum valor
      ou a vigência mudam de fato (ou na criação)."""
    vig = validar_vigencia(enviados["vigencia_meses"]) if enviados.get("vigencia_meses") is not None \
        else atual.vigencia_meses
    if com_itens:
        for k in CAMPOS_VALOR:
            if k in enviados and enviados[k] is not None and not _igual(k, enviados[k], getattr(atual, k)):
                raise RegraViolada(MSG_COM_ITENS)
        return Valores(atual.valor_unico, atual.valor_recorrente, atual.frequencia, atual.valor_recorrente_mensal,
                       atual.valor_contrato, vig)
    unico = _nao_negativo(enviados["valor_unico"]) if "valor_unico" in enviados else atual.valor_unico
    if "valor_recorrente" in enviados or "frequencia" in enviados:
        rec, freq, mensal = normalizar_manuais(
            valor_recorrente=enviados.get("valor_recorrente", atual.valor_recorrente),
            frequencia=enviados.get("frequencia", atual.frequencia))
    elif "valor_recorrente_mensal" in enviados:
        mensal = _nao_negativo(enviados["valor_recorrente_mensal"])
        rec, freq = (mensal, "mensal") if mensal > 0 else (ZERO, None)
    else:
        rec, freq, mensal = atual.valor_recorrente, atual.frequencia, atual.valor_recorrente_mensal
    mudou = (unico, rec, freq, mensal, vig) != (atual.valor_unico, atual.valor_recorrente, atual.frequencia,
                                                atual.valor_recorrente_mensal, atual.vigencia_meses)
    if enviados.get("valor_contrato") is not None:
        contrato = validar_valor_contrato(enviados["valor_contrato"])
    elif criando or mudou:
        contrato = contrato_manual(unico, mensal, vig)
    else:
        contrato = atual.valor_contrato
    return Valores(unico, rec, freq, mensal, contrato, vig)


# ------------------------------------------------------------------------------------------------ item a partir do produto
@dataclass(frozen=True)
class ProdutoRef:
    nome: str
    preco_referencia: Decimal | None
    recorrente: bool
    frequencia: str | None


def preencher_do_produto(enviado: dict, produto: ProdutoRef | None) -> dict:
    """Campos do item: o que veio no corpo prevalece; o que faltar vem do produto do catálogo (descrição = nome,
    preço de referência, recorrente e frequência — produto recorrente sem frequência = mensal).
    Devolve {descricao, preco_unitario, recorrente, frequencia} validados (sem o total)."""
    def veio(k: str) -> bool:
        return enviado.get(k) is not None and not (isinstance(enviado[k], str) and not enviado[k].strip())

    descricao = enviado["descricao"] if veio("descricao") else (produto.nome if produto else None)
    if veio("preco_unitario"):
        preco = enviado["preco_unitario"]
    elif produto is not None and produto.preco_referencia is not None:
        preco = produto.preco_referencia
    else:
        raise RegraViolada("Informe o preço unitário do item (o produto não tem preço de referência).")
    recorrente = bool(enviado["recorrente"]) if enviado.get("recorrente") is not None else bool(
        produto and produto.recorrente)
    frequencia = None
    if recorrente:
        if veio("frequencia"):
            frequencia = enviado["frequencia"]
        elif produto is not None and produto.recorrente:
            frequencia = produto.frequencia or "mensal"
        frequencia = validar_frequencia(frequencia, obrigatoria=True)
    return {"descricao": validar_descricao(descricao), "preco_unitario": dinheiro(preco), "recorrente": recorrente,
            "frequencia": frequencia}


# ------------------------------------------------------------------------------------------------ proposta dos itens
def itens_para_proposta(itens: list[dict]) -> tuple[list[dict], Decimal]:
    """Cópia dos itens para `proposta.itens` (valores como texto decimal, JSON) e o Σ dos totais. A proposta gerada
    usa quantidade 1, preço unitário = Σ, desconto 0 e total = Σ (cada item mantém o próprio desconto/justificativa)."""
    copia = []
    soma = ZERO
    for i in itens:
        total = dinheiro(i["total"])
        soma += total
        copia.append({"descricao": i["descricao"], "quantidade": f"{Decimal(str(i['quantidade'])).normalize():f}",
                      "preco_unitario": str(dinheiro(i["preco_unitario"])),
                      "desconto_pct": f"{Decimal(str(i.get('desconto_pct') or 0)).normalize():f}",
                      "justificativa_desconto": i.get("justificativa_desconto"),
                      "recorrente": bool(i.get("recorrente")), "frequencia": i.get("frequencia"),
                      "total": str(total)})
    return copia, arredondar(soma)
