"""Playbooks versionados e aplicação do roteiro na oportunidade (spec Workflows/Playbooks 01/12/2026, seções 05–09).

Regras puras (sem banco, sem relógio):
- itens de perguntas/critérios com identificação ESTÁVEL entre versões (`[{"id": "p1", "texto": "..."}]`);
- validação dos campos da seção 05 (nome, funil, etapa, objetivo, ≥ 1 critério, próxima ação, responsável);
- o que gera versão nova (conteúdo, vínculo ou orientação — pausar/ativar e trocar o responsável não geram);
- um só roteiro ATIVO por funil + etapa (conflito apontado antes de salvar a ativação);
- contagem de critérios, situação da consulta, respostas/critérios válidos para a versão consultada;
- consulta exigida bloqueia a conclusão da tarefa; tarefa com roteiro não troca de oportunidade (AC18);
- carimbo da próxima ação da oportunidade (concorrência ao salvar a atividade preparada pelo playbook).
"""

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from app.domain import RegraViolada

# campos que, alterados, publicam uma NOVA versão (conteúdo, vínculo ou orientação)
CAMPOS_VERSIONADOS = ("nome", "funil_id", "etapa_id", "objetivo", "perguntas", "criterios", "objecoes",
                      "proxima_acao")
ORIGENS_CONFIRMACAO = ("oportunidade", "tarefa", "fluxo")
LIMITE_TEXTO_ITEM = 500
LIMITE_RESPOSTA = 5000
LIMITE_OBSERVACOES = 10000

MSG_CONSULTA_EXIGIDA = "Confirme a consulta ao playbook indicado antes de concluir esta tarefa."
MSG_TROCA_OPORTUNIDADE = ("Preserve a oportunidade vinculada ao roteiro desta tarefa. Crie outra atividade para um "
                          "negócio diferente.")
MSG_ETAPA_ANTERIOR = ("Atividade salva. Ela pertence a uma etapa anterior: a próxima ação da etapa atual foi "
                      "preservada.")
MSG_CONCORRENCIA = ("Atividade salva. A próxima ação da oportunidade mudou depois que o rascunho foi preparado: "
                    "a alteração mais recente foi preservada. Revise a próxima ação na oportunidade.")


# ------------------------------------------------------------------------------------------------ itens com id estável
def _texto(v: Any) -> str:
    return (str(v) if v is not None else "").strip()


def linhas(texto: str | None) -> list[str]:
    """Texto antigo (uma linha por item) → lista de textos, sem marcadores e sem linhas vazias."""
    return [t for t in (ln.strip(" -•\t") for ln in (texto or "").splitlines()) if t]


def _numero(item_id: str, prefixo: str) -> int:
    resto = item_id[len(prefixo):] if item_id.startswith(prefixo) else ""
    return int(resto) if resto.isdigit() else 0


def normalizar_itens(itens: Iterable[Any] | None, prefixo: str, *, ids_usados: Iterable[str] = (),
                     o_que: str = "item") -> list[dict[str, str]]:
    """Lista de perguntas/critérios → `[{"id", "texto"}]`. Item com `id` mantém o id (estável entre versões); item
    novo (texto puro ou sem id) ganha o próximo `<prefixo>N` que nunca foi usado (nem em versões anteriores: um id
    nunca muda de significado). Itens vazios são descartados; id repetido é recusado."""
    usados = set(ids_usados)
    proximo = max((_numero(i, prefixo) for i in usados), default=0)
    out: list[dict[str, str]] = []
    vistos: set[str] = set()
    pendentes: list[tuple[int, str]] = []
    for item in itens or []:
        if isinstance(item, dict):
            item_id, texto = _texto(item.get("id")) or None, _texto(item.get("texto"))
        else:
            item_id, texto = None, _texto(item)
        if not texto:
            continue
        if len(texto) > LIMITE_TEXTO_ITEM:
            raise RegraViolada(f"Cada {o_que} pode ter até {LIMITE_TEXTO_ITEM} caracteres.")
        if item_id:
            if item_id in vistos:
                raise RegraViolada(f"Há {o_que}s repetidos na lista. Revise e salve novamente.")
            vistos.add(item_id)
            proximo = max(proximo, _numero(item_id, prefixo))
            out.append({"id": item_id, "texto": texto})
        else:
            pendentes.append((len(out), texto))
            out.append({"id": "", "texto": texto})
    for pos, texto in pendentes:
        proximo += 1
        while f"{prefixo}{proximo}" in vistos:
            proximo += 1
        out[pos] = {"id": f"{prefixo}{proximo}", "texto": texto}
        vistos.add(out[pos]["id"])
    return out


