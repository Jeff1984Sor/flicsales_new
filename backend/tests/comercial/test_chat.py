"""Chat interno (contrato parte 3, §6): regras puras (app/domain/chat.py) e rotas /api/comercial/chat/*."""

import pytest
from sqlalchemy import select

from app.core.models import Auditoria, Equipe, EquipeUsuario
from app.domain import RegraViolada
from app.domain import chat as dom
from app.modules.comercial.models import Atividade, ChatParticipante, Oportunidade, Proposta
from app.modules.nucleo.models import Empresa, Pessoa
from tests.comercial.conftest import usuario

API = "/api/comercial/chat"


# ------------------------------------------------------------------------------------------------- domínio
def test_chave_direta_ordena_e_recusa_a_si_mesmo():
    assert dom.chave_direta(7, 3) == dom.chave_direta(3, 7) == (3, 7)
    with pytest.raises(RegraViolada, match="outra pessoa"):
        dom.chave_direta(4, 4)


def test_validar_texto():
    assert dom.validar_texto("  oi  ") == "oi"
    with pytest.raises(RegraViolada, match="Escreva"):
        dom.validar_texto("   ")
    with pytest.raises(RegraViolada, match="Escreva"):
        dom.validar_texto(None)
    assert len(dom.validar_texto("a" * 4000)) == 4000
    with pytest.raises(RegraViolada, match="4000"):
        dom.validar_texto("a" * 4001)


def test_nome_e_participantes_do_grupo():
    assert dom.validar_nome_grupo("  Time   Sul ") == "Time Sul"
    assert dom.validar_nome_grupo(None, "Equipe Norte") == "Equipe Norte"
    with pytest.raises(RegraViolada, match="nome"):
        dom.validar_nome_grupo("", None)
    with pytest.raises(RegraViolada, match="120"):
        dom.validar_nome_grupo("x" * 121)
    assert dom.participantes_grupo(1, [2, 1, 3], [3, 4]) == [1, 2, 3, 4]
    with pytest.raises(RegraViolada, match="ao menos uma pessoa"):
        dom.participantes_grupo(1, [1], [])


def test_validar_registro_e_href():
    assert dom.validar_registro(None, None) is None
    assert dom.validar_registro("empresa", 5) == ("empresa", 5)
    with pytest.raises(RegraViolada, match="tipo e o registro"):
        dom.validar_registro("empresa", None)
    with pytest.raises(RegraViolada, match="tipo e o registro"):
        dom.validar_registro(None, 3)
    with pytest.raises(RegraViolada, match="não aceito"):
        dom.validar_registro("titulo", 3)
    assert dom.href_registro("oportunidade", 9) == "/comercial/oportunidades?id=9"
    assert dom.href_registro("pessoa", 2) == "/comercial/pessoas?id=2"


def test_nao_lidas_e_marca_de_lida():
    msgs = [(1, 10), (2, 20), (3, 20), (4, 10)]
    assert dom.contar_nao_lidas(msgs, usuario_id=10, lida_ate_id=None) == 2  # as próprias não contam
    assert dom.contar_nao_lidas(msgs, usuario_id=10, lida_ate_id=2) == 1
    assert dom.contar_nao_lidas(msgs, usuario_id=20, lida_ate_id=4) == 0
    assert dom.nova_marca_lida(None, 3, 5) == 3
    assert dom.nova_marca_lida(4, 2, 5) == 4  # nunca volta
    assert dom.nova_marca_lida(None, 99, 5) == 5  # nunca passa da última
    assert dom.nova_marca_lida(None, 3, None) is None  # conversa sem mensagens
    with pytest.raises(RegraViolada):
        dom.nova_marca_lida(None, 0, 5)


def test_resumo_limite_e_nome():
    assert dom.resumo("linha 1\nlinha 2") == "linha 1 linha 2"
    r = dom.resumo("a" * 200)
    assert len(r) == 120 and r.endswith("…")
    assert dom.limite_pagina(None) == 50 and dom.limite_pagina(0) == 1 and dom.limite_pagina(999) == 200
    assert dom.nome_conversa("direta", None, ["Lucas"]) == "Lucas"
    assert dom.nome_conversa("grupo", "Time", ["A", "B"]) == "Time"


# ------------------------------------------------------------------------------------------------- API
def _direta(client, cab, com_id):
    return client.post(f"{API}/conversas", json={"tipo": "direta", "usuario_id": com_id}, headers=cab)


