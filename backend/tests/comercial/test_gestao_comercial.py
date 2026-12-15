"""API da Gestão comercial: painel, escopo por equipe, próxima ação e metas do mês. "Hoje" fixo em 07/11/2026."""

from datetime import UTC, date, datetime, time
from decimal import Decimal as D
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.core.models import Auditoria, Equipe, EquipeUsuario
from app.modules.comercial import servico as sv
from app.modules.comercial.models import Atividade, Etapa, Funil, Meta, Oportunidade, OportunidadeEvento
from app.modules.nucleo.models import Empresa
from tests.conftest import auth, criar_usuario, entrar

HOJE = date(2026, 11, 7)
URL = "/api/comercial/gestao"
NOV = {"inicio": date(2026, 11, 1), "fim": date(2026, 11, 30)}


def _op(c, titulo, resp, valor, etapa=None, **kw):
    kw = {"valor_contrato": D(valor), "valor_unico": D(valor), "previsao_fechamento": date(2026, 11, 20),
          "entrou_etapa_em": date(2026, 11, 5), "funil_id": c.funil.id, **kw}
    o = Oportunidade(titulo=titulo, responsavel_id=resp.id, etapa_id=(etapa or c.proposta).id, empresa_id=c.empresa.id,
                     campos_custom={}, **kw)
    c.db.add(o)
    c.db.flush()
    return o


def _meta(c, nome, alvo, **kw):
    m = Meta(**{"nome": nome, "alvo": D(alvo), "indicador": "receita_unica_ganha", "responsavel_tipo": "pessoa",
                **NOV, **kw})
    c.db.add(m)
    c.db.flush()
    return m


@pytest.fixture
def c(db, client, monkeypatch):
    """Lia (Gestor comercial) lidera Ana e Bruno. Caio (Comercial) é de outra equipe, da qual Lia só participa."""
    monkeypatch.setattr(sv, "hoje", lambda: HOJE)
    c = SimpleNamespace(db=db, client=client)
    for nome, perfil in (("gil", "Gestor"), ("lia", "Gestor comercial"), ("ana", "Comercial"), ("bruno", "Comercial"),
                         ("caio", "Comercial"), ("fin", "Financeiro"), ("leitor", "Somente leitura")):
        u = criar_usuario(db, perfil, email=f"{nome}@exemplo.com", login=nome)
        u.nome = nome.capitalize()
        setattr(c, nome, u)
    c.equipe = Equipe(nome="Time Lia", lider_id=c.lia.id)
    c.outra = Equipe(nome="Time Caio", lider_id=c.caio.id)
    c.funil, c.funil2 = Funil(nome="Vendas"), Funil(nome="Expansão")
    c.empresa = Empresa(nome="Aurora", campos_custom={})
    db.add_all([c.equipe, c.outra, c.funil, c.funil2, c.empresa])
    db.flush()
    db.add_all([EquipeUsuario(equipe_id=c.equipe.id, usuario_id=c.ana.id),
                EquipeUsuario(equipe_id=c.equipe.id, usuario_id=c.bruno.id),
                EquipeUsuario(equipe_id=c.outra.id, usuario_id=c.caio.id),
                EquipeUsuario(equipe_id=c.outra.id, usuario_id=c.lia.id)])
    c.entrada = Etapa(funil_id=c.funil.id, nome="Entrada", ordem=1, probabilidade=10, limite_dias=2)
    c.proposta = Etapa(funil_id=c.funil.id, nome="Proposta", ordem=2, probabilidade=50, limite_dias=10)
    c.proposta2 = Etapa(funil_id=c.funil2.id, nome="Proposta", ordem=1, probabilidade=20)
    db.add_all([c.entrada, c.proposta, c.proposta2])
    db.flush()
    c.op_ana = _op(c, "Negócio Ana", c.ana, "18000")
    c.op_bruno = _op(c, "Negócio Bruno", c.bruno, "9600", c.entrada, valor_unico=D("0"),
                     valor_recorrente_mensal=D("800"), vigencia_meses=12)
    c.op_caio = _op(c, "Negócio Caio", c.caio, "10000", c.proposta2, funil_id=c.funil2.id)
    _op(c, "Sem data", c.ana, "5000", previsao_fechamento=None)
    _op(c, "Outro mês", c.ana, "7000", previsao_fechamento=date(2026, 12, 1))
    # ganha: vale o valor fechado (valor_unico), não o contrato
    _op(c, "Ganha Ana", c.ana, "0", resultado="ganha", ganha_em=date(2026, 11, 3), valor_unico=D("20000"),
        valor_contrato=D("99999"))
    _op(c, "Ganha Ana outubro", c.ana, "1000", resultado="ganha", ganha_em=date(2026, 10, 31))
    _op(c, "Perdida Ana", c.ana, "8000", resultado="perdida", perdida_em=date(2026, 11, 5), motivo_perda="Adiado")
    c.at_ana = Atividade(assunto="Reunião de escopo", tipo="reuniao", responsavel_id=c.ana.id, prazo=date(2026, 11, 5),
                         hora_inicio=time(15), hora_fim=time(16), oportunidade_id=c.op_ana.id, objetivo="Fechar escopo",
                         participantes_ids=[])
    db.add(c.at_ana)
    c.m_ana = _meta(c, "Nov Ana", "50000", responsavel_id=c.ana.id, funil_id=c.funil.id)
    c.m_bruno = _meta(c, "Nov Bruno", "30000", responsavel_id=c.bruno.id, funil_id=c.funil.id)
    c.m_caio = _meta(c, "Nov Caio", "7000", responsavel_id=c.caio.id)
    c.m_equipe = _meta(c, "Nov Time Lia", "80000", responsavel_tipo="equipe", equipe_id=c.equipe.id)
    c.m_outra = _meta(c, "Nov Time Caio", "7000", responsavel_tipo="equipe", equipe_id=c.outra.id)
    _meta(c, "MRR Ana", "999", responsavel_id=c.ana.id, indicador="mrr_novo")
    _meta(c, "Trimestre Ana", "999", responsavel_id=c.ana.id, inicio=date(2026, 10, 1), fim=date(2026, 12, 31))
    db.commit()
    c.cab = lambda u: auth(entrar(client, u.login).json()["access_token"])
    return c


