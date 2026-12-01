"""Playbooks na oportunidade — serviço que os outros módulos (workflows) chamam. ASSINATURA ESTÁVEL
(docs/contrato-workflows.md). Implementação: agente B-Playbooks. Não faz commit (só `flush`).

- `registrar_entrada_etapa`: cada entrada da oportunidade numa etapa (idempotente pela `ocorrencia`).
- `entrada_atual`: a última entrada, se for da etapa atual.
- `versao_ativa`: versão atual do playbook ATIVO do funil + etapa.
- `obter_ou_criar_aplicacao`: a aplicação do contexto (oportunidade + entrada + versão), compartilhada por
  oportunidade e tarefa.
Além delas, helpers do próprio Comercial (resolver o contexto sem criar, publicar versão).
"""

import uuid

from sqlalchemy import event, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain import RegraViolada
from app.domain import playbook as dom
from app.modules.comercial.models import (
    Oportunidade,
    OportunidadeEtapaEntrada,
    Playbook,
    PlaybookAplicacao,
    PlaybookVersao,
)


def registrar_entrada_etapa(db: Session, op: Oportunidade, *, usuario_id: int | None,
                            ocorrencia: str | None = None) -> OportunidadeEtapaEntrada:
    """Registra a ENTRADA atual da oportunidade na etapa (idempotente pela `ocorrencia`; sem ela, gera uma nova)."""
    if op.id is None:
        db.flush()
    if op.funil_id is None or op.etapa_id is None:
        raise RegraViolada("A oportunidade precisa de funil e etapa para registrar a entrada na etapa.")
    if ocorrencia:
        existente = db.scalar(select(OportunidadeEtapaEntrada).where(OportunidadeEtapaEntrada.ocorrencia == ocorrencia))
        if existente is not None:
            return existente
    else:
        ocorrencia = f"op{op.id}-etapa{op.etapa_id}-{uuid.uuid4().hex[:16]}"
    e = OportunidadeEtapaEntrada(oportunidade_id=op.id, funil_id=op.funil_id, etapa_id=op.etapa_id,
                                 ocorrencia=ocorrencia, usuario_id=usuario_id)
    db.add(e)
    db.flush()
    return e


def entrada_atual(db: Session, op: Oportunidade) -> OportunidadeEtapaEntrada | None:
    """Última entrada da oportunidade na etapa ATUAL (None se a oportunidade é anterior à 0011 e nunca mudou)."""
    ultima = db.scalar(select(OportunidadeEtapaEntrada).where(OportunidadeEtapaEntrada.oportunidade_id == op.id)
                       .order_by(OportunidadeEtapaEntrada.id.desc()).limit(1))
    if ultima is None or ultima.etapa_id != op.etapa_id or ultima.funil_id != op.funil_id:
        return None
    return ultima


def playbook_ativo(db: Session, funil_id: int | None, etapa_id: int | None) -> Playbook | None:
    if funil_id is None or etapa_id is None:
        return None
    return db.scalar(select(Playbook).where(Playbook.ativo.is_(True), Playbook.funil_id == funil_id,
                                            Playbook.etapa_id == etapa_id).order_by(Playbook.id).limit(1))


def versao_ativa(db: Session, funil_id: int | None, etapa_id: int | None) -> PlaybookVersao | None:
    """Versão atual do playbook ATIVO do funil+etapa (um só por funil+etapa)."""
    p = playbook_ativo(db, funil_id, etapa_id)
    return versao_atual(db, p) if p is not None else None


def _buscar_aplicacao(db: Session, op_id: int, entrada_id: int | None, versao_id: int) -> PlaybookAplicacao | None:
    q = select(PlaybookAplicacao).where(PlaybookAplicacao.oportunidade_id == op_id,
                                        PlaybookAplicacao.playbook_versao_id == versao_id)
    q = q.where(PlaybookAplicacao.entrada_id.is_(None) if entrada_id is None
                else PlaybookAplicacao.entrada_id == entrada_id)
    return db.scalar(q.order_by(PlaybookAplicacao.id).limit(1))


def obter_ou_criar_aplicacao(db: Session, op: Oportunidade, entrada: OportunidadeEtapaEntrada | None,
                             versao: PlaybookVersao) -> PlaybookAplicacao:
    """A aplicação do contexto (oportunidade + entrada + versão). Oportunidade e tarefa compartilham a mesma."""
    entrada_id = entrada.id if entrada is not None else None
    existente = _buscar_aplicacao(db, op.id, entrada_id, versao.id)
    if existente is not None:
        return existente
    a = PlaybookAplicacao(oportunidade_id=op.id, entrada_id=entrada_id, playbook_versao_id=versao.id, respostas={},
                          criterios_marcados=[], revisao=1)
    try:
        with db.begin_nested():
            db.add(a)
            db.flush()
    except IntegrityError:  # outra requisição criou a mesma aplicação ao mesmo tempo
        existente = _buscar_aplicacao(db, op.id, entrada_id, versao.id)
        if existente is None:
            raise
        return existente
    return a


# ------------------------------------------------------------------------------------------------ helpers do Comercial
def entrada_para_aplicacao(db: Session, op: Oportunidade, usuario_id: int | None) -> OportunidadeEtapaEntrada:
    """Entrada atual; oportunidade anterior à 0011 (sem entrada registrada) ganha uma entrada "legado" idempotente
    só quando uma aplicação precisa ser criada (abrir a ficha nunca cria)."""
    e = entrada_atual(db, op)
    if e is not None:
        return e
    return registrar_entrada_etapa(db, op, usuario_id=usuario_id,
                                   ocorrencia=f"legado-op{op.id}-funil{op.funil_id}-etapa{op.etapa_id}")


