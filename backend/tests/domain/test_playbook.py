"""Regras puras dos playbooks versionados e da aplicação do roteiro (app.domain.playbook)."""

from datetime import date

import pytest

from app.domain import RegraViolada
from app.domain import playbook as dom


# ------------------------------------------------------------------------------------------------ itens com id estável
def test_itens_ganham_id_estavel_e_novos_nao_reusam_ids_antigos():
    assert dom.normalizar_itens(["Qual o problema?", "  ", "Quem decide?"], "p") == [
        {"id": "p1", "texto": "Qual o problema?"}, {"id": "p2", "texto": "Quem decide?"}]
    # p2 foi removido numa versão anterior: o item novo vira p4, nunca reaproveita p2/p3
    itens = dom.normalizar_itens([{"id": "p1", "texto": "Qual o problema?"}, "Qual o prazo?"], "p",
                                 ids_usados={"p1", "p2", "p3"})
    assert itens == [{"id": "p1", "texto": "Qual o problema?"}, {"id": "p4", "texto": "Qual o prazo?"}]


def test_itens_repetidos_ou_longos_sao_recusados():
    with pytest.raises(RegraViolada, match="repetidos"):
        dom.normalizar_itens([{"id": "c1", "texto": "a"}, {"id": "c1", "texto": "b"}], "c", o_que="critério")
    with pytest.raises(RegraViolada, match="até 500"):
        dom.normalizar_itens(["x" * 501], "c")


def test_linhas_do_formato_antigo():
    assert dom.linhas("- Um\n\n• Dois \n") == ["Um", "Dois"]
    assert dom.texto_dos_itens([{"id": "c1", "texto": "Um"}, {"id": "c2", "texto": "Dois"}]) == "Um\nDois"


# ------------------------------------------------------------------------------------------------ cadastro (seção 05)
def _dados(**kw):
    base = dict(nome="Discovery", funil_id=1, etapa_id=2, objetivo="Entender o problema",
                criterios=[{"id": "c1", "texto": "Decisor identificado"}], proxima_acao="Agendar validação",
                responsavel_id=1)
    base.update(kw)
    return dom.DadosPlaybook(**base)


@pytest.mark.parametrize("campo,valor,msg", [
    ("nome", " ", "Informe o nome"),
    ("funil_id", None, "Escolha o funil"),
    ("etapa_id", None, "Escolha a etapa"),
    ("objetivo", "", "Informe o objetivo"),
    ("criterios", [], "pelo menos um critério"),
    ("proxima_acao", None, "próxima ação sugerida"),
    ("responsavel_id", None, "responsável pelo conteúdo"),
])
def test_campos_exigidos(campo, valor, msg):
    with pytest.raises(RegraViolada, match=msg):
        dom.validar_playbook(_dados(**{campo: valor}), etapa_do_funil=True)


def test_etapa_de_outro_funil_e_recusada():
    dom.validar_playbook(_dados(), etapa_do_funil=True)
    with pytest.raises(RegraViolada, match="não pertence ao funil"):
        dom.validar_playbook(_dados(), etapa_do_funil=False)


def test_o_que_gera_nova_versao():
    atual = {"nome": "Discovery", "funil_id": 1, "etapa_id": 2, "objetivo": "Entender",
             "perguntas": [{"id": "p1", "texto": "A?"}], "criterios": [{"id": "c1", "texto": "X"}],
             "objecoes": None, "proxima_acao": "Agendar"}
    assert not dom.gera_nova_versao(atual, {})
    assert not dom.gera_nova_versao(atual, {"objetivo": " Entender "})  # espaços não são conteúdo
    assert not dom.gera_nova_versao(atual, {"objecoes": ""})  # vazio == ausente
    assert dom.campos_alterados(atual, {"etapa_id": 3}) == ["etapa_id"]  # vínculo
    assert dom.gera_nova_versao(atual, {"criterios": [{"id": "c1", "texto": "Y"}]})  # conteúdo
    assert dom.gera_nova_versao(atual, {"proxima_acao": "Ligar"})  # orientação
    # situação e responsável não fazem parte do conteúdo versionado
    assert "ativo" not in dom.CAMPOS_VERSIONADOS and "responsavel_id" not in dom.CAMPOS_VERSIONADOS


def test_um_so_ativo_por_funil_e_etapa():
    ativos = [dom.PlaybookAtivo(1, "Discovery consultivo", 1, 2), dom.PlaybookAtivo(2, "Proposta", 1, 3)]
    assert dom.conflito_ativo(None, 1, 2, ativos).nome == "Discovery consultivo"
    assert dom.conflito_ativo(1, 1, 2, ativos) is None  # o próprio playbook não conflita
    assert dom.conflito_ativo(None, 1, 4, ativos) is None
    assert dom.conflito_ativo(None, 9, 2, ativos) is None  # outro funil
    assert "Discovery consultivo" in dom.mensagem_conflito("Discovery consultivo")


# ------------------------------------------------------------------------------------------------ aplicação
CRIT = [{"id": "c1", "texto": "A"}, {"id": "c2", "texto": "B"}, {"id": "c3", "texto": "C"}]
PERG = [{"id": "p1", "texto": "Problema?"}, {"id": "p2", "texto": "Impacto?"}]


