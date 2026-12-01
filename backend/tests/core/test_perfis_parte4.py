"""Parte 4 §1.5: opções do perfil "Ver atividades de outros responsáveis" e "Ver metas, forecast e desempenho de todas as
pessoas e equipes" (PerfilIn/Out, /auth/me, auditoria; administrador ignora)."""

from app.core.models import Auditoria, PerfilAcesso
from tests.conftest import auth, criar_usuario, entrar

URL = "/api/config/perfis"


def _corpo(**kw):
    c = {"nome": "Vendas restrito", "permissoes": ["comercial.atividades.ver"], "somente_meus_registros": False}
    c.update(kw)
    return c


def test_criar_alterar_e_auditar(client, db, token_admin):
    h = auth(token_admin)
    r = client.post(URL, json=_corpo(ver_atividades_outros=False), headers=h)
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["ver_atividades_outros"] is False and p["ver_todas_equipes"] is True  # padrão: vê tudo
    aud = db.query(Auditoria).filter_by(acao="perfil_acesso.criar", entidade_id=str(p["id"])).one()
    assert aud.depois_json["ver_atividades_outros"] is False

    r = client.put(f"{URL}/{p['id']}", json=_corpo(ver_atividades_outros=False, ver_todas_equipes=False), headers=h)
    assert r.status_code == 200 and r.json()["ver_todas_equipes"] is False
    aud = db.query(Auditoria).filter_by(acao="perfil_acesso.alterar", entidade_id=str(p["id"])).one()
    assert aud.antes_json == {"ver_todas_equipes": True} and aud.depois_json == {"ver_todas_equipes": False}
    assert any(x["id"] == p["id"] and x["ver_todas_equipes"] is False for x in client.get(URL, headers=h).json())

    # duplicar mantém as opções
    r = client.post(f"{URL}/{p['id']}/duplicar", headers=h)
    assert r.status_code == 201 and r.json()["ver_atividades_outros"] is False


def test_administrador_ignora(client, db, token_admin):
    r = client.post(URL, json=_corpo(nome="Chefes", administrador=True, ver_atividades_outros=False,
                                     ver_todas_equipes=False), headers=auth(token_admin))
    assert r.status_code == 201
    assert r.json()["ver_atividades_outros"] is True and r.json()["ver_todas_equipes"] is True


def test_me_traz_as_opcoes(client, db):
    u = criar_usuario(db, "Comercial", email="vend@exemplo.com", login="vend")
    p = db.get(PerfilAcesso, u.perfil_acesso_id)
    p.ver_todas_equipes = False
    db.commit()
    me = client.get("/api/auth/me", headers=auth(entrar(client, "vend").json()["access_token"])).json()
    assert me["ver_todas_equipes"] is False and me["ver_atividades_outros"] is True


def test_validacao_e_permissao(client, db, token_admin):
    assert client.post(URL, json=_corpo(ver_todas_equipes="talvez"), headers=auth(token_admin)).status_code == 422
    criar_usuario(db, "Comercial", email="c@exemplo.com", login="com")
    h = auth(entrar(client, "com").json()["access_token"])
    assert client.post(URL, json=_corpo(), headers=h).status_code == 403
    assert client.put(f"{URL}/99999", json=_corpo(), headers=auth(token_admin)).status_code == 404
