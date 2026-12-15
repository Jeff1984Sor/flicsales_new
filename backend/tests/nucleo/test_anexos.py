"""Anexos em qualquer registro (/nucleo/anexos/<tipo>/{id}): ciclo, permissão do próprio registro e escopo."""

import pytest
from sqlalchemy import select

from app import seed
from app.core.db import hoje
from app.core.models import Auditoria, PerfilAcesso
from app.modules.comercial.models import (
    Atividade,
    Comunicacao,
    Meta,
    ModeloComunicacao,
    ModeloProposta,
    Oportunidade,
    Playbook,
    Proposta,
)
from app.modules.financeiro.models import Cobranca, Recorrencia, Titulo, Transferencia
from app.modules.nucleo.models import Anexo, Categoria, CentroCusto, ContaFinanceira, Pessoa, Produto
from app.modules.nucleo.rotas_anexos import OBJETOS

PDF = {"arquivo": ("contrato assinado.pdf", b"%PDF-1.4 teste", "text/html")}
MODELOS = {"oportunidade": Oportunidade, "atividade": Atividade, "comunicacao": Comunicacao, "proposta": Proposta,
           "modelo-proposta": ModeloProposta, "meta": Meta, "playbook": Playbook, "modelo": ModeloComunicacao,
           "pessoa": Pessoa, "produto": Produto, "titulo": Titulo, "cobranca": Cobranca, "recorrencia": Recorrencia,
           "transferencia": Transferencia, "categoria": Categoria, "centro-custo": CentroCusto, "conta": ContaFinanceira}


@pytest.fixture
def dados(db, gestor):
    seed.semear(db, hoje())
    db.commit()


def test_todos_os_tipos_aceitam_anexo(db, gestor, dados):
    assert set(MODELOS) | {"tarefa"} == set(OBJETOS)
    testados = 0
    for tipo, modelo in MODELOS.items():
        alvo = db.scalar(select(modelo.id).limit(1))
        assert gestor.get(f"/nucleo/anexos/{tipo}/999999").status_code == 404, tipo
        if alvo is None:
            continue  # o seed não tem esse registro
        testados += 1
        r = gestor.post(f"/nucleo/anexos/{tipo}/{alvo}", files=PDF)
        assert r.status_code == 201, (tipo, r.text)
        assert [a["id"] for a in gestor.get(f"/nucleo/anexos/{tipo}/{alvo}").json()] == [r.json()["id"]]
        assert gestor.get(r.json()["url"]).content == b"%PDF-1.4 teste"
    assert testados >= 11


def test_ciclo_auditoria_e_validacao(db, gestor, dados):
    op = db.scalar(select(Oportunidade.id).limit(1))
    outra = db.scalar(select(Oportunidade.id).where(Oportunidade.id != op).limit(1))
    url = f"/nucleo/anexos/oportunidade/{op}"
    a = gestor.post(url, files=PDF).json()
    assert a["nome"] == "contrato assinado.pdf" and a["mime"] == "application/pdf" and a["enviado_por_nome"]
    baixado = gestor.get(a["url"])
    assert "attachment" in baixado.headers["content-disposition"]
    assert baixado.headers["x-content-type-options"] == "nosniff"
    # anexo de um registro não abre pelo id de outro
    assert gestor.get(f"/nucleo/anexos/oportunidade/{outra}/{a['id']}/arquivo").status_code == 404
    assert gestor.get(f"/nucleo/anexos/pessoa/{op}/{a['id']}/arquivo").status_code == 404
    for nome, conteudo in (("x.exe", b"MZ"), ("x.pdf", b"nao e pdf"), ("x.pdf", b""), ("x.svg", b"<svg/>")):
        assert gestor.post(url, files={"arquivo": (nome, conteudo)}).status_code == 400
    assert gestor.post(url, files={"arquivo": ("g.pdf", b"%PDF-" + b"0" * (10 * 1024 * 1024))}).status_code == 400
    assert gestor.delete(f"{url}/{a['id']}").json()["ativo"] is False
    assert gestor.get(url).json() == [] and db.get(Anexo, a["id"]) is not None
    acoes = set(db.scalars(select(Auditoria.acao).where(Auditoria.entidade == "oportunidade")))
    assert {"anexo.criar", "anexo.arquivar"} <= acoes


def test_permissao_e_escopo_do_registro(db, gestor, comercial, financeiro, leitura, dados):
    pagar = db.scalar(select(Titulo.id).where(Titulo.direcao == "pagar").limit(1))
    receber = db.scalar(select(Titulo.id).where(Titulo.direcao == "receber").limit(1))
    op = db.scalar(select(Oportunidade.id).where(Oportunidade.responsavel_id != comercial.usuario.id).limit(1))
    assert comercial.get(f"/nucleo/anexos/titulo/{pagar}").status_code == 404  # comercial não vê contas a pagar
    assert comercial.get(f"/nucleo/anexos/titulo/{receber}").status_code == 200
    assert comercial.post(f"/nucleo/anexos/titulo/{receber}", files=PDF).status_code == 403
    assert financeiro.post(f"/nucleo/anexos/titulo/{pagar}", files=PDF).status_code == 201
    assert financeiro.post(f"/nucleo/anexos/oportunidade/{op}", files=PDF).status_code == 403
    assert leitura.get(f"/nucleo/anexos/oportunidade/{op}").status_code == 200
    a = gestor.post(f"/nucleo/anexos/oportunidade/{op}", files=PDF).json()
    assert leitura.delete(f"/nucleo/anexos/oportunidade/{op}/{a['id']}").status_code == 403
    db.scalar(select(PerfilAcesso).where(PerfilAcesso.nome == "Comercial")).somente_meus_registros = True
    db.commit()
    assert comercial.get(f"/nucleo/anexos/oportunidade/{op}").status_code == 404
    assert comercial.get(a["url"]).status_code == 404