def _enviar(client, cab, cid, texto="oi", **extra):
    return client.post(f"{API}/conversas/{cid}/mensagens", json={"texto": texto, **extra}, headers=cab)


def _proposta(db, responsavel_id=None) -> Proposta:
    """O seed não traz proposta: cria uma mínima na primeira oportunidade."""
    from datetime import date
    from decimal import Decimal

    op = db.scalars(select(Oportunidade)).first()
    p = Proposta(titulo="Proposta Chat", oportunidade_id=op.id, empresa_id=op.empresa_id, versao=1, escopo="Escopo",
                 quantidade=Decimal("1"), preco_unitario=Decimal("100.00"), validade=date(2026, 12, 31),
                 condicao="à vista", responsavel_id=responsavel_id or op.responsavel_id, total=Decimal("100.00"))
    db.add(p)
    db.commit()
    return p


@pytest.fixture
def lucas(client, demo):
    from tests.comercial.conftest import _cab

    return _cab(client, "lucas")


def test_direta_idempotente_e_auditada(client, demo, marina, lucas):
    luc, mar = usuario(demo, "lucas"), usuario(demo, "marina")
    r = _direta(client, marina, luc.id)
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["tipo"] == "direta" and c["nome"] == luc.nome and c["nao_lidas"] == 0 and c["ultima_mensagem"] is None
    assert {p["id"] for p in c["participantes"]} == {luc.id, mar.id}
    # de novo, e pelo outro lado: a mesma conversa
    r2 = _direta(client, marina, luc.id)
    assert r2.status_code == 200 and r2.json()["id"] == c["id"]
    r3 = _direta(client, lucas, mar.id)
    assert r3.status_code == 200 and r3.json()["id"] == c["id"] and r3.json()["nome"] == mar.nome
    audits = demo.scalars(select(Auditoria).where(Auditoria.acao == "chat.conversa_criar")).all()
    assert len(audits) == 1


def test_direta_validacoes(client, demo, marina):
    mar = usuario(demo, "marina")
    r = _direta(client, marina, mar.id)
    assert r.status_code == 400 and "outra pessoa" in r.json()["detail"]
    r = _direta(client, marina, 99999)
    assert r.status_code == 400 and "Usuário não encontrado" in r.json()["detail"]
    luc = usuario(demo, "lucas")
    luc.ativo = False
    demo.commit()
    assert _direta(client, marina, luc.id).status_code == 400
    r = client.post(f"{API}/conversas", json={"tipo": "direta"}, headers=marina)
    assert r.status_code == 400 and "com quem" in r.json()["detail"]
    r = client.post(f"{API}/conversas", json={"tipo": "canal"}, headers=marina)
    assert r.status_code == 422


def test_grupo_por_equipe_e_participantes(client, demo, gestor, marina, lucas):
    fran, mar, luc, fin = (usuario(demo, x) for x in ("francine", "marina", "lucas", "fin"))
    eq = Equipe(nome="Time Sul")
    demo.add(eq)
    demo.flush()
    demo.add_all([EquipeUsuario(equipe_id=eq.id, usuario_id=mar.id), EquipeUsuario(equipe_id=eq.id, usuario_id=luc.id)])
    demo.commit()
    r = client.post(f"{API}/conversas", json={"tipo": "grupo", "equipe_id": eq.id}, headers=gestor)
    assert r.status_code == 201, r.text
    g = r.json()
    assert g["nome"] == "Time Sul" and g["equipe_id"] == eq.id
    assert {p["id"] for p in g["participantes"]} == {fran.id, mar.id, luc.id}
    # participante adiciona; repetir não duplica
    r = client.post(f"{API}/conversas/{g['id']}/participantes", json={"usuario_id": fin.id}, headers=marina)
    assert r.status_code == 200 and fin.id in {p["id"] for p in r.json()["participantes"]}
    r = client.post(f"{API}/conversas/{g['id']}/participantes", json={"usuario_id": fin.id}, headers=marina)
    assert len(r.json()["participantes"]) == 4
    # sair do grupo: as mensagens ficam, a conversa some da lista de quem saiu
    assert _enviar(client, lucas, g["id"], "antes de sair").status_code == 201
    r = client.post(f"{API}/conversas/{g['id']}/sair", headers=lucas)
    assert r.status_code == 200
    assert all(c["id"] != g["id"] for c in client.get(f"{API}/conversas", headers=lucas).json())
    assert client.get(f"{API}/conversas/{g['id']}/mensagens", headers=lucas).status_code == 404
    msgs = client.get(f"{API}/conversas/{g['id']}/mensagens", headers=marina).json()
    assert [m["texto"] for m in msgs] == ["antes de sair"]
    acoes = set(demo.scalars(select(Auditoria.acao).where(Auditoria.entidade == "chat_conversa")))
    assert {"chat.conversa_criar", "chat.participante_adicionar", "chat.sair"} <= acoes


