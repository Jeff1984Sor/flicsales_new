"""Contatos (pessoas) da oportunidade: o principal (`oportunidade.contato_id`) + os associados (`oportunidade_contato`).

- Sem contato principal, o primeiro associado vira o principal.
- O principal não sai da lista sem antes trocar o principal da oportunidade.
- Associar quem já está associado é recusado (sem duplicar).
"""

from app.domain import RegraViolada

LIMITE_PAPEL = 80


def validar_papel(papel: str | None) -> str | None:
    limpo = " ".join((papel or "").split())
    if len(limpo) > LIMITE_PAPEL:
        raise RegraViolada(f"O papel do contato tem no máximo {LIMITE_PAPEL} caracteres.")
    return limpo or None


def validar_associacao(*, pessoa_id: int, principal_id: int | None, associados: set[int]) -> bool:
    """Confere a associação e diz se a pessoa vira o contato principal (True quando ainda não há principal)."""
    if pessoa_id == principal_id or pessoa_id in associados:
        raise RegraViolada("Esta pessoa já é contato desta oportunidade.")
    return principal_id is None


def validar_desassociacao(*, pessoa_id: int, principal_id: int | None, associados: set[int]) -> None:
    if pessoa_id == principal_id:
        raise RegraViolada("Este é o contato principal: troque o contato principal da oportunidade antes de removê-lo.")
    if pessoa_id not in associados:
        raise RegraViolada("Esta pessoa não é contato desta oportunidade.")


def ids_dos_contatos(principal_id: int | None, associados: list[int]) -> list[int]:
    """Principal primeiro, depois os associados na ordem de associação, sem repetir."""
    out = [principal_id] if principal_id is not None else []
    out += [i for i in associados if i not in out]
    return out