def texto_dos_itens(itens: list[dict[str, str]] | None) -> str:
    """Formato antigo (uma linha por item), mantido nas colunas de texto do playbook por compatibilidade."""
    return "\n".join(i["texto"] for i in itens or [])


# ------------------------------------------------------------------------------------------------ cadastro (seção 05)
@dataclass(frozen=True)
class DadosPlaybook:
    nome: str | None
    funil_id: int | None
    etapa_id: int | None
    objetivo: str | None
    criterios: list[dict[str, str]]
    proxima_acao: str | None
    responsavel_id: int | None


def validar_playbook(d: DadosPlaybook, *, etapa_do_funil: bool) -> None:
    """Campos exigidos da seção 05. `etapa_do_funil`: a etapa escolhida pertence ao funil escolhido."""
    if not _texto(d.nome):
        raise RegraViolada("Informe o nome do playbook.")
    if len(_texto(d.nome)) > 150:
        raise RegraViolada("O nome do playbook pode ter até 150 caracteres.")
    if d.funil_id is None:
        raise RegraViolada("Escolha o funil do playbook.")
    if d.etapa_id is None:
        raise RegraViolada("Escolha a etapa do funil em que o roteiro se aplica.")
    if not etapa_do_funil:
        raise RegraViolada("A etapa não pertence ao funil escolhido.")
    if not _texto(d.objetivo):
        raise RegraViolada("Informe o objetivo do playbook.")
    if not d.criterios:
        raise RegraViolada("Informe os critérios para avançar (pelo menos um critério verificável).")
    if not _texto(d.proxima_acao):
        raise RegraViolada("Informe a próxima ação sugerida: ela preenche o rascunho da próxima atividade.")
    if d.responsavel_id is None:
        raise RegraViolada("Escolha o responsável pelo conteúdo do playbook.")


def campos_alterados(atual: dict[str, Any], novo: dict[str, Any]) -> list[str]:
    """Campos versionados que mudam de `atual` para `novo` (só os presentes em `novo`)."""
    out = []
    for campo in CAMPOS_VERSIONADOS:
        if campo not in novo:
            continue
        a, n = atual.get(campo), novo.get(campo)
        if isinstance(a, str) or isinstance(n, str):
            a, n = _texto(a) or None, _texto(n) or None
        if a != n:
            out.append(campo)
    return out


def gera_nova_versao(atual: dict[str, Any], novo: dict[str, Any]) -> bool:
    """Alterações de conteúdo, vínculo ou orientação geram nova versão; situação e responsável não."""
    return bool(campos_alterados(atual, novo))


@dataclass(frozen=True)
class PlaybookAtivo:
    id: int
    nome: str
    funil_id: int | None
    etapa_id: int | None


def conflito_ativo(playbook_id: int | None, funil_id: int | None, etapa_id: int | None,
                   ativos: Iterable[PlaybookAtivo]) -> PlaybookAtivo | None:
    """Outro roteiro ATIVO no mesmo funil + etapa (um só ativo por organização, funil e etapa)."""
    for p in ativos:
        if p.id != playbook_id and p.funil_id == funil_id and p.etapa_id == etapa_id:
            return p
    return None


def mensagem_conflito(outro_nome: str) -> str:
    return (f"Já existe um roteiro ativo nesta etapa: {outro_nome}. Edite esse roteiro, pause-o ou escolha outra "
            "etapa.")


# ------------------------------------------------------------------------------------------------ aplicação (T06)
def contar_criterios(criterios: list[dict[str, str]] | None, marcados: Iterable[str] | None) -> tuple[int, int]:
    """(preenchidos, total) — só contam ids que existem na versão consultada. Ex.: (2, 3) = "2 de 3"."""
    ids = [c["id"] for c in criterios or []]
    marc = set(marcados or [])
    return sum(1 for i in ids if i in marc), len(ids)


def situacao_consulta(confirmada: bool) -> str:
    """Consulta é leitura confirmada; critérios são execução — informações distintas."""
    return "confirmada" if confirmada else "pendente"


def validar_respostas(perguntas: list[dict[str, str]] | None, respostas: dict[str, Any] | None) -> dict[str, str]:
    """Respostas `{pergunta_id: texto}` só para perguntas da versão consultada; vazias são descartadas."""
    ids = {p["id"] for p in perguntas or []}
    out: dict[str, str] = {}
    for pid, texto in (respostas or {}).items():
        if pid not in ids:
            raise RegraViolada("Há resposta para uma pergunta que não pertence a esta versão do roteiro. "
                               "Recarregue o roteiro e tente de novo.")
        t = _texto(texto)
        if len(t) > LIMITE_RESPOSTA:
            raise RegraViolada(f"Cada resposta pode ter até {LIMITE_RESPOSTA} caracteres.")
        if t:
            out[pid] = t
    return out


