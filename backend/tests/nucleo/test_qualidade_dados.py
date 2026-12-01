"""Qualidade de dados (parte 4 §1.6): rotas /api/nucleo/qualidade/* — duplicidades, união genérica (empresa e
pessoa), manter separados, dados incompletos, vínculos a revisar e histórico das uniões."""

from datetime import date
from decimal import Decimal

from sqlalchemy import func, select

from app.core.models import Auditoria
from app.modules.comercial.models import Atividade, Comunicacao, Funil, Oportunidade, OportunidadeContato
from app.modules.financeiro.models import Titulo
from app.modules.nucleo import servico
from app.modules.nucleo.models import CampoPadraoConfig, DuplicidadeIgnorada, Empresa, Pessoa, UniaoCadastro
from tests.nucleo.test_busca_qualidade import _cenario

Q = "/nucleo/qualidade"


def _refs(db, empresa_id) -> int:
    return sum(db.scalar(select(func.count()).select_from(t).where(c == empresa_id)) or 0
               for t, c in servico.referencias_a_empresa())


def _duas_auroras(db, uid):
    fica = _cenario(db, uid, "Aurora Consultoria")
    sai = _cenario(db, uid, "Aurora Consultoria Ltda.")
    fica.documento, sai.documento = "11.222.333/0001-81", "11222333000181"
    sai.telefone, sai.tamanho, sai.papeis = "11 4000-0000", "50 funcionários", ["cliente", "fornecedor"]
    db.commit()
    return fica, sai


# ------------------------------------------------------------------------------------------------- duplicidades
def test_resumo_e_duplicidades(gestor, db):
    fica, sai = _duas_auroras(db, gestor.usuario.id)
    db.add_all([Pessoa(nome="Ana", email="ana@aurora.com", campos_custom={}),
                Pessoa(nome="Ana Souza", email="ANA@aurora.com", campos_custom={})])
    db.commit()
    r = gestor.get(f"{Q}/duplicidades")
    assert r.status_code == 200, r.text
    grupos = r.json()
    emp = next(g for g in grupos if g["tipo"] == "empresa")
    assert emp["motivo"] == "Mesmo CNPJ" and emp["ids"] == sorted([fica.id, sai.id])
    lado = next(x for x in emp["registros"] if x["id"] == fica.id)
    assert (lado["oportunidades"], lado["contatos"], lado["recebiveis"]) == (1, 1, 1)
    assert lado["contagens_texto"] == "1 oportunidade · 1 contato · 1 recebível"
    assert lado["campos"]["CNPJ/CPF"] == "11.222.333/0001-81"
    assert lado["href"] == f"/nucleo/cadastros?aba=empresas&id={fica.id}"
    pes = next(g for g in grupos if g["tipo"] == "pessoa")
    assert pes["motivo"] == "Mesmo e-mail" and len(pes["registros"]) == 2
    assert gestor.get(f"{Q}/duplicidades", params={"tipo": "pessoa"}).json() == [pes]
    resumo = gestor.get(f"{Q}/resumo").json()
    assert resumo["duplicidades"] == 2 and set(resumo) == {"duplicidades", "incompletos", "vinculos"}


def test_permissoes(gestor, leitura, comercial, db):
    fica, sai = _duas_auroras(db, gestor.usuario.id)
    for rota in ("resumo", "duplicidades", "incompletos", "vinculos", "unioes"):
        assert leitura.get(f"{Q}/{rota}").status_code == 403, rota
    corpo = {"tipo": "empresa", "principal_id": fica.id, "absorvido_id": sai.id}
    assert leitura.post(f"{Q}/unir", corpo).status_code == 403
    assert leitura.post(f"{Q}/manter-separados", {"tipo": "empresa", "a_id": fica.id, "b_id": sai.id}).status_code == 403
    assert gestor.get(f"{Q}/qualquer").status_code == 404


