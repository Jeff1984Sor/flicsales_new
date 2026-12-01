"""Qualidade de dados (parte 4 §1.6): regras puras de app.domain.qualidade."""

import pytest
from sqlalchemy import Column, ForeignKey, Integer, MetaData, String, Table, UniqueConstraint

from app.core.db import Base
from app.domain import RegraViolada
from app.domain import qualidade as q


def test_normalizacoes():
    assert q.nome_comparavel("Aurora Consultoria Ltda.") == "aurora consultoria"
    assert q.nome_comparavel("AURÓRA  Consultoria - ME") == "aurora consultoria"
    assert q.nome_comparavel("Vértice S.A.") == "vertice"
    assert q.nome_comparavel("Beta EIRELI") == "beta"
    assert q.email_comparavel("  Ana@Aurora.COM ") == "ana@aurora.com"
    assert q.email_comparavel("sem-arroba") is None
    assert q.telefone_comparavel("+55 (11) 98888-7777") == "11988887777"
    assert q.telefone_comparavel("(11) 98888-7777") == "11988887777"
    assert q.telefone_comparavel("8888-7777") is None  # sem DDD não compara


def test_pares_empresas():
    pares = q.pares_empresas([
        q.EmpresaQ(1, "Aurora Consultoria", "00.000.000/0001-00"),
        q.EmpresaQ(2, "Aurora Consultoria Ltda.", "00000000000100"),
        q.EmpresaQ(3, "Nuvem Digital"),
        q.EmpresaQ(4, "Nuvem Digitall"),
        q.EmpresaQ(5, "Horizonte"),
        q.EmpresaQ(6, "Beta", "123.456.789-09"),
        q.EmpresaQ(7, "Gama", "12345678909"),
    ])
    por_par = {(p.a, p.b): p.motivo for p in pares}
    assert por_par[(1, 2)] == "Mesmo CNPJ"  # o documento é o motivo mais forte (também tem mesmo nome)
    assert por_par[(3, 4)] == "Nome parecido"
    assert por_par[(6, 7)] == "Mesmo CPF"
    assert all(5 not in (p.a, p.b) for p in pares)


def test_pares_pessoas():
    pares = q.pares_pessoas([
        q.PessoaQ(1, "Ana", emails=("ana@aurora.com",)),
        q.PessoaQ(2, "Ana Souza", emails=("ANA@aurora.com",), telefones=("11 98888-7777",)),
        q.PessoaQ(3, "A. Souza", telefones=("+55 11 98888-7777",)),
        q.PessoaQ(4, "Bia", emails=("bia@x.com",)),
    ])
    assert {(p.a, p.b): p.motivo for p in pares} == {(1, 2): "Mesmo e-mail", (2, 3): "Mesmo telefone"}


def test_agrupar_e_manter_separados():
    pares = [q.Par(1, 2, "Mesmo CNPJ", 1.0), q.Par(2, 3, "Nome parecido", 0.9), q.Par(5, 6, "Mesmo nome", 0.99)]
    grupos = q.agrupar("empresa", pares)
    assert [(g.ids, g.motivo) for g in grupos] == [((1, 2, 3), "Mesmo CNPJ"), ((5, 6), "Mesmo nome")]
    grupos = q.agrupar("empresa", pares, ignorados=[(2, 1), (6, 5)])
    assert [(g.ids, g.motivo) for g in grupos] == [((2, 3), "Nome parecido")]


def test_texto_contagens():
    assert q.texto_contagens([(2, "oportunidade", "oportunidades"), (1, "contato", "contatos"),
                              (0, "recebível", "recebíveis")]) == "2 oportunidades · 1 contato · 0 recebíveis"


def test_referencias_pelo_metadata():
    md = MetaData()
    Table("cad", md, Column("id", Integer, primary_key=True), Column("unida_em_id", ForeignKey("cad.id")))
    Table("vinculo", md, Column("id", Integer, primary_key=True), Column("cad_id", ForeignKey("cad.id")))
    Table("assoc", md, Column("op_id", Integer, primary_key=True), Column("cad_id", ForeignKey("cad.id"),
                                                                           primary_key=True))
    Table("unico", md, Column("id", Integer, primary_key=True), Column("cad_id", ForeignKey("cad.id")),
          Column("x", String), UniqueConstraint("cad_id", "x"))
    refs = {r.chave: r.unicas for r in q.referencias(md, "cad")}
    assert refs == {"vinculo.cad_id": (), "assoc.cad_id": (("op_id",),), "unico.cad_id": (("x",),)}
    # o metadata real: toda FK para empresa/pessoa entra (sem unida_em_id)
    reais = {r.chave for r in q.referencias(Base.metadata, "pessoa")}
    assert {"oportunidade.contato_id", "oportunidade_contato.pessoa_id"} <= reais
    assert "pessoa.unida_em_id" not in reais
    assert {"titulo.empresa_id", "pessoa.empresa_id"} <= {r.chave for r in q.referencias(Base.metadata, "empresa")}


def test_colide():
    unicas = (("oportunidade_id",),)
    assert q.colide({"oportunidade_id": 5}, unicas, [{"oportunidade_id": 5}])
    assert not q.colide({"oportunidade_id": 6}, unicas, [{"oportunidade_id": 5}])
    assert q.colide({}, ((),), [{}])  # a coluna sozinha é única e o principal já tem
    assert not q.colide({"x": None}, (("x",),), [{"x": None}])  # NULL não colide


