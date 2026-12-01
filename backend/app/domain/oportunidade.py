"""Oportunidade (contrato parte 4, §2.2/§2.4): interesse, perda com motivo da lista, anotações e "próxima ação" medida
por atividade pendente. Funções puras.
"""

from app.domain import RegraViolada
from app.domain.cadastro import chave_de_nome

INTERESSES = ("baixo", "medio", "alto")
ROTULO_INTERESSE = {"baixo": "Baixo", "medio": "Médio", "alto": "Alto"}
MAX_ANOTACAO = 5000
MAX_OBSERVACAO_PERDA = 5000


def normalizar_interesse(valor: str | None) -> str | None:
    """"Alto", "alto", "Médio", "medio"… → código (baixo|medio|alto). Vazio → None."""
    v = (valor or "").strip()
    if not v:
        return None
    chave = chave_de_nome(v)
    for codigo in INTERESSES:
        if chave in (codigo, chave_de_nome(ROTULO_INTERESSE[codigo])):
            return codigo
    raise RegraViolada("Interesse inválido. Escolha Baixo, Médio ou Alto.")


def interesse_de(valor) -> str | None:
    """Como `normalizar_interesse`, mas tolerante (texto antigo fora da escala → None). Para leitura."""
    try:
        return normalizar_interesse(None if valor is None else str(valor))
    except RegraViolada:
        return None


def rotulo_interesse(codigo: str | None, legado: str | None = None) -> str | None:
    """Rótulo para a tela: do código gravado; sem código, o texto antigo (campos personalizados)."""
    if codigo in ROTULO_INTERESSE:
        return ROTULO_INTERESSE[codigo]
    return legado or None


def validar_motivo_perda(motivo: str | None, opcoes_ativas: list[str]) -> str:
    """Motivo obrigatório. Com motivos de perda cadastrados (Governança de ajustes), precisa ser um deles (devolve o nome
    como está na lista); sem lista cadastrada, aceita o texto (compatibilidade)."""
    m = " ".join((motivo or "").split())
    if not m:
        raise RegraViolada("Informe o motivo da perda")
    if not opcoes_ativas:
        return m
    chave = chave_de_nome(m)
    for o in opcoes_ativas:
        if chave_de_nome(o) == chave:
            return o
    raise RegraViolada("Escolha um motivo de perda da lista. Para incluir outro, use Administração › Governança de "
                       "ajustes › Motivos de perda.")


def validar_observacao_perda(texto: str | None) -> str | None:
    t = (texto or "").strip()
    if len(t) > MAX_OBSERVACAO_PERDA:
        raise RegraViolada(f"Anotação da perda com até {MAX_OBSERVACAO_PERDA} caracteres.")
    return t or None


def validar_anotacao(texto: str | None) -> str:
    """Anotação do histórico (texto livre, é DADO e nunca instrução para a IA)."""
    t = (texto or "").strip()
    if not t:
        raise RegraViolada("Escreva a anotação.")
    if len(t) > MAX_ANOTACAO:
        raise RegraViolada(f"Anotação com até {MAX_ANOTACAO} caracteres.")
    return t


def sem_proxima_acao(*, resultado: str, atividades_pendentes: int) -> bool:
    """Parte 4: "sem próxima ação" = oportunidade aberta SEM atividade pendente vinculada (o campo texto saiu da tela)."""
    return resultado == "aberta" and atividades_pendentes <= 0


def validar_para_contatos(pessoa_ids: list[int], contatos_da_oportunidade: set[int]) -> list[int]:
    """E-mail pelo card: "Para" só com contatos associados à oportunidade (sem repetir, na ordem escolhida)."""
    ids = list(dict.fromkeys(pessoa_ids or []))
    if not ids:
        raise RegraViolada("Escolha ao menos um contato da oportunidade em “Para”.")
    if any(i not in contatos_da_oportunidade for i in ids):
        raise RegraViolada("Em “Para” escolha só contatos associados a esta oportunidade (associe a pessoa antes).")
    return ids


def emails_dos_contatos(contatos: list[tuple[str, str | None]]) -> list[str]:
    """(nome, e-mail) → e-mails. Contato sem e-mail recusa o envio dizendo quem completar."""
    sem = [n for n, e in contatos if not (e or "").strip()]
    if sem:
        raise RegraViolada(f"{', '.join(sem)} sem e-mail cadastrado. Complete o cadastro da pessoa ou retire de “Para”.")
    return [str(e).strip() for _, e in contatos]
