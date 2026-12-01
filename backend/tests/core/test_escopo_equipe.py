"""Escopo de visão (0010): perfil restrito vê o que é seu + o das equipes que gere; administrador vê tudo."""

from types import SimpleNamespace

from app.core import escopo
from app.core.models import Equipe, EquipeUsuario, PerfilAcesso
from tests.conftest import criar_usuario


def _ctx(db, u):
    db.refresh(u)
    return SimpleNamespace(db=db, usuario=u)


def test_admin_ve_todos(db, admin):
    assert escopo.usuarios_visiveis(_ctx(db, admin), "atividades") is None


def test_gestor_de_equipe_ve_os_membros(db):
    lider = criar_usuario(db, "Comercial", email="lider@x.com")
    membro = criar_usuario(db, "Comercial", email="membro@x.com")
    outro = criar_usuario(db, "Comercial", email="outro@x.com")
    p = db.get(PerfilAcesso, lider.perfil_acesso_id)
    p.somente_meus_registros, p.ver_atividades_outros, p.ver_todas_equipes = True, False, False
    eq = Equipe(nome="Vendas SP", lider_id=lider.id)
    db.add(eq)
    db.flush()
    db.add_all([EquipeUsuario(equipe_id=eq.id, usuario_id=membro.id)])
    db.commit()
    for visao in ("registros", "atividades", "equipes"):
        assert escopo.usuarios_visiveis(_ctx(db, lider), visao) == {lider.id, membro.id}
        assert escopo.usuarios_visiveis(_ctx(db, membro), visao) == {membro.id}
    assert escopo.pode_acessar(_ctx(db, lider), membro.id) and not escopo.pode_acessar(_ctx(db, lider), outro.id)
    eq.ativo = False
    db.commit()
    assert escopo.usuarios_visiveis(_ctx(db, lider), "atividades") == {lider.id}


def test_opcoes_independentes(db):
    u = criar_usuario(db, "Comercial", email="c@x.com")
    p = db.get(PerfilAcesso, u.perfil_acesso_id)
    p.somente_meus_registros, p.ver_atividades_outros, p.ver_todas_equipes = False, False, True
    db.commit()
    ctx = _ctx(db, u)
    assert escopo.usuarios_visiveis(ctx, "registros") is None
    assert escopo.usuarios_visiveis(ctx, "atividades") == {u.id}
    assert escopo.usuarios_visiveis(ctx, "equipes") is None