def aplicacoes_da_entrada(db: Session, entrada_id: int) -> list[PlaybookAplicacao]:
    return list(db.scalars(select(PlaybookAplicacao).where(PlaybookAplicacao.entrada_id == entrada_id)
                           .order_by(PlaybookAplicacao.id.desc())))


def resolver_contexto(db: Session, op: Oportunidade) -> tuple[PlaybookAplicacao | None, PlaybookVersao | None]:
    """Contexto do roteiro da etapa atual SEM criar nada: (aplicação existente, versão a mostrar).
    Prioridade: aplicação da entrada atual com a versão ativa → outra aplicação da entrada (orientação original de uma
    tarefa) → só a versão ativa (consulta ainda não iniciada) → (None, None) = roteiro não definido."""
    ativa = versao_ativa(db, op.funil_id, op.etapa_id)
    entrada = entrada_atual(db, op)
    if entrada is not None:
        apls = aplicacoes_da_entrada(db, entrada.id)
    else:  # oportunidade antiga: aplicação criada com a entrada "legado" ou (muito antiga) sem entrada
        legado = db.scalar(select(OportunidadeEtapaEntrada).where(
            OportunidadeEtapaEntrada.ocorrencia == f"legado-op{op.id}-funil{op.funil_id}-etapa{op.etapa_id}"))
        apls = aplicacoes_da_entrada(db, legado.id) if legado is not None else []
    if ativa is not None:
        for a in apls:
            if a.playbook_versao_id == ativa.id:
                return a, ativa
    if apls:
        return apls[0], db.get(PlaybookVersao, apls[0].playbook_versao_id)
    return None, ativa


def obter_ou_criar_do_contexto(db: Session, op: Oportunidade, usuario_id: int | None) -> PlaybookAplicacao:
    """Aplicação da etapa atual (cria se ainda não existe). Sem roteiro ativo → RegraViolada."""
    existente, versao = resolver_contexto(db, op)
    if existente is not None:
        return existente
    if versao is None:
        raise RegraViolada("Roteiro ainda não definido para esta etapa. Peça a quem mantém os playbooks para criar o "
                           "roteiro desta etapa.")
    if op.resultado != "aberta":
        raise RegraViolada("A oportunidade está encerrada: consulte o histórico de roteiros.")
    return obter_ou_criar_aplicacao(db, op, entrada_para_aplicacao(db, op, usuario_id), versao)


def publicar_versao(db: Session, p: Playbook, *, perguntas: list[dict[str, str]], criterios: list[dict[str, str]],
                    autor_id: int | None) -> PlaybookVersao:
    """Snapshot IMUTÁVEL do conteúdo atual do playbook como versão `p.versao` (quem chama já incrementou)."""
    v = PlaybookVersao(playbook_id=p.id, versao=p.versao, nome=p.nome, funil_id=p.funil_id, etapa_id=p.etapa_id,
                       objetivo=p.objetivo, perguntas=list(perguntas), criterios=list(criterios), objecoes=p.objecoes,
                       proxima_acao=p.proxima_acao_padrao, responsavel_id=p.responsavel_id, autor_id=autor_id)
    db.add(v)
    db.flush()
    p.versao_atual_id = v.id
    return v


def ids_usados(db: Session, playbook_id: int | None, campo: str) -> set[str]:
    """Todos os ids de perguntas/critérios já usados em qualquer versão (um id nunca muda de significado)."""
    if playbook_id is None:
        return set()
    out: set[str] = set()
    for itens in db.scalars(select(getattr(PlaybookVersao, campo)).where(PlaybookVersao.playbook_id == playbook_id)):
        out.update(i.get("id") for i in itens or [] if isinstance(i, dict) and i.get("id"))
    return out


def versao_atual(db: Session, p: Playbook) -> PlaybookVersao | None:
    """Versão atual = (playbook, `playbook.versao`) — par único (o mesmo registro de `playbook.versao_atual_id`)."""
    return db.scalar(select(PlaybookVersao).where(PlaybookVersao.playbook_id == p.id,
                                                  PlaybookVersao.versao == p.versao))


def conferir_conflito(db: Session, *, playbook_id: int | None, funil_id: int | None, etapa_id: int | None) -> None:
    ativos = [dom.PlaybookAtivo(id=x.id, nome=x.nome, funil_id=x.funil_id, etapa_id=x.etapa_id)
              for x in db.scalars(select(Playbook).where(Playbook.ativo.is_(True), Playbook.funil_id == funil_id,
                                                         Playbook.etapa_id == etapa_id))]
    outro = dom.conflito_ativo(playbook_id, funil_id, etapa_id, ativos)
    if outro is not None:
        raise RegraViolada(dom.mensagem_conflito(outro.nome))


@event.listens_for(PlaybookVersao.__table__, "before_drop")
def _soltar_versao_atual(target, connection, **_kw) -> None:
    """`playbook.versao_atual_id` ↔ `playbook_versao.playbook_id` formam um ciclo: no SQLite com FK ligada, o
    `drop_all` (testes) falharia em DROP TABLE playbook_versao. Só roda em drop de tabela; não afeta a operação."""
    if inspect(connection).has_table("playbook"):
        connection.execute(text("UPDATE playbook SET versao_atual_id = NULL"))