def test_manter_separados(gestor, db):
    fica, sai = _duas_auroras(db, gestor.usuario.id)
    r = gestor.post(f"{Q}/manter-separados", {"tipo": "empresa", "a_id": sai.id, "b_id": fica.id})
    assert r.status_code == 200, r.text
    assert db.scalar(select(DuplicidadeIgnorada)).a_id == min(fica.id, sai.id)
    assert gestor.get(f"{Q}/duplicidades", params={"tipo": "empresa"}).json() == []
    assert gestor.post(f"{Q}/manter-separados", {"tipo": "empresa", "a_id": fica.id, "b_id": sai.id}).status_code == 200
    assert db.scalar(select(func.count()).select_from(DuplicidadeIgnorada)) == 1  # idempotente
    assert db.query(Auditoria).filter_by(acao="cadastro.manter_separados").count() == 1
    r = gestor.post(f"{Q}/manter-separados", {"tipo": "empresa", "a_id": fica.id, "b_id": fica.id})
    assert r.status_code == 400 and "dois cadastros" in r.json()["detail"]
    assert gestor.post(f"{Q}/manter-separados", {"tipo": "empresa", "a_id": fica.id, "b_id": 9999}).status_code == 404
    assert gestor.post(f"{Q}/manter-separados", {"tipo": "produto", "a_id": 1, "b_id": 2}).status_code == 422


# ------------------------------------------------------------------------------------------------- união
def test_comparar(gestor, db):
    fica, sai = _duas_auroras(db, gestor.usuario.id)
    r = gestor.get(f"{Q}/comparar", params={"tipo": "empresa", "principal_id": fica.id, "absorvido_id": sai.id})
    assert r.status_code == 200, r.text
    campos = {c["campo"]: c for c in r.json()["campos"]}
    assert campos["telefone"]["completavel"] and campos["tamanho"]["absorvido"] == "50 funcionários"
    assert not campos["nome"]["completavel"]
    assert "não pode ser desfeita" in r.json()["aviso"]
    assert gestor.get(f"{Q}/comparar", params={"tipo": "empresa", "principal_id": fica.id,
                                               "absorvido_id": 9999}).status_code == 404


def test_unir_empresas_move_todos_os_vinculos(gestor, db):
    fica, sai = _duas_auroras(db, gestor.usuario.id)
    total_antes = _refs(db, fica.id) + _refs(db, sai.id)
    ids_fica, ids_sai = fica.id, sai.id
    r = gestor.post(f"{Q}/unir", {"tipo": "empresa", "principal_id": ids_fica, "absorvido_id": ids_sai,
                                  "completar_vazios": True})
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["resumo"] == {"pessoa.empresa_id": 1, "oportunidade.empresa_id": 1, "atividade.empresa_id": 1,
                               "comunicacao.empresa_id": 1, "proposta.empresa_id": 1, "titulo.empresa_id": 1,
                               "recorrencia.empresa_id": 1}
    assert corpo["uniao_id"] and "7 vínculo(s)" in corpo["mensagem"]
    db.expire_all()
    assert _refs(db, ids_sai) == 0 and _refs(db, ids_fica) == total_antes  # nenhum vínculo perdido
    fica, sai = db.get(Empresa, ids_fica), db.get(Empresa, ids_sai)
    assert sai.ativo is False and sai.unida_em_id == ids_fica
    assert fica.telefone == "11 4000-0000" and fica.tamanho == "50 funcionários"
    assert fica.papeis == ["cliente", "fornecedor"]
    # valores financeiros preservados: os títulos continuam com o mesmo saldo
    assert sorted(db.scalars(select(Titulo.saldo).where(Titulo.empresa_id == ids_fica))) == [Decimal("10.00")] * 2
    u = db.scalar(select(UniaoCadastro))
    assert u.absorvido_nome == "Aurora Consultoria Ltda." and u.resumo["movidos"]["titulo.empresa_id"] == 1
    aud = db.query(Auditoria).filter_by(acao="cadastro.unir", entidade_id=str(ids_fica)).one()
    assert aud.depois_json["vinculos_movidos"]["oportunidade.empresa_id"] == 1
    assert db.query(Auditoria).filter_by(acao="cadastro.unido", entidade_id=str(ids_sai)).count() == 1

    # absorvida some das listas e buscas; aberta por id mostra onde foi unida
    nomes = [e["nome"] for e in gestor.get("/nucleo/empresas", params={"situacao": "todos"}).json()["itens"]]
    assert "Aurora Consultoria Ltda." not in nomes and "Aurora Consultoria" in nomes
    busca = gestor.get("/nucleo/busca", params={"q": "aurora"}).json()["grupos"]
    assert [i["titulo"] for i in busca[0]["itens"]] == ["Aurora Consultoria"]
    det = gestor.get(f"/nucleo/empresas/{ids_sai}").json()
    assert det["unida_em_id"] == ids_fica and det["unida_em_nome"] == "Aurora Consultoria"

    # histórico
    h = gestor.get(f"{Q}/unioes").json()
    assert h[0]["principal_nome"] == "Aurora Consultoria" and h[0]["total_movidos"] == 7
    assert h[0]["resumo"]["titulo.empresa_id"] == 1 and h[0]["usuario_nome"]

    # unir de novo: o absorvido já foi unido
    r = gestor.post(f"{Q}/unir", {"tipo": "empresa", "principal_id": ids_fica, "absorvido_id": ids_sai})
    assert r.status_code == 400 and "já foi unido" in r.json()["detail"]


