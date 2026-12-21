"""Plano de contas (tabela `categoria`): código hierárquico e ordem em árvore.

O código diz a posição da conta: `1`, `2` para as contas principais; `1.1`, `1.2` para as subcontas de `1`;
`1.1.1` para as de `1.1`. Nasce sozinho (próximo número livre do nível) e pode ser editado, desde que continue
começando pelo código da conta superior. Funções puras: quem chama passa os códigos que já existem.
"""

import re
from dataclasses import dataclass

from app.domain import RegraViolada

_FORMATO = re.compile(r"^\d{1,4}(\.\d{1,4}){0,5}$")


def normalizar_codigo(codigo: str | None) -> str | None:
    """Tira espaços e pontos nas pontas; vazio vira None. Formato: números separados por ponto (ex.: 3.1.2)."""
    limpo = re.sub(r"\s+", "", codigo or "").strip(".")
    if not limpo:
        return None
    if not _FORMATO.match(limpo):
        raise RegraViolada("Código do plano de contas: use números separados por ponto (ex.: 3.1).")
    return ".".join(str(int(p)) for p in limpo.split("."))  # "03.01" → "3.1"


def _partes(codigo: str) -> tuple[int, ...]:
    return tuple(int(p) for p in codigo.split("."))


def proximo_codigo(codigo_superior: str | None, codigos_existentes: set[str]) -> str:
    """Próximo número do nível: maior filho direto + 1. Sem superior → contas principais (1, 2, 3…).
    Superior sem código → só o número do nível não dá para montar; quem chama deve gerar o do superior antes."""
    prefixo = f"{codigo_superior}." if codigo_superior else ""
    profundidade = codigo_superior.count(".") + 1 if codigo_superior else 0
    filhos = [_partes(c)[-1] for c in codigos_existentes
              if c.startswith(prefixo) and c.count(".") == profundidade]
    return f"{prefixo}{max(filhos, default=0) + 1}"


def validar_codigo(codigo: str, codigo_superior: str | None, outros_codigos: set[str]) -> None:
    """Código único e coerente com a conta superior (`3.1` só abaixo de `3`)."""
    if codigo in outros_codigos:
        raise RegraViolada(f"Já existe uma conta com o código {codigo}.")
    if codigo_superior:
        if not codigo.startswith(f"{codigo_superior}.") or codigo.count(".") != codigo_superior.count(".") + 1:
            raise RegraViolada(f"Abaixo da conta {codigo_superior}, o código precisa ser {codigo_superior}.N "
                               f"(ex.: {codigo_superior}.1).")
    elif "." in codigo:
        raise RegraViolada("Conta principal (sem conta superior) usa código de um número só (ex.: 3).")


@dataclass(frozen=True)
class NoConta:
    id: int
    nome: str
    codigo: str | None
    superior_id: int | None


def _chave(n: NoConta):
    # com código primeiro, na ordem numérica (1.10 depois de 1.9); sem código no fim, por nome
    return (0, _partes(n.codigo), "") if n.codigo else (1, (), n.nome.lower())


def ordenar_em_arvore(contas: list[NoConta]) -> list[tuple[NoConta, int]]:
    """(conta, nível) na ordem pai → filhos. Conta cuja superior não está na lista (filtro, inativa) vira raiz."""
    ids = {c.id for c in contas}
    filhos: dict[int | None, list[NoConta]] = {}
    for c in contas:
        filhos.setdefault(c.superior_id if c.superior_id in ids else None, []).append(c)
    saida: list[tuple[NoConta, int]] = []
    vistos: set[int] = set()

    def descer(pai: int | None, nivel: int) -> None:
        for c in sorted(filhos.get(pai, []), key=_chave):
            if c.id in vistos:  # defesa contra ciclo
                continue
            vistos.add(c.id)
            saida.append((c, nivel))
            descer(c.id, nivel + 1)

    descer(None, 0)
    saida += [(c, 0) for c in sorted(contas, key=_chave) if c.id not in vistos]
    return saida


__all__ = ["NoConta", "normalizar_codigo", "ordenar_em_arvore", "proximo_codigo", "validar_codigo"]