def test_validar_uniao():
    p, a = q.CadastroRef(1, "Aurora"), q.CadastroRef(2, "Aurora Ltda")
    q.validar_uniao("empresa", p, a)
    with pytest.raises(RegraViolada, match="diferentes"):
        q.validar_uniao("empresa", p, p)
    with pytest.raises(RegraViolada, match="já foi unido"):
        q.validar_uniao("empresa", q.CadastroRef(1, "Aurora", unida_em_id=9), a)
    with pytest.raises(RegraViolada, match="já foi unido"):
        q.validar_uniao("empresa", p, q.CadastroRef(2, "x", unida_em_id=1))
    with pytest.raises(RegraViolada, match="inativo"):
        q.validar_uniao("empresa", q.CadastroRef(1, "Aurora", ativo=False), a)
    with pytest.raises(RegraViolada, match="Tipo inválido"):
        q.validar_uniao("produto", p, a)


def test_completar():
    principal = {"nome": "Aurora", "documento": None, "telefone": "11 4000", "cep": None, "cidade": None}
    absorvido = {"nome": "Aurora Ltda", "documento": "11.222.333/0001-81", "telefone": "11 5000",
                 "cep": "01000-000", "cidade": "São Paulo", "uf": "SP"}
    assert q.campos_completaveis("empresa", principal, absorvido) == ["documento", "cep", "cidade", "uf"]
    tudo = q.completar("empresa", principal, absorvido)
    assert tudo["documento"] == "11.222.333/0001-81" and tudo["uf"] == "SP" and "telefone" not in tudo
    assert "nome" not in tudo  # o nome do principal fica
    assert q.completar("empresa", principal, absorvido, ["documento"]) == {"documento": "11.222.333/0001-81"}
    assert q.completar("empresa", principal, absorvido, []) == {}
    with pytest.raises(RegraViolada, match="Só dá para completar"):
        q.completar("empresa", principal, absorvido, ["telefone"])


def test_unir_contatos_e_lista_de_ids():
    p = [{"email": "ana@a.com", "tipo": "comercial", "principal": True}]
    a = [{"email": "ANA@a.com", "principal": True}, {"email": "fin@a.com", "tipo": "financeiro", "principal": False}]
    assert q.unir_contatos(p, a, "email") == [*p, {"email": "fin@a.com", "tipo": "financeiro", "principal": False}]
    assert q.unir_contatos([], [{"numero": "11 9", "principal": True}], "numero")[0]["principal"] is True
    assert q.trocar_id_na_lista([3, 7, 9], 7, 3) == [3, 9]
    assert q.trocar_id_na_lista(None, 1, 2) == []
    assert q.resumo_uniao({"titulo.empresa_id": 2}, {"oportunidade_contato.pessoa_id": 1}) == \
        "titulo.empresa_id: 2, oportunidade_contato.pessoa_id: 1 já no principal"
    assert q.resumo_uniao({}, {}) == "nenhum vínculo"


def test_pendencias():
    e = q.EmpresaInc(1, "Vértice", cliente=True, documento=None, tem_email_financeiro=False, recebivel_aberto=True)
    faltas = [p.falta for p in q.pendencias_empresa(e)]
    assert faltas == ["Contato financeiro ausente", "CNPJ/CPF ausente"]
    assert q.pendencias_empresa(q.EmpresaInc(2, "Ok", cliente=True, documento="1", tem_email_financeiro=True,
                                             recebivel_aberto=True)) == []
    pes = q.pendencias_pessoa(q.PessoaInc(3, "Rafael", canal_preferido="email"))
    assert pes[0].falta == "E-mail do contato ausente"
    assert pes[0].impacto == "O canal preferido é e-mail, mas o endereço não foi informado."
    assert q.pendencias_pessoa(q.PessoaInc(4, "Bia", canal_preferido="whatsapp"))[0].falta == \
        "Telefone do contato ausente"
    vazios = q.obrigatorios_vazios([("site", "Site", ()), ("email", "E-mail", ("emails",))],
                                   {"site": "", "email": None, "emails": [{"email": "x@y"}]})
    assert vazios == ("Site",)
    assert q.contar_cadastros([*q.pendencias_empresa(e), *pes]) == 2


def test_divergencias():
    itens = [
        q.VinculoQ("comunicacao", 1, "Reunião Horizonte", 10, "Horizonte Gestão", 5, "Projeto", 20,
                   "Aurora Consultoria"),
        q.VinculoQ("atividade", 2, "Ligar", 20, "Aurora Consultoria", 5, "Projeto", 20, "Aurora Consultoria"),
        q.VinculoQ("contato_oportunidade", 3, "Paula", 10, "Horizonte", 5, "Projeto", 20, "Aurora"),
        q.VinculoQ("contato_oportunidade", 3, "Paula", 10, "Horizonte", 5, "Projeto", 20, "Aurora"),  # repetido
        q.VinculoQ("atividade", 4, "Sem empresa", None, None, 5, "Projeto", 20, "Aurora"),
    ]
    d = q.divergencias(itens)
    assert [(x.tipo, x.id) for x in d] == [("comunicacao", 1), ("contato_oportunidade", 3)]
    assert d[0].texto == ("A comunicação é de **Horizonte Gestão**, mas está vinculada ao negócio de "
                          "**Aurora Consultoria**.")
    assert "Paula é contato de **Horizonte**" in d[1].texto
