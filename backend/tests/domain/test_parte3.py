"""Regras puras da parte 3 (11/2026): equipes, textos da etapa, fusos, horário final, participantes e contatos."""

from datetime import date, time

import pytest

from app.domain import RegraViolada, funil
from app.domain import atividade as at
from app.domain import contatos_oportunidade as co
from app.domain import equipe as eq
from app.modules.comercial import regras


# ------------------------------------------------------------------------------------------------ equipes
def test_nome_da_equipe_obrigatorio_e_unico_sem_acento_nem_maiusculas():
    assert eq.validar_nome_equipe("  Time   Sul ", set()) == "Time Sul"
    with pytest.raises(RegraViolada, match="Informe o nome da equipe"):
        eq.validar_nome_equipe("   ", set())
    with pytest.raises(RegraViolada, match="Já existe uma equipe"):
        eq.validar_nome_equipe("EXPANSÃO", {"expansao"})
    with pytest.raises(RegraViolada, match="no máximo 120"):
        eq.validar_nome_equipe("x" * 121, set())


def test_descricao_da_equipe():
    assert eq.validar_descricao_equipe("  ") is None
    assert eq.validar_descricao_equipe(" Vendas B2B ") == "Vendas B2B"
    with pytest.raises(RegraViolada, match="1000"):
        eq.validar_descricao_equipe("x" * 1001)


def test_lider_entra_como_membro_e_todos_precisam_estar_ativos():
    assert eq.montar_membros(membros_ids=[3, 2, 3], lider_id=1, usuarios_ativos={1, 2, 3}) == [3, 2, 1]
    assert eq.montar_membros(membros_ids=[], lider_id=None, usuarios_ativos=set()) == []
    with pytest.raises(RegraViolada, match="gestor da equipe precisa ser um usuário ativo"):
        eq.montar_membros(membros_ids=[2], lider_id=9, usuarios_ativos={2})
    with pytest.raises(RegraViolada, match="Só usuários ativos"):
        eq.montar_membros(membros_ids=[2, 7], lider_id=2, usuarios_ativos={2})


def test_meta_de_equipe_exige_equipe_cadastrada_texto_so_no_legado():
    base = dict(nome="M", responsavel_tipo="equipe", responsavel_id=None, inicio=date(2026, 1, 1),
                fim=date(2026, 1, 31), indicador="mrr_novo", alvo=1)
    regras.validar_meta(**base, equipe=None, equipe_id=4)
    regras.validar_meta(**base, equipe="Time antigo", equipe_legada=True)
    with pytest.raises(RegraViolada, match="equipe cadastrada"):
        regras.validar_meta(**base, equipe="Time antigo")  # meta nova não aceita só o texto


# ------------------------------------------------------------------------------------------------ etapa: objetivo e descrição
def test_textos_da_etapa_tem_limite():
    assert funil.validar_texto_etapa("objetivo", "  ") is None
    assert funil.validar_texto_etapa("objetivo", "x" * 200) == "x" * 200
    assert funil.validar_texto_etapa("descricao", "y" * 1500) == "y" * 1500
    with pytest.raises(RegraViolada, match="objetivo da etapa tem no máximo 200"):
        funil.validar_texto_etapa("objetivo", "x" * 201)
    with pytest.raises(RegraViolada, match="descrição da etapa tem no máximo 1500"):
        funil.validar_texto_etapa("descricao", "y" * 1501)
    with pytest.raises(RegraViolada, match="desconhecido"):
        funil.validar_texto_etapa("nome", "x")


def test_corte_com_reticencias_respeita_o_limite():
    assert funil.cortar_no_limite("  curto  ", 200) == "curto"
    longo = "palavra " * 60
    cortado = funil.cortar_no_limite(longo, 200)
    assert len(cortado) <= 200 and cortado.endswith("…") and not cortado.endswith(" …")
    sem_espaco = funil.cortar_no_limite("x" * 300, 200)
    assert len(sem_espaco) == 200 and sem_espaco.endswith("…")


