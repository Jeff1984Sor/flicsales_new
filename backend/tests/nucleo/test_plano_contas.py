"""Plano de contas (rotas /nucleo/categorias): código automático, edição validada e lista em árvore."""

from app.modules.nucleo.models import Categoria


def test_codigo_automatico_e_lista_em_arvore(financeiro, db):
    rec = financeiro.post("/nucleo/categorias", {"nome": "Receitas", "natureza": "receita"}).json()
    desp = financeiro.post("/nucleo/categorias", {"nome": "Despesas", "natureza": "despesa"}).json()
    hon = financeiro.post("/nucleo/categorias", {"nome": "Honorários", "natureza": "despesa",
                                                 "superior_id": desp["id"]}).json()
    mat = financeiro.post("/nucleo/categorias", {"nome": "Materiais", "natureza": "despesa",
                                                 "superior_id": desp["id"]}).json()
    serv = financeiro.post("/nucleo/categorias", {"nome": "Serviços", "natureza": "receita",
                                                  "superior_id": rec["id"], "codigo": "1.5"}).json()
    assert (rec["codigo"], desp["codigo"], hon["codigo"], mat["codigo"], serv["codigo"]) == ("1", "2", "2.1", "2.2", "1.5")
    lista = financeiro.get("/nucleo/categorias").json()
    assert [(c["codigo"], c["nivel"]) for c in lista] == [("1", 0), ("1.5", 1), ("2", 0), ("2.1", 1), ("2.2", 1)]
    assert [c["codigo"] for c in financeiro.get("/nucleo/categorias?q=2.1").json()] == ["2.1"]


def test_codigo_validado_na_edicao_e_ao_trocar_superior(financeiro, db):
    a = financeiro.post("/nucleo/categorias", {"nome": "Administrativo", "natureza": "despesa"}).json()
    b = financeiro.post("/nucleo/categorias", {"nome": "Pessoal", "natureza": "despesa"}).json()
    e = financeiro.post("/nucleo/categorias", {"nome": "Energia", "natureza": "despesa", "superior_id": a["id"]}).json()
    r = financeiro.post("/nucleo/categorias", {"nome": "Água", "natureza": "despesa", "codigo": "1"})
    assert r.status_code == 400 and "código 1" in r.json()["detail"]
    r = financeiro.patch(f"/nucleo/categorias/{e['id']}", {"codigo": "2.1"})
    assert r.status_code == 400 and "1.N" in r.json()["detail"]
    assert financeiro.patch(f"/nucleo/categorias/{e['id']}", {"codigo": "1.7"}).json()["codigo"] == "1.7"
    r = financeiro.patch(f"/nucleo/categorias/{e['id']}", {"superior_id": b["id"]}).json()
    assert r["codigo"] == "2.1"  # mudou de conta superior: código novo no nível
    assert financeiro.patch(f"/nucleo/categorias/{b['id']}", {"codigo": "9"}).status_code == 400  # tem subconta
    assert financeiro.patch(f"/nucleo/categorias/{e['id']}", {"codigo": ""}).json()["codigo"] == "2.1"  # não apaga


def test_conta_antiga_sem_codigo_ganha_codigo_ao_receber_subconta(db, financeiro):
    velha = Categoria(nome="Antiga", natureza="receita")
    db.add(velha)
    db.commit()
    db.execute(Categoria.__table__.update().where(Categoria.id == velha.id).values(codigo=None))  # como antes da 0013
    db.commit()
    r = financeiro.post("/nucleo/categorias", {"nome": "Filha", "natureza": "receita", "superior_id": velha.id})
    assert r.status_code == 201, r.text
    db.refresh(velha)
    assert velha.codigo == "1" and r.json()["codigo"] == "1.1"