def test_grupo_validacoes(client, demo, marina):
    mar, luc = usuario(demo, "marina"), usuario(demo, "lucas")
    r = client.post(f"{API}/conversas", json={"tipo": "grupo", "participantes_ids": [luc.id]}, headers=marina)
    assert r.status_code == 400 and "nome" in r.json()["detail"]
    r = client.post(f"{API}/conversas", json={"tipo": "grupo", "nome": "Só eu", "participantes_ids": [mar.id]},
                    headers=marina)
    assert r.status_code == 400 and "ao menos uma pessoa" in r.json()["detail"]
    r = client.post(f"{API}/conversas", json={"tipo": "grupo", "nome": "X", "equipe_id": 9999}, headers=marina)
    assert r.status_code == 400 and "Equipe" in r.json()["detail"]
    r = client.post(f"{API}/conversas", json={"tipo": "grupo", "nome": "X", "participantes_ids": [9999]}, headers=marina)
    assert r.status_code == 400
    # direta não aceita participante nem sair
    d = _direta(client, marina, luc.id).json()
    fran = usuario(demo, "francine")
    r = client.post(f"{API}/conversas/{d['id']}/participantes", json={"usuario_id": fran.id}, headers=marina)
    assert r.status_code == 400 and "grupos" in r.json()["detail"]
    assert client.post(f"{API}/conversas/{d['id']}/sair", headers=marina).status_code == 400


def test_nao_participante_recebe_404(client, demo, marina, gestor):
    luc = usuario(demo, "lucas")
    cid = _direta(client, marina, luc.id).json()["id"]
    assert _enviar(client, marina, cid).status_code == 201
    # o Gestor (administrador) não participa: 404 em tudo
    assert client.get(f"{API}/conversas/{cid}/mensagens", headers=gestor).status_code == 404
    assert _enviar(client, gestor, cid).status_code == 404
    assert client.post(f"{API}/conversas/{cid}/lida", json={"ate_id": 1}, headers=gestor).status_code == 404
    assert client.post(f"{API}/conversas/{cid}/participantes", json={"usuario_id": 1}, headers=gestor).status_code == 404
    assert client.post(f"{API}/conversas/{cid}/sair", headers=gestor).status_code == 404
    assert client.get(f"{API}/conversas", headers=gestor).json() == []
    assert client.get(f"{API}/conversas/9999/mensagens", headers=marina).status_code == 404


def test_mensagem_validacao(client, demo, marina):
    cid = _direta(client, marina, usuario(demo, "lucas").id).json()["id"]
    r = _enviar(client, marina, cid, "   ")
    assert r.status_code == 400 and "Escreva" in r.json()["detail"]
    r = _enviar(client, marina, cid, "a" * 4001)
    assert r.status_code == 400 and "4000" in r.json()["detail"]
    r = _enviar(client, marina, cid, "oi", registro_tipo="empresa")
    assert r.status_code == 400 and "tipo e o registro" in r.json()["detail"]
    assert _enviar(client, marina, cid, "oi", registro_tipo="titulo", registro_id=1).status_code == 422


