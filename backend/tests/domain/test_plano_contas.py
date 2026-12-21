"""Plano de contas: código hierárquico e ordem em árvore (app.domain.plano_contas)."""

import pytest

from app.domain import RegraViolada
from app.domain.plano_contas import NoConta, normalizar_codigo, ordenar_em_arvore, proximo_codigo, validar_codigo


def test_proximo_codigo_por_nivel():
    usados = {"1", "1.1", "1.2", "2", "1.1.1", "1.10"}
    assert proximo_codigo(None, usados) == "3"
    assert proximo_codigo("1", usados) == "1.11"  # numérico, não texto
    assert proximo_codigo("1.1", usados) == "1.1.2"
    assert proximo_codigo("2", usados) == "2.1"
    assert proximo_codigo(None, set()) == "1"


def test_normalizar_e_validar_codigo():
    assert normalizar_codigo(" 03.01 ") == "3.1" and normalizar_codigo("") is None and normalizar_codigo(None) is None
    for ruim in ("a.1", "1..2", "1-2"):
        with pytest.raises(RegraViolada):
            normalizar_codigo(ruim)
    validar_codigo("3.1", "3", {"3"})
    validar_codigo("4", None, {"3"})
    with pytest.raises(RegraViolada, match="já existe|Já existe"):
        validar_codigo("3", None, {"3"})
    with pytest.raises(RegraViolada, match="3.N"):
        validar_codigo("4.1", "3", set())
    with pytest.raises(RegraViolada, match="3.N"):
        validar_codigo("3.1.1", "3", set())
    with pytest.raises(RegraViolada, match="principal"):
        validar_codigo("3.1", None, set())


def test_arvore_pai_depois_filhos_em_ordem_numerica():
    contas = [NoConta(1, "Despesas", "4", None), NoConta(2, "Honorários", "4.1", 1), NoConta(3, "Receitas", "3", None),
              NoConta(4, "Materiais", "4.2", 1), NoConta(5, "Serviços", "3.1", 3), NoConta(6, "Outros", "4.10", 1),
              NoConta(7, "Sem código", None, None)]
    arvore = [(c.codigo, nivel) for c, nivel in ordenar_em_arvore(contas)]
    assert arvore == [("3", 0), ("3.1", 1), ("4", 0), ("4.1", 1), ("4.2", 1), ("4.10", 1), (None, 0)]


def test_arvore_superior_fora_da_lista_vira_raiz():
    arvore = ordenar_em_arvore([NoConta(2, "Energia", "2.1", 99)])
    assert [(c.nome, n) for c, n in arvore] == [("Energia", 0)]