def test_contagem_de_criterios_e_situacao_da_consulta():
    assert dom.contar_criterios(CRIT, ["c1", "c3"]) == (2, 3)
    assert dom.contar_criterios(CRIT, ["c9"]) == (0, 3)  # id fora da versão não conta
    assert dom.contar_criterios([], None) == (0, 0)
    assert dom.situacao_consulta(False) == "pendente" and dom.situacao_consulta(True) == "confirmada"


def test_respostas_e_criterios_da_versao():
    assert dom.validar_respostas(PERG, {"p1": " Planilhas ", "p2": ""}) == {"p1": "Planilhas"}
    with pytest.raises(RegraViolada, match="não pertence a esta versão"):
        dom.validar_respostas(PERG, {"p9": "x"})
    assert dom.validar_criterios_marcados(CRIT, ["c3", "c1", "c1"]) == ["c1", "c3"]
    with pytest.raises(RegraViolada, match="não pertence a esta versão"):
        dom.validar_criterios_marcados(CRIT, ["c4"])
    with pytest.raises(RegraViolada, match="até"):
        dom.validar_observacoes("x" * (dom.LIMITE_OBSERVACOES + 1))
    assert dom.validar_observacoes("  ") is None


def test_revisao_e_origem():
    assert dom.revisao_confere(3, 3) and not dom.revisao_confere(3, 2) and not dom.revisao_confere(3, None)
    assert dom.validar_origem("tarefa") == "tarefa"
    with pytest.raises(RegraViolada, match="Origem"):
        dom.validar_origem("email")


def test_orientacao_original_da_tarefa():
    assert not dom.orientacao_original(versao_atribuida=2, versao_atual=2, playbook_ativo=True)
    assert dom.orientacao_original(versao_atribuida=1, versao_atual=2, playbook_ativo=True)
    assert dom.orientacao_original(versao_atribuida=1, versao_atual=1, playbook_ativo=False)
    assert "versão 2" in dom.aviso_original(versao_atribuida=1, versao_atual=2, playbook_ativo=True)
    assert "pausado" in dom.aviso_original(versao_atribuida=1, versao_atual=1, playbook_ativo=False)
    assert dom.aviso_original(versao_atribuida=1, versao_atual=1, playbook_ativo=True) is None


# ------------------------------------------------------------------------------------------------ tarefas
def test_consulta_exigida_bloqueia_conclusao():
    dom.validar_conclusao_com_consulta(exige_consulta=False, consulta_confirmada=False)
    dom.validar_conclusao_com_consulta(exige_consulta=True, consulta_confirmada=True)
    with pytest.raises(RegraViolada) as e:
        dom.validar_conclusao_com_consulta(exige_consulta=True, consulta_confirmada=False)
    assert str(e.value) == "Confirme a consulta ao playbook indicado antes de concluir esta tarefa."


def test_tarefa_com_roteiro_nao_troca_de_oportunidade():
    dom.validar_troca_oportunidade(atual=1, nova=2, tem_roteiro_ou_fluxo=False)
    dom.validar_troca_oportunidade(atual=1, nova=1, tem_roteiro_ou_fluxo=True)
    with pytest.raises(RegraViolada, match="Preserve a oportunidade"):
        dom.validar_troca_oportunidade(atual=1, nova=2, tem_roteiro_ou_fluxo=True)
    with pytest.raises(RegraViolada, match="Preserve a oportunidade"):
        dom.validar_troca_oportunidade(atual=1, nova=None, tem_roteiro_ou_fluxo=True)


def test_proxima_acao_so_na_etapa_atual_e_sem_concorrencia():
    c = dom.carimbo_proxima_acao(proxima_acao="Ligar", proxima_acao_prazo=date(2026, 12, 2), etapa_id=2,
                                 entrada_id=5)
    assert c == dom.carimbo_proxima_acao(proxima_acao=" Ligar ", proxima_acao_prazo=date(2026, 12, 2), etapa_id=2,
                                         entrada_id=5)
    assert c != dom.carimbo_proxima_acao(proxima_acao="Ligar", proxima_acao_prazo=date(2026, 12, 3), etapa_id=2,
                                         entrada_id=5)
    kw = dict(oportunidade_aberta=True, carimbo_atual=c)
    assert dom.decidir_proxima_acao(da_etapa_atual=True, carimbo_enviado=c, **kw) == (True, None)
    assert dom.decidir_proxima_acao(da_etapa_atual=True, carimbo_enviado=None, **kw) == (True, None)
    assert dom.decidir_proxima_acao(da_etapa_atual=True, carimbo_enviado="outro", **kw) == (False,
                                                                                             dom.MSG_CONCORRENCIA)
    assert dom.decidir_proxima_acao(da_etapa_atual=False, carimbo_enviado=c, **kw) == (False, dom.MSG_ETAPA_ANTERIOR)
    assert dom.decidir_proxima_acao(da_etapa_atual=True, carimbo_enviado=c, oportunidade_aberta=False,
                                    carimbo_atual=c) == (False, None)
