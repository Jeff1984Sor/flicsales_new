"""Equipes (Administração › Usuários e perfis › Equipes): nome único, líder ativo que também é membro.

Não se exclui equipe: inativa-se (`ativo=False`). Metas por equipe somam os resultados dos membros.
"""

from app.domain import RegraViolada
from app.domain.cadastro import chave_de_nome, validar_nome

LIMITE_NOME = 120
LIMITE_DESCRICAO = 1000


def validar_nome_equipe(nome: str | None, chaves_outras: set[str]) -> str:
    """Nome obrigatório (espaços colapsados), até 120, e único sem diferenciar maiúsculas/acentos.
    `chaves_outras` = `chave_de_nome` das OUTRAS equipes (exclua a própria ao renomear)."""
    limpo = validar_nome(nome, o_que="o nome da equipe")
    if len(limpo) > LIMITE_NOME:
        raise RegraViolada(f"O nome da equipe tem no máximo {LIMITE_NOME} caracteres.")
    if chave_de_nome(limpo) in chaves_outras:
        raise RegraViolada("Já existe uma equipe com este nome. Escolha outro nome ou edite a equipe existente.")
    return limpo


def validar_descricao_equipe(descricao: str | None) -> str | None:
    limpo = (descricao or "").strip()
    if len(limpo) > LIMITE_DESCRICAO:
        raise RegraViolada(f"A descrição da equipe tem no máximo {LIMITE_DESCRICAO} caracteres.")
    return limpo or None


def montar_membros(*, membros_ids: list[int], lider_id: int | None, usuarios_ativos: set[int]) -> list[int]:
    """Membros sem repetição (ordem de chegada), com o líder incluído. Todos precisam ser usuários ativos
    (`usuarios_ativos` = ids de usuários ativos entre os enviados e o líder)."""
    if lider_id is not None and lider_id not in usuarios_ativos:
        raise RegraViolada("O gestor da equipe precisa ser um usuário ativo. Escolha outro gestor.")
    vistos: list[int] = []
    for uid in [*membros_ids, *([lider_id] if lider_id is not None else [])]:
        if uid not in vistos:
            vistos.append(uid)
    invalidos = [u for u in vistos if u not in usuarios_ativos]
    if invalidos:
        raise RegraViolada("Só usuários ativos podem ser membros da equipe. Remova os inativos ou não encontrados.")
    return vistos