def test_nao_lidas_e_lida(client, demo, marina, lucas):
    mar = usuario(demo, "marina")
    cid = _direta(client, lucas, mar.id).json()["id"]
    ids = [_enviar(client, lucas, cid, f"m{i}").json()["id"] for i in range(3)]
    assert client.get(f"{API}/nao-lidas", headers=marina).json() == {"total": 3}
    assert client.get(f"{API}/nao-lidas", headers=lucas).json() == {"total": 0}  # as próprias não contam
    lista = client.get(f"{API}/conversas", headers=marina).json()
    assert lista[0]["id"] == cid and lista[0]["nao_lidas"] == 3
    assert lista[0]["ultima_mensagem"]["texto"] == "m2" and lista[0]["ultima_mensagem"]["autor_nome"]
    r = client.post(f"{API}/conversas/{cid}/lida", json={"ate_id": ids[1]}, headers=marina)
    assert r.status_code == 200 and r.json() == {"conversa_id": cid, "lida_ate_id": ids[1], "nao_lidas": 1}
    # marca não volta
    r = client.post(f"{API}/conversas/{cid}/lida", json={"ate_id": ids[0]}, headers=marina)
    assert r.json()["lida_ate_id"] == ids[1]
    client.post(f"{API}/conversas/{cid}/lida", json={"ate_id": ids[2]}, headers=marina)
    assert client.get(f"{API}/nao-lidas", headers=marina).json() == {"total": 0}
    # responder também marca como lida para quem escreve
    _enviar(client, lucas, cid, "mais uma")
    _enviar(client, marina, cid, "resposta")
    assert client.get(f"{API}/nao-lidas", headers=marina).json() == {"total": 0}
    assert client.get(f"{API}/nao-lidas", headers=lucas).json() == {"total": 1}
    assert client.post(f"{API}/conversas/{cid}/lida", json={"ate_id": 0}, headers=marina).status_code == 400


def test_lista_ordenada_pela_ultima_mensagem(client, demo, marina):
    luc, fran = usuario(demo, "lucas"), usuario(demo, "francine")
    c1 = _direta(client, marina, luc.id).json()["id"]
    c2 = _direta(client, marina, fran.id).json()["id"]
    _enviar(client, marina, c2, "primeiro")
    _enviar(client, marina, c1, "depois")
    assert [c["id"] for c in client.get(f"{API}/conversas", headers=marina).json()] == [c1, c2]


def test_paginacao_antes_e_depois(client, demo, marina):
    cid = _direta(client, marina, usuario(demo, "lucas").id).json()["id"]
    ids = [_enviar(client, marina, cid, f"m{i}").json()["id"] for i in range(7)]
    url = f"{API}/conversas/{cid}/mensagens"
    ult = client.get(url, params={"limite": 3}, headers=marina).json()
    assert [m["id"] for m in ult] == ids[-3:]  # as mais recentes, em ordem cronológica
    ant = client.get(url, params={"antes_de": ids[4], "limite": 3}, headers=marina).json()
    assert [m["id"] for m in ant] == ids[1:4]
    novas = client.get(url, params={"depois_de": ids[4]}, headers=marina).json()
    assert [m["id"] for m in novas] == ids[5:]
    assert client.get(url, params={"depois_de": ids[-1]}, headers=marina).json() == []
    assert len(client.get(url, headers=marina).json()) == 7
    assert client.get(url, params={"limite": 0}, headers=marina).status_code == 422
    r = client.get(url, params={"antes_de": 1, "depois_de": 1}, headers=marina)
    assert r.status_code == 400 and "antes_de ou depois_de" in r.json()["detail"]


def test_registro_vinculado_rotulo_e_href(client, demo, marina):
    cid = _direta(client, marina, usuario(demo, "lucas").id).json()["id"]
    casos = [
        ("oportunidade", demo.scalars(select(Oportunidade)).first(), lambda o: o.titulo, "/comercial/oportunidades"),
        ("empresa", demo.scalars(select(Empresa)).first(), lambda e: e.nome, "/comercial/empresas"),
        ("pessoa", demo.scalars(select(Pessoa)).first(), lambda p: p.nome, "/comercial/pessoas"),
        ("proposta", _proposta(demo), lambda p: f"{p.titulo} v{p.versao}", "/comercial/propostas"),
        ("atividade", demo.scalars(select(Atividade)).first(), lambda a: a.assunto, "/comercial/atividades"),
    ]
    for tipo, obj, rotulo, rota in casos:
        assert obj is not None, tipo
        r = _enviar(client, marina, cid, "veja", registro_tipo=tipo, registro_id=obj.id)
        assert r.status_code == 201, r.text
        assert r.json()["registro"] == {"tipo": tipo, "id": obj.id, "rotulo": rotulo(obj), "href": f"{rota}?id={obj.id}"}
    msgs = client.get(f"{API}/conversas/{cid}/mensagens", headers=marina).json()
    assert [m["registro"]["tipo"] for m in msgs] == [c[0] for c in casos]
    r = _enviar(client, marina, cid, "x", registro_tipo="empresa", registro_id=999999)
    assert r.status_code == 400 and r.json()["detail"] == "Registro não encontrado."


