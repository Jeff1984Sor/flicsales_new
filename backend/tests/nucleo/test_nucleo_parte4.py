"""Parte 4 §1.1/§1.2: origem como lista da Governança, tamanho da empresa, nome no WhatsApp da pessoa."""

from sqlalchemy import select

from app.core.models import Auditoria
from app.domain import listas as dom_listas
from app.modules.nucleo import servico
from app.modules.nucleo.models import Empresa, OpcaoLista


def test_lista_de_origem_nasce_com_padroes_e_usadas(gestor, comercial, db):
    db.add_all([Empresa(nome="A", origem="Feira 2025", campos_custom={}),
                Empresa(nome="B", origem="indicação", campos_custom={})])  # igual a "Indicação": não duplica
    db.commit()
    r = comercial.get("/nucleo/listas/origem")  # livre para logados (alimenta o select)
    assert r.status_code == 200, r.text
    nomes = [o["nome"] for o in r.json()]
    assert nomes[:5] == list(dom_listas.PADROES["origem"]) and "Feira 2025" in nomes
    assert len([n for n in nomes if n.lower() == "indicação"]) == 1
    assert comercial.get("/nucleo/listas/origem").json() == r.json()  # idempotente
    # Governança: cria, valida e inativa como as outras listas
    r = gestor.post("/nucleo/listas/origem", {"nome": "LinkedIn"})
    assert r.status_code == 201 and r.json()["tipo"] == "origem"
    r = gestor.post("/nucleo/listas/origem", {"nome": "linkedin"})
    assert r.status_code == 400 and "Já existe origem" in r.json()["detail"]
    assert comercial.post("/nucleo/listas/origem", {"nome": "X"}).status_code == 403
    assert gestor.get("/nucleo/listas/outra").status_code == 404


def test_garantir_listas_semeia_origem(db):
    db.add(Empresa(nome="A", origem="Evento interno", campos_custom={}))
    db.commit()
    assert servico.garantir_listas_padrao(db) > 0
    assert "Evento interno" in db.scalars(select(OpcaoLista.nome).where(OpcaoLista.tipo == "origem")).all()
    assert servico.garantir_listas_padrao(db) == 0


def test_empresa_tamanho(gestor, db):
    r = gestor.post("/nucleo/empresas", {"nome": "Aurora", "porte": "EPP", "tamanho": "50 funcionários",
                                         "origem": "Site"})
    assert r.status_code == 201, r.text
    assert r.json()["tamanho"] == "50 funcionários" and r.json()["unida_em_id"] is None
    eid = r.json()["id"]
    r = gestor.patch(f"/nucleo/empresas/{eid}", {"tamanho": "200"})
    assert r.status_code == 200 and r.json()["tamanho"] == "200" and r.json()["porte"] == "EPP"
    assert gestor.patch(f"/nucleo/empresas/{eid}", {"tamanho": "x" * 61}).status_code == 422
    assert db.query(Auditoria).filter_by(acao="empresa.alterar", entidade_id=str(eid)).count() == 1


def test_pessoa_whatsapp_nome_e_sem_responsavel(gestor, db):
    r = gestor.post("/nucleo/pessoas", {"nome": "Paula", "telefone": "11 98888-7777", "whatsapp_nome": "Paula M."})
    assert r.status_code == 201, r.text
    assert r.json()["whatsapp_nome"] == "Paula M."
    pid = r.json()["id"]
    r = gestor.patch(f"/nucleo/pessoas/{pid}", {"whatsapp_nome": None})
    assert r.status_code == 200 and r.json()["whatsapp_nome"] is None
    assert gestor.patch(f"/nucleo/pessoas/{pid}", {"whatsapp_nome": "x" * 121}).status_code == 422
    assert gestor.patch("/nucleo/pessoas/99999", {"whatsapp_nome": "x"}).status_code == 404


def test_campos_padrao_trazem_novos_campos(gestor):
    emp = {c["campo"] for c in gestor.get("/nucleo/campos/padroes", params={"objeto": "empresa"}).json()}
    pes = {c["campo"] for c in gestor.get("/nucleo/campos/padroes", params={"objeto": "pessoa"}).json()}
    assert "tamanho" in emp and "whatsapp_nome" in pes