def _get(c, quem, **params):
    r = c.client.get(URL, headers=c.cab(quem), params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _acao(c, quem, op, **kw):
    corpo = {"assunto": "Ligar para o decisor", "responsavel_id": c.ana.id, "prazo": "2026-11-09", **kw}
    return c.client.post(f"{URL}/oportunidades/{op if isinstance(op, int) else op.id}/acao", headers=c.cab(quem),
                         json=corpo)


def _auditoria(c, acao):
    c.db.expire_all()
    return list(c.db.scalars(select(Auditoria).where(Auditoria.acao == acao).order_by(Auditoria.id)))


# ------------------------------------------------------------------------------------------------ painel
def test_numeros_do_gestor_comercial_so_da_equipe_que_lidera(c):
    d = _get(c, c.lia)
    assert (d["mes"], d["hoje"]) == ("2026-11", "2026-11-07")
    assert (d["meta"], d["ganho"], d["ganhas_qtd"], d["falta"]) == ("80000.00", "20000.00", 1, "60000.00")
    assert (d["ponderado"], d["previsao"], d["descoberto"]) == ("9960.00", "29960.00", "50040.00")
    assert (d["realizado_pct"], d["previsto_pct"]) == (25, 37)
    assert (d["abertas_qtd"], d["abertas_valor"], d["sem_previsao_qtd"]) == (2, "27600.00", 1)
    assert "R$ 50.040,00" in d["leitura"]["titulo"]
    assert [p["nome"] for p in d["responsaveis"]] == ["Ana", "Bruno", "Lia"]
    ana, bruno = d["equipe"]
    assert (ana["nome"], ana["ganho"], ana["meta"], ana["atingimento_pct"], ana["carteira"], ana["atencao_qtd"],
            ana["ganhas_qtd"], ana["encerradas_qtd"], ana["conversao_pct"]) == (
        "Ana", "20000.00", "50000.00", 40, "18000.00", 1, 1, 2, 50)
    assert bruno["conversao_pct"] is None and bruno["atingimento_pct"] == 0
    assert {m["id"] for m in d["metas"]} == {c.m_ana.id, c.m_bruno.id}  # a da equipe não soma em dobro
    assert d["pode"] == {"acao": True, "metas": True}
    assert "Caio" not in str(d)


def test_negocios_alertas_e_plano(c):
    c.db.add_all([
        Atividade(assunto="Feita no mês", tipo="tarefa", responsavel_id=c.ana.id, prazo=date(2026, 11, 2),
                  oportunidade_id=c.op_ana.id, status="concluida", concluida_em=datetime(2026, 11, 2, 12, tzinfo=UTC)),
        # 01:00 UTC de 01/11 ainda é 31/10 em São Paulo
        Atividade(assunto="Feita em outubro", tipo="tarefa", responsavel_id=c.ana.id, prazo=date(2026, 10, 2),
                  oportunidade_id=c.op_ana.id, status="concluida", concluida_em=datetime(2026, 11, 1, 1, tzinfo=UTC))])
    c.db.commit()
    d = _get(c, c.lia)
    primeiro, segundo = d["negocios"]
    assert (primeiro["id"], primeiro["valor"], primeiro["ponderado"], primeiro["probabilidade"]) == (
        c.op_bruno.id, "9600.00", "960.00", 10)
    assert [a["tipo"] for a in primeiro["alertas"]] == ["sem_proxima_acao"] and primeiro["atividade"] is None
    assert segundo["alertas"][0]["tipo"] == "acao_atrasada" and segundo["empresa_nome"] == "Aurora"
    assert segundo["atividade"] == {"id": c.at_ana.id, "assunto": "Reunião de escopo", "responsavel_id": c.ana.id,
                                    "prazo": "2026-11-05", "objetivo": "Fechar escopo"}
    assert [(p["assunto"], p["situacao"]) for p in d["plano"]] == [("Reunião de escopo", "atrasada"),
                                                                  ("Feita no mês", "concluida")]


def test_gestor_ve_a_organizacao_e_funis_nao_se_misturam(c):
    d = _get(c, c.gil)
    assert d["meta"] == "87000.00" and d["abertas_valor"] == "37600.00"
    assert [p["nome"] for p in d["equipe"]] == ["Ana", "Bruno", "Caio"]
    propostas = [(f["funil_nome"], f["quantidade"], f["valor"]) for f in d["funil"] if f["etapa"] == "Proposta"]
    assert propostas == [("Expansão", 1, "10000.00"), ("Vendas", 1, "18000.00")]
    assert [f["etapa"] for f in d["funil"]] == ["Proposta", "Entrada", "Proposta"]


def test_filtros_responsavel_funil_e_mes(c):
    d = _get(c, c.gil, responsavel_id=c.bruno.id)
    assert (d["meta"], d["ganho"], d["abertas_qtd"]) == ("30000.00", "0.00", 1)
    d = _get(c, c.gil, funil_id=c.funil2.id)
    assert (d["meta"], d["falta"], d["descoberto"], d["realizado_pct"], d["abertas_qtd"]) == (None, None, None, None, 1)
    assert d["leitura"]["titulo"].startswith("Defina uma meta")
    d = _get(c, c.gil, mes="2027-03")
    assert d["negocios"] == [] and d["ponderado"] == "0.00" and all(f["pct"] is None for f in d["funil"])


def test_sem_meta_de_pessoa_usa_so_a_da_equipe_que_lidera(c):
    for m in (c.m_ana, c.m_bruno, c.m_caio):
        c.db.delete(m)
    c.db.commit()
    d = _get(c, c.lia)
    assert d["meta"] == "80000.00" and [m["responsavel_nome"] for m in d["metas"]] == ["Time Lia"]


def test_parametros_invalidos(c):
    cab = c.cab(c.lia)
    r = c.client.get(URL, headers=cab, params={"mes": "2026-13"})
    assert r.status_code == 400 and "AAAA-MM" in r.json()["detail"]
    for params in ({"responsavel_id": c.caio.id}, {"responsavel_id": 9999}, {"funil_id": 9999}):
        assert c.client.get(URL, headers=cab, params=params).status_code == 404


def test_quem_nao_lidera_ve_so_a_si(c):
    c.equipe.ativo = False
    c.db.commit()
    d = _get(c, c.lia)
    assert [p["nome"] for p in d["responsaveis"]] == ["Lia"] and d["negocios"] == [] and d["meta"] is None


@pytest.mark.parametrize("login", ["ana", "leitor", "fin"])
def test_perfis_sem_acesso(c, login):
    u = getattr(c, login)
    assert c.client.get(URL, headers=c.cab(u)).status_code == 403
    assert _acao(c, u, c.op_ana).status_code == 403
    assert c.client.put(f"{URL}/metas", headers=c.cab(u), json={"metas": [{"id": c.m_ana.id, "alvo": "1"}]}
                        ).status_code == 403


# ------------------------------------------------------------------------------------------------ próxima ação
def test_acao_cria_e_depois_atualiza_sem_duplicar(c):
    r = _acao(c, c.lia, c.op_bruno, responsavel_id=c.bruno.id, orientacao="Confirmar orçamento")
    assert r.status_code == 200 and r.json()["criada"] is True, r.text
    aid = r.json()["atividade_id"]
    r = _acao(c, c.lia, c.op_bruno, assunto="Enviar resumo", prazo="2026-11-10")
    assert r.json() == {"atividade_id": aid, "criada": False}
    c.db.expire_all()
    ats = list(c.db.scalars(select(Atividade).where(Atividade.oportunidade_id == c.op_bruno.id)))
    assert len(ats) == 1
    a, op = ats[0], c.db.get(Oportunidade, c.op_bruno.id)
    assert (a.tipo, a.assunto, a.responsavel_id, a.prazo, a.empresa_id) == (
        "tarefa", "Enviar resumo", c.ana.id, date(2026, 11, 10), c.empresa.id)
    assert a.objetivo == "Confirmar orçamento"  # orientação não enviada: não apaga
    assert (op.proxima_acao, op.proxima_acao_prazo) == ("Enviar resumo", date(2026, 11, 10))
    assert (op.responsavel_id, op.valor_contrato, op.previsao_fechamento) == (
        c.bruno.id, D("9600.00"), date(2026, 11, 20))
    tipos = list(c.db.scalars(select(OportunidadeEvento.tipo).where(
        OportunidadeEvento.oportunidade_id == op.id).order_by(OportunidadeEvento.id)))
    assert tipos == ["atividade", "proxima_acao", "proxima_acao"]
    assert len(_auditoria(c, "atividade.criar")) == 1
    at = _auditoria(c, "atividade.atualizar")[-1]
    assert (at.antes_json["assunto"], at.depois_json["assunto"]) == ("Ligar para o decisor", "Enviar resumo")
    aud_op = _auditoria(c, "oportunidade.atualizar")[-1]
    assert aud_op.usuario_id == c.lia.id and aud_op.antes_json["proxima_acao"] == "Ligar para o decisor"
    negocio = next(n for n in _get(c, c.lia)["negocios"] if n["id"] == op.id)
    assert "sem_proxima_acao" not in [x["tipo"] for x in negocio["alertas"]]


def test_acao_em_reuniao_muda_a_data_e_preserva_o_horario(c):
    r = _acao(c, c.lia, c.op_ana, orientacao="")
    assert r.json() == {"atividade_id": c.at_ana.id, "criada": False}
    c.db.expire_all()
    a = c.db.get(Atividade, c.at_ana.id)
    assert (a.tipo, a.prazo, a.hora_inicio, a.hora_fim, a.objetivo) == (
        "reuniao", date(2026, 11, 9), time(15), time(16), None)


def test_acao_atualiza_a_pendente_mais_proxima(c):
    depois = Atividade(assunto="Depois", tipo="tarefa", responsavel_id=c.ana.id, prazo=date(2026, 11, 25),
                       oportunidade_id=c.op_ana.id)
    c.db.add(depois)
    c.db.commit()
    assert _acao(c, c.lia, c.op_ana).json()["atividade_id"] == c.at_ana.id
    c.db.expire_all()
    assert c.db.get(Atividade, depois.id).assunto == "Depois"


def test_atividade_de_fora_da_equipe_nao_e_mostrada_nem_alterada(c):
    alheia = Atividade(assunto="Segredo do Caio", tipo="tarefa", responsavel_id=c.caio.id, prazo=date(2026, 11, 8),
                       oportunidade_id=c.op_bruno.id)
    c.db.add(alheia)
    c.db.commit()
    d = _get(c, c.lia)
    n = next(n for n in d["negocios"] if n["id"] == c.op_bruno.id)
    assert n["alertas"] == [] and n["atividade"] is None and "Segredo" not in str(d)
    assert _acao(c, c.lia, c.op_bruno).json()["criada"] is True
    c.db.expire_all()
    assert c.db.get(Atividade, alheia.id).assunto == "Segredo do Caio"


def test_acao_recusas(c):
    r = _acao(c, c.lia, c.op_ana, prazo="2026-11-06")
    assert r.status_code == 400 and "a partir de hoje" in r.json()["detail"]
    assert _acao(c, c.lia, c.op_ana, prazo="2026-11-07").status_code == 200  # hoje vale
    assert _acao(c, c.lia, c.op_ana, assunto="   ").status_code == 400
    assert _acao(c, c.lia, c.op_ana, assunto="x" * 181).status_code == 422
    assert _acao(c, c.lia, c.op_caio).status_code == 404
    assert _acao(c, c.lia, 9999).status_code == 404
    assert _acao(c, c.lia, c.op_ana, responsavel_id=c.caio.id).status_code == 404
    c.bruno.ativo = False
    c.op_ana.resultado = "perdida"
    c.db.commit()
    r = _acao(c, c.lia, c.op_bruno, responsavel_id=c.bruno.id)
    assert r.status_code == 400 and "inativo" in r.json()["detail"]
    r = _acao(c, c.lia, c.op_ana)
    assert r.status_code == 400 and "Reabra" in r.json()["detail"]
    assert c.db.scalar(select(func.count()).select_from(Atividade)) == 1


# ------------------------------------------------------------------------------------------------ metas
def _put(c, quem, *metas):
    return c.client.put(f"{URL}/metas", headers=c.cab(quem), json={"metas": [{"id": i, "alvo": a} for i, a in metas]})


def _alvo(c, m):
    c.db.expire_all()
    return c.db.get(Meta, m.id).alvo


def test_metas_atualiza_com_auditoria(c):
    r = _put(c, c.lia, (c.m_ana.id, "60000.50"), (c.m_bruno.id, "30000"))
    assert r.status_code == 200 and r.json() == {"atualizadas": 1}  # a do Bruno não mudou
    assert _alvo(c, c.m_ana) == D("60000.50")
    (aud,) = _auditoria(c, "meta.atualizar")
    assert aud.entidade_id == str(c.m_ana.id) and aud.usuario_id == c.lia.id
    assert (D(aud.antes_json["alvo"]), D(aud.depois_json["alvo"])) == (D("50000"), D("60000.50"))
    assert _get(c, c.lia)["meta"] == "90000.50"


def test_metas_tudo_ou_nada(c):
    r = _put(c, c.lia, (c.m_ana.id, "1000"), (c.m_bruno.id, "0"))
    assert r.status_code == 400 and "positiva" in r.json()["detail"]
    mrr = c.db.scalar(select(Meta.id).where(Meta.nome == "MRR Ana"))
    for outra in (c.m_caio.id, c.m_outra.id, mrr, 9999):  # fora do escopo, equipe que não lidera, outro indicador
        assert _put(c, c.lia, (c.m_ana.id, "1000"), (outra, "1000")).status_code == 404
    assert _put(c, c.lia, (c.m_ana.id, "1"), (c.m_ana.id, "2")).status_code == 400
    assert _put(c, c.lia).status_code == 422
    assert _alvo(c, c.m_ana) == D("50000") and _auditoria(c, "meta.atualizar") == []


def test_metas_exige_tambem_a_permissao_de_metas(c):
    p = c.lia.perfil_acesso
    p.permissoes = [x for x in p.permissoes if x != "comercial.metas.editar"]
    c.db.commit()
    assert _put(c, c.lia, (c.m_ana.id, "1000")).status_code == 403
    assert _get(c, c.lia)["pode"] == {"acao": True, "metas": False}
