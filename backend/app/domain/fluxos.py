"""Fluxos de trabalho (workflows) — regras puras (spec "Workflows, Playbooks e integrações na oportunidade", 01/12/2026).

Uma definição (`Fluxo`) tem `modelo` (revisao | aprovacao | distribuicao | tarefa), `aplicacao` (comercial |
financeiro | geral) e `config` com UM RAMO POR MÓDULO — em Geral, os dois ramos, cada um com regra, responsável,
tarefa e prazo próprios. Uma entrada comercial nunca cria ação financeira por ser Geral (e vice-versa).

Formato do `config` (normalizado por `normalizar_config`):

    {"comercial": {
        "regra": {...},                  # por modelo (abaixo)
        "responsavel_id": 3,             # revisão/aprovação (e tarefa financeira; tarefa comercial = responsável
                                         #   do registro, sempre)
        "participantes": [3, 4],         # distribuição (ordem = ordem da alternância e do desempate)
        "forma": "alternada",            # distribuição: alternada | menor_carteira
        "tarefa": "Texto com {{empresa}}",
        "prazo_dias": 2,                 # 0–30 dias úteis
        "playbook": {"modo": "automatico", "playbook_id": null},   # SÓ no ramo comercial (aprovação/tarefa)
        "exigir_consulta": true},
     "financeiro": {...}}

Regras por modelo e ramo:
    revisao      (ambos)      {}                                   e-mail financeiro ausente
    aprovacao    comercial    {"desconto_pct": "5"}                desconto > X (0–100)
    aprovacao    financeiro   {"valor_limite": "3000.00"}          valor > limite (≥ 0)
    distribuicao comercial    {"origem": "Site|Evento|Indicação|Todas"}
    distribuicao financeiro   {"atraso_minimo_dias": 1}            saldo > 0 e atraso ≥ N (inteiro > 0)
    tarefa       comercial    {"funil_id": 1, "etapa_id": 2}       entrada na etapa do funil
    tarefa       financeiro   {"atraso_minimo_dias": 1}
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from app.domain import RegraViolada
from app.domain.dinheiro import formatar_brl

MODELOS = ("revisao", "aprovacao", "distribuicao", "tarefa")
APLICACOES = ("comercial", "financeiro", "geral")
MODULOS = ("comercial", "financeiro")
SITUACOES_FLUXO = ("rascunho", "ativo", "pausado")
ORIGENS_LEAD = ("Site", "Evento", "Indicação", "Todas")
FORMAS = ("alternada", "menor_carteira")
MODOS_PLAYBOOK = ("nenhum", "automatico", "especifico")
VARIAVEIS = ("empresa", "contato", "oportunidade", "titulo", "etapa", "responsavel")
PRAZO_MAXIMO = 30
CALENDARIO = "Calendário: segunda a sexta, sem feriados configurados (America/Sao_Paulo)"

ROTULO_MODELO = {"revisao": "Revisão de cadastro", "aprovacao": "Aprovação", "distribuicao": "Distribuição automática",
                 "tarefa": "Criação de tarefa"}
ROTULO_APLICACAO = {"comercial": "Comercial", "financeiro": "Financeiro", "geral": "Geral · Comercial e Financeiro"}

# evento que inicia cada ramo
EVENTOS: dict[tuple[str, str], str] = {
    ("revisao", "comercial"): "cadastro_salvo",
    ("revisao", "financeiro"): "cadastro_salvo",
    ("aprovacao", "comercial"): "proposta_aprovacao",
    ("aprovacao", "financeiro"): "pagamento_aprovacao",
    ("distribuicao", "comercial"): "lead_recebido",
    ("distribuicao", "financeiro"): "titulo_vencido",
    ("tarefa", "comercial"): "etapa_entrada",
    ("tarefa", "financeiro"): "titulo_vencido",
}
ROTULO_EVENTO = {
    "cadastro_salvo": "Cadastro de empresa salvo",
    "proposta_aprovacao": "Proposta encaminhada para aprovação",
    "pagamento_aprovacao": "Pagamento encaminhado para aprovação",
    "lead_recebido": "Lead recebido",
    "titulo_vencido": "Título a receber vencido",
    "etapa_entrada": "Oportunidade entrou em uma etapa",
}
# objeto analisado por ramo
OBJETOS: dict[tuple[str, str], str] = {
    ("revisao", "comercial"): "empresa", ("revisao", "financeiro"): "empresa",
    ("aprovacao", "comercial"): "proposta", ("aprovacao", "financeiro"): "titulo",
    ("distribuicao", "comercial"): "oportunidade", ("distribuicao", "financeiro"): "titulo",
    ("tarefa", "comercial"): "oportunidade", ("tarefa", "financeiro"): "titulo",
}
TAREFA_PADRAO: dict[tuple[str, str], str] = {
    ("revisao", "comercial"): "Revisar cadastro de {{empresa}}",
    ("revisao", "financeiro"): "Revisar cadastro de {{empresa}}",
    ("aprovacao", "comercial"): "Aprovar desconto da proposta de {{empresa}}",
    ("aprovacao", "financeiro"): "Aprovar pagamento de {{empresa}}",
    ("distribuicao", "comercial"): "Fazer primeiro contato com {{contato}} · {{empresa}}",
    ("distribuicao", "financeiro"): "Contatar {{empresa}} sobre o título vencido",
    ("tarefa", "comercial"): "Confirmar próximos passos com {{empresa}}",
    ("tarefa", "financeiro"): "Revisar cobrança de {{empresa}}",
}


def ramos(aplicacao: str) -> list[str]:
    """Módulos atendidos pela aplicação (Geral = os dois, cada um com seu ramo)."""
    if aplicacao == "geral":
        return ["comercial", "financeiro"]
    if aplicacao in MODULOS:
        return [aplicacao]
    raise RegraViolada("Escolha a aplicação: Comercial, Financeiro ou Geral.")


def atende(aplicacao: str, modulo: str) -> bool:
    return aplicacao == "geral" or aplicacao == modulo


def evento_do_ramo(modelo: str, modulo: str) -> str:
    return EVENTOS[(modelo, modulo)]


# ---------------------------------------------------------------------------------------------------- validação
def _decimal(v: Any, rotulo: str) -> Decimal:
    if isinstance(v, bool) or v is None or (isinstance(v, str) and not v.strip()):
        raise RegraViolada(f"Informe {rotulo}.")
    try:
        d = Decimal(str(v).strip().replace(",", "."))
    except InvalidOperation:
        raise RegraViolada(f"Informe {rotulo} em número.") from None
    if not d.is_finite():
        raise RegraViolada(f"Informe {rotulo} em número.")
    return d


def _inteiro(v: Any, rotulo: str) -> int:
    if isinstance(v, bool) or v is None or (isinstance(v, str) and not v.strip()):
        raise RegraViolada(f"Informe {rotulo}.")
    try:
        d = Decimal(str(v).strip())
    except InvalidOperation:
        raise RegraViolada(f"Informe {rotulo} como número inteiro.") from None
    if not d.is_finite() or d != d.to_integral_value():
        raise RegraViolada(f"Informe {rotulo} como número inteiro.")
    return int(d)


def _id(v: Any) -> int | None:
    if v in (None, "", 0, "0"):
        return None
    if isinstance(v, bool):
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        raise RegraViolada("Identificador inválido na configuração do fluxo.") from None


def validar_percentual(v: Any) -> Decimal:
    d = _decimal(v, "o percentual de desconto")
    if d < 0 or d > 100:
        raise RegraViolada("O percentual de desconto deve ficar entre 0 e 100.")
    return d.quantize(Decimal("0.01"))


def validar_limite(v: Any) -> Decimal:
    d = _decimal(v, "o limite de valor")
    if d < 0:
        raise RegraViolada("O limite de valor não pode ser negativo.")
    return d.quantize(Decimal("0.01"))


def validar_atraso(v: Any) -> int:
    n = _inteiro(v, "o atraso mínimo em dias")
    if n <= 0:
        raise RegraViolada("O atraso mínimo deve ser um número inteiro maior que zero.")
    return n


def validar_prazo(v: Any) -> int:
    try:
        n = _inteiro(v, "o prazo em dias úteis")
    except RegraViolada:
        raise RegraViolada("Informe um prazo inteiro de 0 a 30 dias úteis.") from None
    if n < 0 or n > PRAZO_MAXIMO:
        raise RegraViolada("Informe um prazo inteiro de 0 a 30 dias úteis.")
    return n


_VAR = re.compile(r"\{\{\s*([^{}]*?)\s*\}\}")


def validar_tarefa(texto: Any) -> str:
    """Nome da tarefa: obrigatório; só as variáveis permitidas."""
    t = (texto or "").strip() if isinstance(texto, str) else ""
    if not t:
        raise RegraViolada("Informe o nome da tarefa.")
    if len(t) > 200:
        raise RegraViolada("O nome da tarefa deve ter até 200 caracteres.")
    invalidas = [v for v in _VAR.findall(t) if v not in VARIAVEIS]
    if invalidas:
        permitidas = ", ".join("{{" + v + "}}" for v in VARIAVEIS)
        raise RegraViolada(f"Variável não permitida no nome da tarefa: {{{{{invalidas[0]}}}}}. Use {permitidas}.")
    if t.count("{{") != t.count("}}"):
        raise RegraViolada("Feche as variáveis do nome da tarefa com }}.")
    return t


def renderizar_tarefa(texto: str, valores: dict[str, str | None]) -> str:
    """Troca as variáveis; ausente vira um rótulo neutro (ex.: "contato")."""
    def troca(m: re.Match) -> str:
        nome = m.group(1)
        v = valores.get(nome)
        return v if v else nome
    return _VAR.sub(troca, texto).strip()[:200]


def maior_que(valor: Decimal | int | float, limite: Decimal | int | float) -> bool:
    """“Maior que” é estrito: igual ao limite NÃO atende."""
    return Decimal(str(valor)) > Decimal(str(limite))


def _regra(modelo: str, modulo: str, regra: dict, completo: bool) -> dict:
    regra = regra or {}
    if not isinstance(regra, dict):
        raise RegraViolada("Regra inválida.")
    out: dict[str, Any] = {}
    if modelo == "revisao":
        return out
    if modelo == "aprovacao" and modulo == "comercial":
        if "desconto_pct" in regra or completo:
            out["desconto_pct"] = str(validar_percentual(regra.get("desconto_pct")))
        return out
    if modelo == "aprovacao":
        if "valor_limite" in regra or completo:
            out["valor_limite"] = str(validar_limite(regra.get("valor_limite")))
        return out
    if modelo == "distribuicao" and modulo == "comercial":
        origem = regra.get("origem")
        if origem is not None or completo:
            if origem not in ORIGENS_LEAD:
                raise RegraViolada("Escolha a origem do lead: Site, Evento, Indicação ou Todas.")
            out["origem"] = origem
        return out
    if modelo == "tarefa" and modulo == "comercial":
        funil, etapa = _id(regra.get("funil_id")), _id(regra.get("etapa_id"))
        if completo and (funil is None or etapa is None):
            raise RegraViolada("Escolha o funil e a etapa que iniciam a tarefa.")
        out["funil_id"], out["etapa_id"] = funil, etapa
        return out
    # distribuição/tarefa financeira: título vencido
    if "atraso_minimo_dias" in regra or completo:
        out["atraso_minimo_dias"] = validar_atraso(regra.get("atraso_minimo_dias"))
    return out


def _playbook(modelo: str, modulo: str, pb: Any, exigir: Any) -> tuple[dict, bool]:
    if modulo != "comercial" or modelo not in ("aprovacao", "tarefa"):
        return {"modo": "nenhum", "playbook_id": None}, False  # o ramo financeiro NUNCA recebe roteiro comercial
    pb = pb if isinstance(pb, dict) else {}
    modo = pb.get("modo") or "nenhum"
    if modo not in MODOS_PLAYBOOK:
        raise RegraViolada("Playbook de apoio: escolha Sem playbook, Automático ou um roteiro específico.")
    pid = _id(pb.get("playbook_id")) if modo == "especifico" else None
    out = {"modo": modo, "playbook_id": pid}
    if modo == "especifico":
        out["funil_id"], out["etapa_id"] = _id(pb.get("funil_id")), _id(pb.get("etapa_id"))
    return out, bool(exigir) and modo != "nenhum"


def normalizar_config(modelo: str, aplicacao: str, config: dict | None, *, completo: bool) -> dict:
    """Valida e normaliza o config. `completo=False` (rascunho) aceita campos faltando mas recusa valores inválidos;
    `completo=True` (ativação) exige tudo. Ramo de módulo fora da aplicação é descartado."""
    if modelo not in MODELOS:
        raise RegraViolada("Escolha o modelo: Revisão, Aprovação, Distribuição ou Tarefa.")
    config = config or {}
    if not isinstance(config, dict):
        raise RegraViolada("Configuração inválida.")
    out: dict[str, Any] = {}
    for modulo in ramos(aplicacao):
        r = config.get(modulo) or {}
        if not isinstance(r, dict):
            raise RegraViolada("Configuração inválida.")
        nome_area = "Comercial" if modulo == "comercial" else "Financeiro"
        try:
            ramo: dict[str, Any] = {"regra": _regra(modelo, modulo, r.get("regra") or {}, completo)}
            if modelo == "distribuicao":
                parts = r.get("participantes") or []
                if not isinstance(parts, list):
                    raise RegraViolada("Participantes inválidos.")
                ids: list[int] = []
                for p in parts:
                    i = _id(p)
                    if i is not None and i not in ids:
                        ids.append(i)
                if completo and not ids:
                    raise RegraViolada(f"Escolha quem participa da distribuição no {nome_area}.")
                ramo["participantes"] = ids
                forma = r.get("forma") or "alternada"
                if forma not in FORMAS:
                    raise RegraViolada("Escolha a forma de distribuir: Alternada ou Menor carteira.")
                ramo["forma"] = forma
            elif not (modelo == "tarefa" and modulo == "comercial"):
                rid = _id(r.get("responsavel_id"))
                if completo and rid is None and not (modelo == "tarefa" and r.get("responsavel") == "registro"):
                    raise RegraViolada(f"Escolha o responsável no {nome_area}.")
                ramo["responsavel_id"] = rid
                if modelo == "tarefa":  # tarefa financeira: pessoa fixa ou o responsável do título
                    ramo["responsavel"] = "registro" if rid is None and r.get("responsavel") == "registro" else "pessoa"
            if modelo == "tarefa" and modulo == "comercial":
                ramo["responsavel"] = "registro"  # responsável ATUAL da oportunidade no início da execução
            tarefa = r.get("tarefa")
            if tarefa is not None or completo:
                ramo["tarefa"] = validar_tarefa(tarefa)
            prazo = r.get("prazo_dias")
            if prazo is not None or completo:
                ramo["prazo_dias"] = validar_prazo(prazo if prazo is not None else None)
            ramo["playbook"], ramo["exigir_consulta"] = _playbook(modelo, modulo, r.get("playbook"),
                                                                  r.get("exigir_consulta"))
            if completo and ramo["playbook"]["modo"] == "especifico" and not ramo["playbook"]["playbook_id"]:
                raise RegraViolada("Escolha o roteiro específico ou use Automático.")
        except RegraViolada as e:
            if aplicacao == "geral":
                raise RegraViolada(f"{nome_area}: {e.mensagem}") from None
            raise
        out[modulo] = ramo
    if modelo == "tarefa" and completo and "comercial" in out:
        pb = out["comercial"]["playbook"]
        reg = out["comercial"]["regra"]
        if pb["modo"] == "especifico" and pb.get("etapa_id") and (pb.get("funil_id"), pb.get("etapa_id")) != (
                reg.get("funil_id"), reg.get("etapa_id")):
            raise RegraViolada("O roteiro específico pertence a outro funil ou etapa. Escolha o roteiro da etapa "
                               "da regra ou use Automático.")
    return out


def validar_nome(nome: Any) -> str:
    n = (nome or "").strip() if isinstance(nome, str) else ""
    if not n:
        raise RegraViolada("Informe o nome do fluxo.")
    if len(n) > 150:
        raise RegraViolada("O nome do fluxo deve ter até 150 caracteres.")
    return n


def validar_pessoas(ids: list[int], elegiveis: set[int], *, area: str, rotulo: str = "responsável") -> None:
    """Cada pessoa precisa estar ativa e ter acesso à área (o chamador calcula `elegiveis`)."""
    for i in ids:
        if i not in elegiveis:
            raise RegraViolada(f"O {rotulo} escolhido não está ativo ou não tem acesso ao {area}. "
                               "Escolha outra pessoa.")


# ---------------------------------------------------------------------------------------------------- conflitos
@dataclass
class DefFluxo:
    id: int | None
    nome: str
    modelo: str
    aplicacao: str
    config: dict


@dataclass
class Conflito:
    fluxo_id: int | None
    fluxo_nome: str
    modulo: str
    motivo: str

    def mensagem(self) -> str:
        return (f"Pause “{self.fluxo_nome}” antes de ativar outra regra para a mesma entrada ({self.motivo}). "
                "Você pode salvar um rascunho.")


def _escopo_playbook(ramo: dict) -> tuple | None:
    pb = ramo.get("playbook") or {}
    if pb.get("modo") == "especifico" and pb.get("etapa_id"):
        return (pb.get("funil_id"), pb.get("etapa_id"))
    return None


def _sobrepoe(modelo: str, modulo: str, a: dict, b: dict) -> str | None:
    """Motivo da sobreposição entre dois ramos do mesmo modelo e módulo (None = não conflitam)."""
    ra, rb = a.get("regra") or {}, b.get("regra") or {}
    if modelo == "distribuicao" and modulo == "comercial":
        oa, ob = ra.get("origem"), rb.get("origem")
        if oa == "Todas" or ob == "Todas" or oa == ob:
            return "distribuição de leads com origem " + ("Todas" if "Todas" in (oa, ob) else str(oa))
        return None
    if modelo == "tarefa" and modulo == "comercial":
        if (ra.get("funil_id"), ra.get("etapa_id")) == (rb.get("funil_id"), rb.get("etapa_id")):
            return "tarefa na mesma etapa do mesmo funil"
        return None
    if modelo == "aprovacao" and modulo == "comercial":
        ea, eb = _escopo_playbook(a), _escopo_playbook(b)
        if ea and eb and ea != eb:
            return None
        return "aprovação de propostas"
    return {
        ("revisao", "comercial"): "revisão de cadastro no Comercial",
        ("revisao", "financeiro"): "revisão de cadastro no Financeiro",
        ("aprovacao", "financeiro"): "aprovação de pagamentos",
        ("distribuicao", "financeiro"): "distribuição de títulos vencidos",
        ("tarefa", "financeiro"): "tarefa de títulos vencidos",
    }[(modelo, modulo)]


def conflitos(novo: DefFluxo, ativos: list[DefFluxo]) -> list[Conflito]:
    """Regras sobrepostas do MESMO modelo e área entre o fluxo a ativar e os ATIVOS (Geral valida os dois ramos)."""
    out: list[Conflito] = []
    for outro in ativos:
        if outro.id is not None and outro.id == novo.id or outro.modelo != novo.modelo:
            continue
        for modulo in ramos(novo.aplicacao):
            if not atende(outro.aplicacao, modulo):
                continue
            motivo = _sobrepoe(novo.modelo, modulo, (novo.config or {}).get(modulo) or {},
                               (outro.config or {}).get(modulo) or {})
            if motivo:
                out.append(Conflito(outro.id, outro.nome, modulo, motivo))
    return out


# ---------------------------------------------------------------------------------------------------- frase
def dias_texto(n: int | None) -> str:
    if n is None:
        return "no prazo configurado"
    if n == 0:
        return "no mesmo dia"
    return f"em até {n} dia útil" if n == 1 else f"em até {n} dias úteis"


def _lista(nomes: list[str]) -> str:
    nomes = [n for n in nomes if n]
    if not nomes:
        return "ninguém escolhido"
    return nomes[0] if len(nomes) == 1 else ", ".join(nomes[:-1]) + " e " + nomes[-1]


@dataclass
class Nomes:
    """Rótulos de apresentação (o chamador resolve no banco). Ids continuam sendo a chave."""
    usuarios: dict[int, str] = field(default_factory=dict)
    funis: dict[int, str] = field(default_factory=dict)
    etapas: dict[int, str] = field(default_factory=dict)
    playbooks: dict[int, str] = field(default_factory=dict)

    def usuario(self, i: int | None) -> str:
        return self.usuarios.get(i, "pessoa não encontrada") if i else "a definir"


def regra_texto(modelo: str, modulo: str, ramo: dict, nomes: Nomes) -> str:
    r = ramo.get("regra") or {}
    if modelo == "revisao":
        return "E-mail financeiro não preenchido"
    if modelo == "aprovacao" and modulo == "comercial":
        return f"Desconto maior que {Decimal(r.get('desconto_pct') or 0).normalize():f}%"
    if modelo == "aprovacao":
        return f"Pagamento maior que {formatar_brl(Decimal(r.get('valor_limite') or 0))}"
    if modelo == "distribuicao" and modulo == "comercial":
        return "Todas as origens" if r.get("origem") == "Todas" else f"Origem: {r.get('origem') or 'a definir'}"
    if modelo == "tarefa" and modulo == "comercial":
        etapa = nomes.etapas.get(r.get("etapa_id"), "a definir")
        funil = nomes.funis.get(r.get("funil_id"))
        return f"Etapa: {etapa}" + (f" · funil {funil}" if funil else "")
    n = r.get("atraso_minimo_dias") or 0
    return f"Saldo em aberto e atraso de pelo menos {n} {'dia' if n == 1 else 'dias'}"


def responsavel_texto(modelo: str, modulo: str, ramo: dict, nomes: Nomes) -> str:
    if modelo == "distribuicao":
        forma = "alternada" if ramo.get("forma", "alternada") == "alternada" else "menor carteira"
        return f"{_lista([nomes.usuario(i) for i in ramo.get('participantes') or []])} · {forma}"
    if ramo.get("responsavel") == "registro":
        return "Responsável do registro"
    return nomes.usuario(ramo.get("responsavel_id"))


def playbook_texto(ramo: dict, nomes: Nomes) -> str:
    pb = ramo.get("playbook") or {}
    if pb.get("modo") == "automatico":
        t = "Automático conforme funil e etapa"
    elif pb.get("modo") == "especifico":
        t = f"Roteiro específico: {nomes.playbooks.get(pb.get('playbook_id'), 'a definir')}"
    else:
        return "Sem playbook"
    return t + (" · consulta obrigatória" if ramo.get("exigir_consulta") else "")


def resumo_ramo(modelo: str, modulo: str, ramo: dict, nomes: Nomes) -> str:
    r = ramo.get("regra") or {}
    quem = responsavel_texto(modelo, modulo, ramo, nomes)
    prazo = dias_texto(ramo.get("prazo_dias"))
    tarefa = ramo.get("tarefa") or "(sem nome)"
    if modelo == "aprovacao" and modulo == "financeiro":
        return (f"Pagamentos acima de {formatar_brl(Decimal(r.get('valor_limite') or 0))} aguardam a decisão de "
                f"{quem} {prazo}. Após a aprovação, criar a tarefa de programação do pagamento para o responsável "
                "financeiro. O saldo só muda com uma baixa.")
    if modelo == "aprovacao":
        return (f"Quando uma proposta for encaminhada com desconto maior que "
                f"{Decimal(r.get('desconto_pct') or 0).normalize():f}%, {quem} recebe a aprovação {prazo}. Se "
                "aprovar, o vendedor recebe a tarefa de enviar a proposta. Se solicitar ajustes, a proposta retorna "
                "ao vendedor.")
    if modelo == "revisao":
        return (f"Ao salvar uma empresa sem e-mail financeiro, {quem} recebe a revisão {prazo}. Um cadastro "
                "incompleto pode voltar ao responsável para correção e nova conferência.")
    if modelo == "distribuicao" and modulo == "financeiro":
        return (f"Distribuir a cobrança dos títulos vencidos há pelo menos {r.get('atraso_minimo_dias') or 0} "
                f"dia(s) entre {quem} e criar a tarefa “{tarefa}” {prazo}.")
    if modelo == "distribuicao":
        origem = "de qualquer origem" if r.get("origem") == "Todas" else f"de origem {r.get('origem') or 'a definir'}"
        return (f"Ao receber um lead {origem}, distribuir entre {quem} e criar a tarefa de primeiro contato "
                f"“{tarefa}” {prazo}.")
    if modulo == "financeiro":
        return (f"Ao identificar um título com saldo e atraso mínimo de {r.get('atraso_minimo_dias') or 0} dia(s), "
                f"criar a tarefa “{tarefa}” para {quem.lower() if quem == 'Responsável do registro' else quem} "
                f"{prazo}.")
    etapa = nomes.etapas.get(r.get("etapa_id"), "a etapa escolhida")
    return (f"Quando uma oportunidade entrar em {etapa}, criar a tarefa “{tarefa}” para o responsável do registro "
            f"{prazo}. Playbook: {playbook_texto(ramo, nomes)}.")


def frase(modelo: str, aplicacao: str, config: dict, nomes: Nomes) -> dict:
    """Passo Conferir: frase completa e partes por área."""
    partes = []
    for modulo in ramos(aplicacao):
        ramo = (config or {}).get(modulo) or {}
        partes.append({
            "modulo": modulo,
            "quando": ROTULO_EVENTO[EVENTOS[(modelo, modulo)]],
            "regra": regra_texto(modelo, modulo, ramo, nomes),
            "responsavel": responsavel_texto(modelo, modulo, ramo, nomes),
            "tarefa": ramo.get("tarefa"),
            "prazo": dias_texto(ramo.get("prazo_dias")),
            "playbook": playbook_texto(ramo, nomes) if modulo == "comercial" else "Sem playbook (ramo financeiro)",
            "resumo": resumo_ramo(modelo, modulo, ramo, nomes),
        })
    if len(partes) == 1:
        p = partes[0]
        return {"quando": p["quando"], "regra": p["regra"], "responsavel": p["responsavel"], "resumo": p["resumo"],
                "ramos": partes, "calendario": CALENDARIO}
    c, f = partes
    quando = c["quando"] if c["quando"] == f["quando"] else f"{c['quando']} ou {f['quando'].lower()}"
    return {"quando": quando,
            "regra": f"Comercial: {c['regra']} · Financeiro: {f['regra']}",
            "responsavel": f"Comercial: {c['responsavel']} · Financeiro: {f['responsavel']}",
            "resumo": f"Comercial: {c['resumo']} Financeiro: {f['resumo']}",
            "ramos": partes, "calendario": CALENDARIO}


# ---------------------------------------------------------------------------------------------------- dias úteis
def dia_util(d: date) -> bool:
    return d.weekday() < 5


def somar_dias_uteis(inicio: date, dias: int) -> date:
    """Prazo em dias úteis (seg–sex, sem feriados configurados). 0 = no mesmo dia."""
    if dias < 0:
        raise RegraViolada("Informe um prazo inteiro de 0 a 30 dias úteis.")
    d, faltam = inicio, dias
    while faltam > 0:
        d += timedelta(days=1)
        if dia_util(d):
            faltam -= 1
    return d


def dias_de_atraso(vencimento: date, hoje: date) -> int:
    return max((hoje - vencimento).days, 0)


# ---------------------------------------------------------------------------------------------------- distribuição
def escolher_participante(participantes: list[int], elegiveis: set[int], forma: str, *, ultimo_id: int | None,
                          carteira: dict[int, int] | None = None) -> int | None:
    """Quem recebe a entrada. Só participantes ativos e autorizados (`elegiveis`).
    Alternada: o próximo depois do último atendido, na ordem configurada. Menor carteira: a menor carteira; empate
    resolvido pela ordem configurada (estável)."""
    candidatos = [p for p in participantes if p in elegiveis]
    if not candidatos:
        return None
    if forma == "menor_carteira":
        carteira = carteira or {}
        return min(candidatos, key=lambda p: (carteira.get(p, 0), participantes.index(p)))
    if ultimo_id is None or ultimo_id not in participantes:
        return candidatos[0]
    pos = participantes.index(ultimo_id)
    ordem = participantes[pos + 1:] + participantes[:pos + 1]
    return next(p for p in ordem if p in elegiveis)


# ---------------------------------------------------------------------------------------------------- execução
AGUARDANDO = ("aguardando_revisao", "aguardando_aprovacao")
PENDENTES = ("aguardando_revisao", "aguardando_aprovacao", "em_ajustes", "excecao")
ROTULO_SITUACAO = {
    "aguardando_revisao": "Aguardando revisão", "aguardando_aprovacao": "Aguardando aprovação",
    "em_ajustes": "Em ajustes", "aprovado": "Aprovado", "reprovado": "Reprovado", "revisado": "Revisado",
    "distribuido": "Distribuído", "tarefa_criada": "Tarefa criada", "concluido": "Concluído", "excecao": "Exceção",
}
ACOES_POR_SITUACAO: dict[str, tuple[str, ...]] = {
    "aguardando_revisao": ("concluir", "ajustes"),
    "aguardando_aprovacao": ("aprovar", "ajustes", "reprovar"),
    "em_ajustes": ("reenviar",),
    "excecao": ("reprocessar", "atribuir"),
}
ROTULO_ACAO = {"concluir": "Concluir revisão", "aprovar": "Aprovar", "ajustes": "Solicitar ajustes",
               "reprovar": "Reprovar", "reenviar": "Reenviar para revisão", "reprocessar": "Tentar novamente",
               "atribuir": "Atribuir responsável"}


def acoes_permitidas(situacao: str, modelo: str) -> tuple[str, ...]:
    acoes = ACOES_POR_SITUACAO.get(situacao, ())
    if situacao == "excecao" and modelo in ("revisao", "aprovacao"):
        return ("reprocessar",)
    return acoes


def validar_decisao(situacao: str, modelo: str, acao: str, motivo: str | None) -> str | None:
    """Ação válida para a situação; motivo obrigatório para ajustes e reprovação. Devolve o motivo limpo."""
    if acao not in acoes_permitidas(situacao, modelo):
        rotulo = ROTULO_SITUACAO.get(situacao, situacao).lower()
        raise RegraViolada(f"Esta solicitação está {rotulo}: a ação “{ROTULO_ACAO.get(acao, acao)}” não se aplica.")
    m = (motivo or "").strip() or None
    if acao in ("ajustes", "reprovar") and not m:
        raise RegraViolada("Registre o motivo para solicitar ajustes ou reprovar.")
    return m


def proxima_situacao(acao: str, modelo: str) -> str:
    return {"concluir": "revisado", "aprovar": "aprovado", "ajustes": "em_ajustes", "reprovar": "reprovado",
            "reenviar": "aguardando_revisao" if modelo == "revisao" else "aguardando_aprovacao"}[acao]


def carimbo(*partes: Any) -> str:
    """Revisão do objeto analisado (decisão sobre conteúdo desatualizado é interrompida)."""
    def txt(p: Any) -> str:
        if p is None:
            return ""
        if isinstance(p, Decimal):  # 10 == 10.00 (o banco devolve com as casas da coluna)
            return format(p.normalize(), "f")
        return str(p)
    bruto = "|".join(txt(p) for p in partes)
    return hashlib.sha256(bruto.encode()).hexdigest()[:16]