def test_unir_sem_completar(gestor, db):
    fica, sai = _duas_auroras(db, gestor.usuario.id)
    r = gestor.post(f"{Q}/unir", {"tipo": "empresa", "principal_id": fica.id, "absorvido_id": sai.id,
                                  "completar_vazios": False})
    assert r.status_code == 200
    db.expire_all()
    assert db.get(Empresa, fica.id).telefone is None


def test_unir_validacoes(gestor, db):
    fica, sai = _duas_auroras(db, gestor.usuario.id)
    r = gestor.post(f"{Q}/unir", {"tipo": "empresa", "principal_id": fica.id, "absorvido_id": fica.id})
    assert r.status_code == 400 and "diferentes" in r.json()["detail"]
    r = gestor.post(f"{Q}/unir", {"tipo": "empresa", "principal_id": fica.id, "absorvido_id": sai.id,
                                  "completar": ["nome"]})
    assert r.status_code == 400 and "Só dá para completar" in r.json()["detail"]
    assert gestor.post(f"{Q}/unir", {"tipo": "empresa", "principal_id": fica.id, "absorvido_id": 999}).status_code == 404
    assert gestor.post(f"{Q}/unir", {"tipo": "empresa", "principal_id": fica.id}).status_code == 422
    assert db.scalar(select(func.count()).select_from(UniaoCadastro)) == 0


def test_unir_pessoas_trata_chave_unica(gestor, db):
    fica = _cenario(db, gestor.usuario.id, "Aurora Consultoria")
    op = db.scalar(select(Oportunidade).where(Oportunidade.empresa_id == fica.id))
    p1 = Pessoa(nome="Ana", email="ana@aurora.com", empresa_id=fica.id, campos_custom={},
                emails=[{"email": "ana@aurora.com", "tipo": "comercial", "principal": True}])
    p2 = Pessoa(nome="Ana Souza", email="ana.souza@gmail.com", telefone="11 98888-7777", campos_custom={"x": 1},
                emails=[{"email": "ana.souza@gmail.com", "tipo": "pessoal", "principal": True}])
    db.add_all([p1, p2])
    db.flush()
    op.contato_id = p2.id
    db.add_all([OportunidadeContato(oportunidade_id=op.id, pessoa_id=p1.id),
                OportunidadeContato(oportunidade_id=op.id, pessoa_id=p2.id)])  # colide ao unir
    at = Atividade(assunto="Reunião", tipo="tarefa", responsavel_id=gestor.usuario.id, prazo=date(2026, 12, 2),
                   participantes_ids=[p1.id, p2.id])
    db.add(at)
    db.commit()
    ids = (p1.id, p2.id, op.id, at.id)
    r = gestor.post(f"{Q}/unir", {"tipo": "pessoa", "principal_id": ids[0], "absorvido_id": ids[1]})
    assert r.status_code == 200, r.text
    assert r.json()["resumo"] == {"oportunidade.contato_id": 1, "atividade.participantes_ids": 1}
    assert r.json()["uniao"]["detalhes"]["descartados"] == {"oportunidade_contato.pessoa_id": 1}
    db.expire_all()
    assert db.get(Oportunidade, ids[2]).contato_id == ids[0]
    assert db.scalars(select(OportunidadeContato.pessoa_id).where(
        OportunidadeContato.oportunidade_id == ids[2])).all() == [ids[0]]
    assert db.get(Atividade, ids[3]).participantes_ids == [ids[0]]
    p1, p2 = db.get(Pessoa, ids[0]), db.get(Pessoa, ids[1])
    assert p2.ativo is False and p2.unida_em_id == ids[0]
    assert p1.telefone == "11 98888-7777" and p1.campos_custom == {"x": 1}
    assert [e["email"] for e in p1.emails] == ["ana@aurora.com", "ana.souza@gmail.com"]
    nomes = [p["nome"] for p in gestor.get("/nucleo/pessoas", params={"situacao": "todos"}).json()["itens"]]
    assert "Ana Souza" not in nomes
    assert gestor.get(f"/nucleo/pessoas/{ids[1]}").json()["unida_em_nome"] == "Ana"


