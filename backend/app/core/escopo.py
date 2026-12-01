"""Escopo de visão (opções do perfil; pensado para o Comercial).

- `somente_meus_registros`: só os registros de que é o RESPONSÁVEL.
- `ver_atividades_outros` (0010): desligado = só as atividades suas.
- `ver_todas_equipes` (0010): desligado = metas, forecast e desempenho só seus.
Em todos os casos, quem é GESTOR (líder) de uma equipe ativa também vê os membros dessa equipe. Administrador nunca é
restrito.

CONTRATO para os módulos:
    consulta = escopo.filtrar_meus(ctx, select(Oportunidade), Oportunidade.responsavel_id)
    if not escopo.pode_acessar(ctx, oportunidade.responsavel_id): raise HTTPException(404, ...)
    ids = escopo.usuarios_visiveis(ctx, "atividades")   # None = todos; senão o conjunto de usuario_id visíveis
    ids = escopo.usuarios_visiveis(ctx, "equipes")      # metas / forecast / desempenho
"""

from typing import Any, Literal

from sqlalchemy import select

from app.core.models import Equipe, EquipeUsuario, Usuario

Visao = Literal["registros", "atividades", "equipes"]


def usuario_restrito(usuario: Usuario) -> bool:
    p = usuario.perfil_acesso
    return bool(p and not p.administrador and p.somente_meus_registros)


def _restrito(usuario: Usuario, visao: Visao) -> bool:
    p = usuario.perfil_acesso
    if p is None or p.administrador:
        return False
    if visao == "registros":
        return bool(p.somente_meus_registros)
    if visao == "atividades":
        return bool(p.somente_meus_registros or not p.ver_atividades_outros)
    return not p.ver_todas_equipes


def equipe_gerida_membros(db, usuario_id: int) -> set[int]:
    """Usuários das equipes ATIVAS em que `usuario_id` é o gestor (líder). Inclui o próprio."""
    ids = {usuario_id}
    lideradas = select(Equipe.id).where(Equipe.lider_id == usuario_id, Equipe.ativo.is_(True))
    ids.update(db.scalars(select(EquipeUsuario.usuario_id).where(EquipeUsuario.equipe_id.in_(lideradas))))
    return ids


def usuarios_visiveis(ctx: Any, visao: Visao = "registros") -> set[int] | None:
    """None = vê todos. Senão: ele mesmo + os membros das equipes que gere."""
    if not _restrito(ctx.usuario, visao):
        return None
    return equipe_gerida_membros(ctx.db, ctx.usuario.id)


def filtrar_meus(ctx: Any, consulta, coluna_responsavel, visao: Visao = "registros"):
    """Restringe `consulta` (select) às linhas cujo responsável o usuário pode ver."""
    ids = usuarios_visiveis(ctx, visao)
    if ids is None:
        return consulta
    return consulta.where(coluna_responsavel.in_(ids))


def pode_acessar(ctx: Any, responsavel_id: int | None, visao: Visao = "registros") -> bool:
    """Item específico: quem é restrito só abre o que pode ver (responda 404, não 403, para não revelar que existe)."""
    ids = usuarios_visiveis(ctx, visao)
    return ids is None or responsavel_id in ids