def test_registro_sem_permissao_ou_fora_do_escopo(client, demo, marina, lucas, so_meus):
    mar, luc = usuario(demo, "marina"), usuario(demo, "lucas")
    cid = _direta(client, marina, luc.id).json()["id"]
    alheia = demo.scalar(select(Oportunidade).where(Oportunidade.responsavel_id != mar.id))
    minha = demo.scalar(select(Oportunidade).where(Oportunidade.responsavel_id == mar.id))
    assert alheia is not None and minha is not None
    r = _enviar(client, marina, cid, "olha", registro_tipo="oportunidade", registro_id=alheia.id)
    assert r.status_code == 400 and r.json()["detail"] == "Registro não encontrado."
    r = _enviar(client, marina, cid, "a minha", registro_tipo="oportunidade", registro_id=minha.id)
    assert r.status_code == 201 and r.json()["registro"]["rotulo"] == minha.titulo
    # quem lê sem acesso ao registro não vê o rótulo (Lucas também é "só meus")
    if minha.responsavel_id != luc.id:
        msg = client.get(f"{API}/conversas/{cid}/mensagens", headers=lucas).json()[-1]
        assert msg["registro"]["rotulo"] == "Registro sem acesso" and msg["registro"]["id"] == minha.id


def test_registro_sem_permissao_do_recurso(client, demo, marina):
    """Perfil com chat mas sem ver propostas: vincular proposta → 400 Registro não encontrado."""
    from app.core.models import PerfilAcesso

    p = demo.scalar(select(PerfilAcesso).where(PerfilAcesso.nome == "Comercial"))
    p.permissoes = [x for x in p.permissoes if not x.startswith("comercial.propostas")]
    demo.commit()
    cid = _direta(client, marina, usuario(demo, "lucas").id).json()["id"]
    prop = _proposta(demo)
    r = _enviar(client, marina, cid, "x", registro_tipo="proposta", registro_id=prop.id)
    assert r.status_code == 400 and r.json()["detail"] == "Registro não encontrado."


def test_chat_livre_para_qualquer_logado(client, demo, financeiro, marina):
    """Parte 4 §1.7: o chat é módulo próprio — o Financeiro (sem comercial.comunicacoes) também conversa."""
    fin, mar = usuario(demo, "fin"), usuario(demo, "marina")
    r = _direta(client, financeiro, mar.id)
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    assert _enviar(client, financeiro, cid, "Bom dia, Marina").status_code == 201
    assert client.get(f"{API}/nao-lidas", headers=marina).json() == {"total": 1}
    assert [c["id"] for c in client.get(f"{API}/conversas", headers=financeiro).json()] == [cid]
    # continua só nas conversas de que participa: conversa de outros → 404
    outra = _direta(client, marina, usuario(demo, "lucas").id).json()["id"]
    assert client.get(f"{API}/conversas/{outra}/mensagens", headers=financeiro).status_code == 404
    assert fin.id


def test_chat_exige_login(client, demo):
    assert client.get(f"{API}/conversas").status_code == 401


def test_somente_leitura_conversa(client, demo, leitura, marina):
    """comercial.comunicacoes.ver basta para criar conversa e mandar mensagem (conversar não é editar registro)."""
    cid = _direta(client, leitura, usuario(demo, "marina").id)
    assert cid.status_code == 201, cid.text
    assert _enviar(client, leitura, cid.json()["id"], "oi").status_code == 201
    assert client.get(f"{API}/nao-lidas", headers=marina).json() == {"total": 1}


def test_participante_novo_nao_herda_nao_lidas(client, demo, marina, lucas):
    luc, fran = usuario(demo, "lucas"), usuario(demo, "francine")
    g = client.post(f"{API}/conversas", json={"tipo": "grupo", "nome": "G", "participantes_ids": [luc.id]},
                    headers=marina).json()
    for i in range(2):
        _enviar(client, marina, g["id"], f"m{i}")
    client.post(f"{API}/conversas/{g['id']}/participantes", json={"usuario_id": fran.id}, headers=lucas)
    demo.expire_all()
    p = demo.get(ChatParticipante, (g["id"], fran.id))
    assert p is not None and p.lida_ate_id is not None