# ------------------------------------------------------------------------------------------------- incompletos e vínculos
def test_incompletos(gestor, db):
    vertice = Empresa(nome="Vértice Serviços", documento="11.222.333/0001-81", campos_custom={})
    vertice.papeis = ["cliente"]
    db.add_all([vertice, Pessoa(nome="Rafael Lima", canal_preferido="email", campos_custom={})])
    db.flush()
    db.add(Titulo(direcao="receber", empresa_id=vertice.id, descricao="Parcela", vencimento=date(2026, 12, 20),
                  valor_original=Decimal("10"), saldo=Decimal("10"), responsavel_id=gestor.usuario.id,
                  status="aberto"))
    db.add(CampoPadraoConfig(objeto="pessoa", campo="cargo", obrigatorio=True, visivel=True, ordem=0))
    db.commit()
    r = gestor.get(f"{Q}/incompletos")
    assert r.status_code == 200, r.text
    linhas = {(x["nome"], x["falta"]): x for x in r.json()}
    v = linhas[("Vértice Serviços", "Contato financeiro ausente")]
    assert v["impacto"] == "Preencher antes de preparar uma cobrança por e-mail." and v["tipo"] == "empresa"
    assert v["href"] == f"/nucleo/cadastros?aba=empresas&id={vertice.id}"
    assert ("Rafael Lima", "E-mail do contato ausente") in linhas
    assert ("Rafael Lima", "Campo obrigatório vazio: Cargo") in linhas
    assert gestor.get(f"{Q}/resumo").json()["incompletos"] == 2

    # contato com e-mail financeiro resolve a pendência da empresa
    db.add(Pessoa(nome="Contas", empresa_id=vertice.id, campos_custom={}, email="contas@vertice.com",
                  emails=[{"email": "contas@vertice.com", "tipo": "financeiro", "principal": True}]))
    db.commit()
    faltas = {(x["nome"], x["falta"]) for x in gestor.get(f"{Q}/incompletos").json()}
    assert ("Vértice Serviços", "Contato financeiro ausente") not in faltas


def test_vinculos_a_revisar(gestor, db):
    aurora = _cenario(db, gestor.usuario.id, "Aurora Consultoria")
    horizonte = Empresa(nome="Horizonte Gestão", campos_custom={})
    db.add(horizonte)
    db.flush()
    op = db.scalar(select(Oportunidade).where(Oportunidade.empresa_id == aurora.id))
    com = Comunicacao(canal="reuniao", titulo="Reunião Horizonte", conteudo="x", empresa_id=horizonte.id,
                      oportunidade_id=op.id)
    paula = Pessoa(nome="Paula", empresa_id=horizonte.id, campos_custom={})
    db.add_all([com, paula])
    db.flush()
    db.add(OportunidadeContato(oportunidade_id=op.id, pessoa_id=paula.id))
    db.commit()
    r = gestor.get(f"{Q}/vinculos")
    assert r.status_code == 200, r.text
    itens = {x["tipo"]: x for x in r.json()}
    c = itens["comunicacao"]
    assert c["titulo"] == "Reunião Horizonte" and c["abrir_href"] == f"/comercial/comunicacoes?id={com.id}"
    assert c["texto"] == ("A comunicação é de **Horizonte Gestão**, mas está vinculada ao negócio de "
                          "**Aurora Consultoria**.")
    assert itens["contato_oportunidade"]["abrir_href"] == f"/comercial/oportunidades?id={op.id}"
    assert gestor.get(f"{Q}/resumo").json()["vinculos"] == 2


def test_unioes_vazio(gestor, db):
    assert gestor.get(f"{Q}/unioes").json() == []


def test_funil_existe_para_cenario(db, gestor):
    _cenario(db, gestor.usuario.id)
    assert db.scalar(select(Funil)) is not None