def validar_criterios_marcados(criterios: list[dict[str, str]] | None, marcados: Iterable[str] | None) -> list[str]:
    """Ids marcados, na ordem do roteiro, sem repetição; id fora da versão é recusado."""
    ordem = [c["id"] for c in criterios or []]
    marc = list(dict.fromkeys(marcados or []))
    for m in marc:
        if m not in ordem:
            raise RegraViolada("Há critério marcado que não pertence a esta versão do roteiro. "
                               "Recarregue o roteiro e tente de novo.")
    return [i for i in ordem if i in set(marc)]


def validar_observacoes(texto: str | None) -> str | None:
    t = _texto(texto)
    if len(t) > LIMITE_OBSERVACOES:
        raise RegraViolada(f"As observações podem ter até {LIMITE_OBSERVACOES} caracteres.")
    return t or None


def validar_origem(origem: str | None) -> str:
    if origem not in ORIGENS_CONFIRMACAO:
        raise RegraViolada("Origem da confirmação inválida. Use oportunidade, tarefa ou fluxo.")
    return origem


def revisao_confere(atual: int, enviada: int | None) -> bool:
    """Concorrência otimista: sem revisão enviada não há como conferir → recusa (o roteiro precisa ser recarregado)."""
    return enviada is not None and int(enviada) == int(atual)


def orientacao_original(*, versao_atribuida: int, versao_atual: int | None, playbook_ativo: bool) -> bool:
    """A aplicação mostra a orientação ORIGINAL (da tarefa) quando o catálogo já tem outra versão ou foi pausado."""
    return (versao_atual is not None and versao_atual != versao_atribuida) or not playbook_ativo


def aviso_original(*, versao_atribuida: int, versao_atual: int | None, playbook_ativo: bool) -> str | None:
    if not orientacao_original(versao_atribuida=versao_atribuida, versao_atual=versao_atual,
                               playbook_ativo=playbook_ativo):
        return None
    if not playbook_ativo:
        return (f"Orientação original da tarefa (versão {versao_atribuida}). O roteiro está pausado no catálogo e não "
                "é indicado para novas tarefas.")
    return (f"Orientação original da tarefa (versão {versao_atribuida}). O catálogo já publicou a versão "
            f"{versao_atual} para novas atribuições.")


# ------------------------------------------------------------------------------------------------ tarefas (T07)
def validar_conclusao_com_consulta(*, exige_consulta: bool, consulta_confirmada: bool) -> None:
    """Tarefa com consulta exigida só conclui depois da confirmação de consulta da aplicação indicada."""
    if exige_consulta and not consulta_confirmada:
        raise RegraViolada(MSG_CONSULTA_EXIGIDA)


def validar_troca_oportunidade(*, atual: int | None, nova: int | None, tem_roteiro_ou_fluxo: bool) -> None:
    """AC18: tarefa vinculada a roteiro/workflow não é transferida silenciosamente para outro negócio."""
    if tem_roteiro_ou_fluxo and atual != nova:
        raise RegraViolada(MSG_TROCA_OPORTUNIDADE)


def carimbo_proxima_acao(*, proxima_acao: str | None, proxima_acao_prazo: Any, etapa_id: int | None,
                         entrada_id: int | None) -> str:
    """Carimbo do plano atual da oportunidade (próxima ação + prazo + etapa + entrada). Mudou entre preparar o rascunho
    e salvar a atividade → houve alteração concorrente."""
    base = f"{_texto(proxima_acao)}|{proxima_acao_prazo or ''}|{etapa_id or ''}|{entrada_id or ''}"
    return hashlib.sha256(base.encode()).hexdigest()[:16]


def decidir_proxima_acao(*, da_etapa_atual: bool, oportunidade_aberta: bool, carimbo_enviado: str | None,
                         carimbo_atual: str) -> tuple[bool, str | None]:
    """(atualizar a próxima ação?, aviso). Só a atividade da etapa ATUAL de uma oportunidade aberta atualiza o plano;
    se o plano mudou desde o rascunho (carimbo diferente), preserva a alteração mais recente e pede revisão."""
    if not oportunidade_aberta:
        return False, None
    if not da_etapa_atual:
        return False, MSG_ETAPA_ANTERIOR
    if carimbo_enviado is not None and carimbo_enviado != carimbo_atual:
        return False, MSG_CONCORRENCIA
    return True, None