def test_texto_da_ia_extrai_e_corta():
    assert funil.texto_da_ia({"texto": " Qualificar a dor. "}, "objetivo") == "Qualificar a dor."
    assert len(funil.texto_da_ia({"texto": "a " * 1000}, "descricao")) <= 1500
    assert funil.texto_da_ia({"outro": "x"}, "objetivo") is None
    assert funil.texto_da_ia({"texto": "  "}, "objetivo") is None
    assert funil.texto_da_ia("texto", "objetivo") is None


# ------------------------------------------------------------------------------------------------ atividades
def test_horario_final_so_em_reuniao():
    assert at.hora_fim_efetiva("reuniao", time(11)) == time(11)
    for tipo in ("tarefa", "email", "ligacao", "whatsapp"):
        assert at.hora_fim_efetiva(tipo, time(11)) is None


def test_fusos_do_brasil_e_validacao():
    valores = [v for v, _ in at.FUSOS_BRASIL]
    assert len(valores) == len(set(valores)) == 14
    assert dict(at.FUSOS_BRASIL)["America/Sao_Paulo"] == "Brasília (UTC−3)"
    assert dict(at.FUSOS_BRASIL)["America/Rio_Branco"] == "Acre (UTC−5)"
    assert at.validar_fuso(None) == "America/Sao_Paulo"
    assert at.validar_fuso("America/Manaus") == "America/Manaus"
    with pytest.raises(RegraViolada, match="fusos do Brasil"):
        at.validar_fuso("Europe/Lisbon")
    # fuso antigo continua válido enquanto não muda; trocar para outro fora da lista é recusado
    assert at.validar_fuso("UTC", atual="UTC") == "UTC"
    assert at.validar_fuso("", atual="UTC") == "UTC"
    with pytest.raises(RegraViolada):
        at.validar_fuso("Europe/Lisbon", atual="UTC")


def test_participantes_existem_e_sao_contatos_da_oportunidade():
    assert at.validar_participantes([2, 1, 2], existentes={1, 2}, associados=None) == [2, 1]
    assert at.validar_participantes([], existentes=set(), associados={1}) == []
    with pytest.raises(RegraViolada, match="não encontrado"):
        at.validar_participantes([9], existentes={1}, associados=None)
    with pytest.raises(RegraViolada, match="contatos da oportunidade"):
        at.validar_participantes([1, 2], existentes={1, 2}, associados={1})


def test_texto_dos_participantes():
    assert at.texto_participantes([("Ana", "ana@x.com"), ("Rui", None)]) == "Ana <ana@x.com>; Rui"
    assert at.texto_participantes([]) is None


# ------------------------------------------------------------------------------------------------ contatos da oportunidade
def test_associar_contato():
    assert co.validar_associacao(pessoa_id=5, principal_id=None, associados=set()) is True
    assert co.validar_associacao(pessoa_id=5, principal_id=1, associados={2}) is False
    with pytest.raises(RegraViolada, match="já é contato"):
        co.validar_associacao(pessoa_id=1, principal_id=1, associados=set())
    with pytest.raises(RegraViolada, match="já é contato"):
        co.validar_associacao(pessoa_id=2, principal_id=1, associados={2})


def test_desassociar_contato():
    co.validar_desassociacao(pessoa_id=2, principal_id=1, associados={2})
    with pytest.raises(RegraViolada, match="troque o contato principal"):
        co.validar_desassociacao(pessoa_id=1, principal_id=1, associados={1})
    with pytest.raises(RegraViolada, match="não é contato"):
        co.validar_desassociacao(pessoa_id=3, principal_id=1, associados={2})


def test_ordem_dos_contatos_e_papel():
    assert co.ids_dos_contatos(1, [3, 1, 2]) == [1, 3, 2]
    assert co.ids_dos_contatos(None, [3, 2]) == [3, 2]
    assert co.validar_papel("  Decisor   técnico ") == "Decisor técnico"
    assert co.validar_papel("") is None
    with pytest.raises(RegraViolada, match="80"):
        co.validar_papel("x" * 81)
