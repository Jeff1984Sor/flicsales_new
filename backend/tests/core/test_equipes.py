"""Equipes (Administração › Usuários e perfis › Equipes): CRUD sem exclusão, líder como membro, nome único,
opções livres para logados, `UsuarioOut.equipes` e auditoria com membros."""

from sqlalchemy import select

from app.core.models import Auditoria, Usuario
from tests.conftest import auth, criar_usuario, entrar

EQ = "/api/config/equipes"


def _cab(client, login):
    return auth(entrar(client, login).json()["access_token"])


def _usuarios(db):
    ana = criar_usuario(db, "Comercial", email="ana@exemplo.com", login="ana")
    rui = criar_usuario(db, "Comercial", email="rui@exemplo.com", login="rui")
    return ana, rui


def test_criar_listar_e_ver_equipe(client, db, token_admin):
    h = auth(token_admin)
    ana, rui = _usuarios(db)
    r = client.post(EQ, headers=h, json={"nome": " Time  Sul ", "descricao": "Contas do Sul", "lider_id": ana.id,
                                         "membros_ids": [rui.id]})
    assert r.status_code == 201, r.text
    e = r.json()
    assert (e["nome"], e["descricao"], e["lider_id"], e["lider_nome"], e["ativo"], e["total_membros"]) == (
        "Time Sul", "Contas do Sul", ana.id, ana.nome, True, 2)
    assert {m["id"] for m in e["membros"]} == {ana.id, rui.id}  # o líder entra como membro
    assert {"id", "nome", "email"} <= set(e["membros"][0])
    assert client.get(f"{EQ}/{e['id']}", headers=h).json()["nome"] == "Time Sul"
    assert [x["nome"] for x in client.get(EQ, headers=h).json()] == ["Time Sul"]
    aud = db.scalar(select(Auditoria).where(Auditoria.acao == "equipe.criar"))
    assert aud is not None and sorted(aud.depois_json["membros_ids"]) == sorted([ana.id, rui.id])


def test_nome_unico_sem_diferenciar_maiusculas_e_acentos(client, db, token_admin):
    h = auth(token_admin)
    assert client.post(EQ, headers=h, json={"nome": "Expansão"}).status_code == 201
    r = client.post(EQ, headers=h, json={"nome": "EXPANSAO"})
    assert r.status_code == 400 and "Já existe uma equipe" in r.json()["detail"]
    r = client.post(EQ, headers=h, json={"nome": "   "})
    assert r.status_code == 400 and r.json()["detail"] == "Informe o nome da equipe."
    assert client.post(EQ, headers=h, json={}).status_code == 422


def test_lider_e_membros_precisam_estar_ativos(client, db, token_admin):
    h = auth(token_admin)
    ana, rui = _usuarios(db)
    rui.ativo = False
    db.commit()
    r = client.post(EQ, headers=h, json={"nome": "A", "lider_id": rui.id})
    assert r.status_code == 400 and "gestor da equipe precisa ser um usuário ativo" in r.json()["detail"]
    r = client.post(EQ, headers=h, json={"nome": "A", "membros_ids": [ana.id, rui.id]})
    assert r.status_code == 400 and "Só usuários ativos" in r.json()["detail"]
    r = client.post(EQ, headers=h, json={"nome": "A", "membros_ids": [999]})
    assert r.status_code == 400


def test_alterar_grava_so_o_que_veio_e_audita_membros(client, db, token_admin):
    h = auth(token_admin)
    ana, rui = _usuarios(db)
    eid = client.post(EQ, headers=h, json={"nome": "Time", "descricao": "D", "membros_ids": [ana.id]}).json()["id"]
    r = client.patch(f"{EQ}/{eid}", headers=h, json={"membros_ids": [rui.id]})
    assert r.status_code == 200, r.text
    assert [m["id"] for m in r.json()["membros"]] == [rui.id] and r.json()["descricao"] == "D"
    aud = db.scalar(select(Auditoria).where(Auditoria.acao == "equipe.alterar"))
    assert aud.antes_json == {"membros_ids": [ana.id]} and aud.depois_json == {"membros_ids": [rui.id]}
    # líder novo entra como membro sem perder os demais
    r = client.patch(f"{EQ}/{eid}", headers=h, json={"lider_id": ana.id})
    assert {m["id"] for m in r.json()["membros"]} == {ana.id, rui.id} and r.json()["lider_nome"] == ana.nome
    r = client.patch(f"{EQ}/{eid}", headers=h, json={"nome": "Time Norte", "descricao": None})
    assert (r.json()["nome"], r.json()["descricao"], r.json()["total_membros"]) == ("Time Norte", None, 2)
    r = client.patch(f"{EQ}/{eid}", headers=h, json={"nome": None})
    assert r.status_code == 400
    assert client.patch(f"{EQ}/999", headers=h, json={"nome": "X"}).status_code == 404
    assert client.get(f"{EQ}/999", headers=h).status_code == 404


def test_inativar_em_vez_de_excluir(client, db, token_admin):
    h = auth(token_admin)
    eid = client.post(EQ, headers=h, json={"nome": "Velha"}).json()["id"]
    assert client.patch(f"{EQ}/{eid}", headers=h, json={"ativo": False}).json()["ativo"] is False
    assert client.get(EQ, headers=h).json() == []
    assert [e["nome"] for e in client.get(EQ, headers=h, params={"incluir_inativas": True}).json()] == ["Velha"]
    assert client.get(f"{EQ}/opcoes", headers=h).json() == []
    assert client.delete(f"{EQ}/{eid}", headers=h).status_code == 405  # não há exclusão


def test_opcoes_livres_e_permissao(client, db, token_admin):
    h = auth(token_admin)
    client.post(EQ, headers=h, json={"nome": "Beta"})
    client.post(EQ, headers=h, json={"nome": "Alfa"})
    criar_usuario(db, "Comercial", email="vend@exemplo.com", login="vend")
    v = _cab(client, "vend")
    r = client.get(f"{EQ}/opcoes", headers=v)
    assert r.status_code == 200 and [e["nome"] for e in r.json()] == ["Alfa", "Beta"]
    assert set(r.json()[0]) == {"id", "nome"}
    assert client.get(EQ, headers=v).status_code == 403
    assert client.post(EQ, headers=v, json={"nome": "X"}).status_code == 403
    assert client.patch(f"{EQ}/1", headers=v, json={"nome": "X"}).status_code == 403
    assert client.get(f"{EQ}/opcoes").status_code == 401


def test_usuario_out_traz_as_equipes(client, db, token_admin):
    h = auth(token_admin)
    ana, _ = _usuarios(db)
    client.post(EQ, headers=h, json={"nome": "Time A", "membros_ids": [ana.id]})
    client.post(EQ, headers=h, json={"nome": "Time B", "lider_id": ana.id})
    lista = client.get("/api/config/usuarios", headers=h).json()
    u = next(x for x in lista if x["id"] == ana.id)
    assert [e["nome"] for e in u["equipes"]] == ["Time A", "Time B"]
    r = client.patch(f"/api/config/usuarios/{ana.id}", headers=h, json={"telefone": "11999990000"})
    assert [e["nome"] for e in r.json()["equipes"]] == ["Time A", "Time B"]
    assert db.get(Usuario, ana.id) is not None
