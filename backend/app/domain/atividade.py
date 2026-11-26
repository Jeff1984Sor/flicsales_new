"""Atividades. Reunião exige início < fim no mesmo dia. Criar atividade ≠ enviar mensagem."""

from datetime import date, time

from app.domain import RegraViolada

TIPOS = ("tarefa", "email", "ligacao", "whatsapp", "reuniao")
STATUS = ("pendente", "concluida")
ORIGENS = ("manual", "automacao", "ia")


def validar_atividade(*, assunto: str | None, tipo: str, prazo: date | None, hora_inicio: time | None,
                      hora_fim: time | None) -> None:
    if not (assunto or "").strip():
        raise RegraViolada("Informe o assunto da atividade.")
    if tipo not in TIPOS:
        raise RegraViolada("Tipo de atividade inválido.")
    if prazo is None:
        raise RegraViolada("Informe o prazo da atividade.")
    if tipo == "reuniao" and (hora_inicio is None or hora_fim is None or hora_inicio >= hora_fim):
        raise RegraViolada("Reunião exige início e fim válido no mesmo dia")
    if tipo != "reuniao" and hora_inicio and hora_fim and hora_inicio >= hora_fim:
        raise RegraViolada("O horário final deve ser depois do inicial.")


def atrasada(*, prazo: date, status: str, hoje: date) -> bool:
    return status == "pendente" and prazo < hoje


def validar_conclusao(status: str) -> str:
    if status == "concluida":
        raise RegraViolada("Esta atividade já foi concluída.")
    return "concluida"


def hora_fim_efetiva(tipo: str, hora_fim: time | None) -> time | None:
    """Horário final só existe em Reunião: nos demais tipos é ignorado (gravado vazio)."""
    return hora_fim if tipo == "reuniao" else None


# ------------------------------------------------------------------------------------------------ fusos do Brasil
FUSO_PADRAO = "America/Sao_Paulo"
FUSOS_BRASIL: list[tuple[str, str]] = [
    ("America/Noronha", "Fernando de Noronha (UTC−2)"),
    ("America/Sao_Paulo", "Brasília (UTC−3)"),
    ("America/Bahia", "Bahia (UTC−3)"),
    ("America/Fortaleza", "Nordeste (UTC−3)"),
    ("America/Recife", "Pernambuco (UTC−3)"),
    ("America/Belem", "Pará (UTC−3)"),
    ("America/Araguaina", "Tocantins (UTC−3)"),
    ("America/Maceio", "Alagoas e Sergipe (UTC−3)"),
    ("America/Cuiaba", "Mato Grosso (UTC−4)"),
    ("America/Campo_Grande", "Mato Grosso do Sul (UTC−4)"),
    ("America/Manaus", "Amazonas (UTC−4)"),
    ("America/Porto_Velho", "Rondônia (UTC−4)"),
    ("America/Boa_Vista", "Roraima (UTC−4)"),
    ("America/Rio_Branco", "Acre (UTC−5)"),
]
_FUSOS = {f for f, _ in FUSOS_BRASIL}


def validar_fuso(fuso: str | None, *, atual: str | None = None) -> str:
    """Fuso da atividade: um dos FUSOS_BRASIL. Vazio → o atual (ou Brasília). Um fuso antigo fora da lista continua
    válido enquanto não for trocado (só se valida quando o valor muda)."""
    valor = (fuso or "").strip() or atual or FUSO_PADRAO
    if valor == atual or valor in _FUSOS:
        return valor
    raise RegraViolada("Fuso horário inválido. Escolha um dos fusos do Brasil da lista.")


# ------------------------------------------------------------------------------------------------ participantes
def validar_participantes(ids: list[int] | None, *, existentes: set[int], associados: set[int] | None) -> list[int]:
    """Participantes (pessoas) sem repetição, na ordem enviada. Precisam existir (`existentes`); com oportunidade,
    precisam estar entre os contatos dela (`associados`; None = atividade sem oportunidade)."""
    limpos: list[int] = []
    for i in ids or []:
        if i not in limpos:
            limpos.append(i)
    if any(i not in existentes for i in limpos):
        raise RegraViolada("Participante não encontrado. Escolha pessoas cadastradas.")
    if associados is not None and any(i not in associados for i in limpos):
        raise RegraViolada("Escolha participantes entre os contatos da oportunidade "
                           "(ou associe a pessoa à oportunidade antes).")
    return limpos


def texto_participantes(pessoas: list[tuple[str, str | None]]) -> str | None:
    """"Nome <email>; Nome" a partir de (nome, email) na ordem dos participantes."""
    partes = [f"{nome} <{email}>" if email else nome for nome, email in pessoas]
    return "; ".join(partes) or None
