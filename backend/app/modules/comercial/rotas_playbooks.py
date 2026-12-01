"""Playbooks versionados (T04), card "Playbook da etapa" na oportunidade (T05) e aplicação do roteiro (T06).

Spec Workflows/Playbooks 01/12/2026 (seções 05–09, 11, 13) e docs/contrato-workflows.md (B-Playbooks).
- /comercial/playbooks*                            → comercial.recursos.* (mapa padrão)
- /comercial/oportunidades/{id}/playbook[/historico] → comercial.oportunidades.ver (mapa padrão)
- /comercial/playbook-aplicacoes*                  → GET ver; gravar = comercial.oportunidades.editar;
  preparar a próxima atividade (não grava) = ver.
"""

from datetime import time, timedelta

from fastapi import APIRouter, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import case, func, select

from app.core import audit
from app.core.db import agora
from app.core.deps import Ctx
from app.core.models import Usuario
from app.domain import RegraViolada
from app.domain import playbook as dom
from app.modules.comercial import servico as sv
from app.modules.comercial import servico_playbook as spb
from app.modules.comercial.models import (
    Atividade,
    Etapa,
    Funil,
    Oportunidade,
    OportunidadeEtapaEntrada,
    Playbook,
    PlaybookAplicacao,
    PlaybookVersao,
)
from app.modules.comercial.schemas import (
    AplicacaoConfirmarIn,
    AplicacaoContextoIn,
    AplicacaoOut,
    AplicacaoSalvarIn,
    ConsultaOut,
    CriteriosContagemOut,
    HistoricoRoteiroOut,
    ItemRoteiro,
    PessoaRefOut,
    PlaybookAtualizar,
    PlaybookCriar,
    PlaybookEtapaOut,
    PlaybookOut,
    PlaybookVersaoOut,
    ProximaAtividadeOut,
    RoteiroCompletoOut,
    RoteiroResumoOut,
    TarefaVinculoOut,
    UsoPlaybookOut,
    WorkflowVinculoOut,
)
from app.modules.nucleo.models import Empresa

router = APIRouter(tags=["comercial · playbooks"])

NAO_ENCONTRADO = "Playbook não encontrado."
APLICACAO_NAO_ENCONTRADA = "Roteiro não encontrado."
MSG_REVISAO = ("O roteiro foi alterado em outra tela ou por outra pessoa. Carregamos o preenchimento atual: revise e "
               "salve de novo.")


# ================================================================================================ T04 — catálogo
def _itens_de(d: dict, campo: str, campo_texto: str) -> list | None:
    """Lista enviada (preferida) ou o formato antigo em texto; None = não enviado."""
    if d.get(campo) is not None:
        return [i if isinstance(i, str) else {"id": i.get("id"), "texto": i.get("texto")} for i in d[campo]]
    if campo_texto in d:
        return dom.linhas(d[campo_texto])
    return None


def _serializar(db, ps: list[Playbook]) -> list[PlaybookOut]:
    if not ps:
        return []
    funis = sv.nomes_funis(db, (p.funil_id for p in ps))
    etapas = sv.nomes_etapas(db, (p.etapa_id for p in ps))
    versoes = {v.playbook_id: v for v in db.scalars(select(PlaybookVersao).where(
        PlaybookVersao.playbook_id.in_([p.id for p in ps])))
               if v.versao == next(x.versao for x in ps if x.id == v.playbook_id)}
    users = sv.nomes_usuarios(db, [p.responsavel_id for p in ps] + [v.autor_id for v in versoes.values()])
    ids = [p.id for p in ps]
    apls = dict(db.execute(select(PlaybookVersao.playbook_id, func.count(PlaybookAplicacao.id))
                           .join(PlaybookAplicacao, PlaybookAplicacao.playbook_versao_id == PlaybookVersao.id)
                           .where(PlaybookVersao.playbook_id.in_(ids)).group_by(PlaybookVersao.playbook_id)).all())
    tarefas: dict[int, list[int]] = {}
    for pid, n, pend in db.execute(
            select(PlaybookVersao.playbook_id, func.count(Atividade.id),
                   func.sum(case((Atividade.status == "pendente", 1), else_=0)))
            .join(Atividade, Atividade.playbook_versao_id == PlaybookVersao.id)
            .where(PlaybookVersao.playbook_id.in_(ids)).group_by(PlaybookVersao.playbook_id)).all():
        tarefas[pid] = [n or 0, int(pend or 0)]
    abertas = dict(((f, e), n) for f, e, n in db.execute(
        select(Oportunidade.funil_id, Oportunidade.etapa_id, func.count()).where(Oportunidade.resultado == "aberta")
        .group_by(Oportunidade.funil_id, Oportunidade.etapa_id)).all())
    out = []
    for p in ps:
        v = versoes.get(p.id)
        t = tarefas.get(p.id, [0, 0])
        out.append(PlaybookOut.model_validate(p).model_copy(update={
            "funil_nome": funis.get(p.funil_id), "etapa_nome": etapas.get(p.etapa_id),
            "responsavel_nome": users.get(p.responsavel_id),
            "perguntas": [ItemRoteiro(**i) for i in (v.perguntas if v else [])],
            "criterios": [ItemRoteiro(**i) for i in (v.criterios if v else [])],
            "proxima_acao": p.proxima_acao_padrao, "situacao": "ativo" if p.ativo else "pausado",
            "versao_atual_id": v.id if v else None, "versao_autor_id": v.autor_id if v else None, "versao_autor_nome": users.get(v.autor_id) if v else None,
            "versao_criada_em": v.criado_em if v else None,
            "uso": UsoPlaybookOut(oportunidades_na_etapa=abertas.get((p.funil_id, p.etapa_id), 0),
                                  aplicacoes=apls.get(p.id, 0), tarefas=t[0], tarefas_pendentes=t[1]),
        }))
    return out


def _conferir_responsavel(db, responsavel_id: int | None) -> None:
    if responsavel_id is None:
        return
    u = db.get(Usuario, responsavel_id)
    if u is None or not u.ativo:
        raise RegraViolada("Responsável pelo conteúdo não encontrado ou inativo.")


def _validar(db, *, nome, funil_id, etapa_id, objetivo, criterios, proxima_acao, responsavel_id) -> None:
    if funil_id is not None and db.get(Funil, funil_id) is None:
        raise RegraViolada("Funil não encontrado.")
    etapa = db.get(Etapa, etapa_id) if etapa_id is not None else None
    if etapa_id is not None and etapa is None:
        raise RegraViolada("Etapa não encontrada.")
    dom.validar_playbook(dom.DadosPlaybook(nome=nome, funil_id=funil_id, etapa_id=etapa_id, objetivo=objetivo,
                                           criterios=criterios, proxima_acao=proxima_acao,
                                           responsavel_id=responsavel_id),
                         etapa_do_funil=etapa is None or etapa.funil_id == funil_id)
    _conferir_responsavel(db, responsavel_id)


@router.get("/playbooks", response_model=list[PlaybookOut])
def listar_playbooks(ctx: Ctx, q: str | None = None, funil_id: int | None = None, etapa_id: int | None = None,
                     incluir_inativos: bool = False):
    """Cards do catálogo. Por padrão só os ativos; `incluir_inativos=true` traz também os pausados."""
    consulta = select(Playbook)
    if not incluir_inativos:
        consulta = consulta.where(Playbook.ativo.is_(True))
    if funil_id:
        consulta = consulta.where(Playbook.funil_id == funil_id)
    if etapa_id:
        consulta = consulta.where(Playbook.etapa_id == etapa_id)
    if q and q.strip():
        consulta = consulta.where(func.lower(Playbook.nome).like(f"%{q.strip().lower()}%"))
    return _serializar(ctx.db, list(ctx.db.scalars(consulta.order_by(Playbook.nome, Playbook.id))))


@router.get("/playbooks/{playbook_id}", response_model=PlaybookOut)
def obter_playbook(playbook_id: int, ctx: Ctx):
    return _serializar(ctx.db, [sv.obter(ctx, Playbook, playbook_id, NAO_ENCONTRADO, responsavel=None)])[0]


@router.get("/playbooks/{playbook_id}/versoes", response_model=list[PlaybookVersaoOut])
def versoes_playbook(playbook_id: int, ctx: Ctx):
    """Todas as versões publicadas (imutáveis), da mais nova para a mais antiga."""
    p = sv.obter(ctx, Playbook, playbook_id, NAO_ENCONTRADO, responsavel=None)
    vs = list(ctx.db.scalars(select(PlaybookVersao).where(PlaybookVersao.playbook_id == p.id)
                             .order_by(PlaybookVersao.versao.desc())))
    funis = sv.nomes_funis(ctx.db, (v.funil_id for v in vs))
    etapas = sv.nomes_etapas(ctx.db, (v.etapa_id for v in vs))
    autores = sv.nomes_usuarios(ctx.db, (v.autor_id for v in vs))
    return [PlaybookVersaoOut.model_validate(v).model_copy(update={
        "funil_nome": funis.get(v.funil_id), "etapa_nome": etapas.get(v.etapa_id), "autor_nome": autores.get(v.autor_id),
        "atual": v.versao == p.versao}) for v in vs]


@router.post("/playbooks", response_model=PlaybookOut, status_code=201)
def criar_playbook(dados: PlaybookCriar, ctx: Ctx):
    db = ctx.db
    d = dados.model_dump(exclude_unset=True)
    perguntas = dom.normalizar_itens(_itens_de(d, "perguntas", "perguntas_discovery"), "p", o_que="pergunta")
    criterios = dom.normalizar_itens(_itens_de(d, "criterios", "criterios_avanco"), "c", o_que="critério")
    proxima = (dados.proxima_acao if dados.proxima_acao is not None else dados.proxima_acao_padrao) or ""
    responsavel_id = dados.responsavel_id if dados.responsavel_id is not None else ctx.usuario.id
    _validar(db, nome=dados.nome, funil_id=dados.funil_id, etapa_id=dados.etapa_id, objetivo=dados.objetivo,
             criterios=criterios, proxima_acao=proxima, responsavel_id=responsavel_id)
    if dados.ativo:
        spb.conferir_conflito(db, playbook_id=None, funil_id=dados.funil_id, etapa_id=dados.etapa_id)
    p = Playbook(nome=dados.nome.strip(), funil_id=dados.funil_id, etapa_id=dados.etapa_id,
                 objetivo=dados.objetivo.strip(), perguntas_discovery=dom.texto_dos_itens(perguntas) or None,
                 criterios_avanco=dom.texto_dos_itens(criterios), objecoes=(dados.objecoes or "").strip() or None,
                 proxima_acao_padrao=proxima.strip(), responsavel_id=responsavel_id, ativo=dados.ativo, versao=1)
    db.add(p)
    db.flush()
    v = spb.publicar_versao(db, p, perguntas=perguntas, criterios=criterios, autor_id=ctx.usuario.id)
    ctx.auditar("playbook.criar", "playbook", p.id, descricao=f"{p.nome} · versão 1",
                depois={**audit.snapshot(p), "versao_id": v.id, "perguntas": perguntas, "criterios": criterios})
    db.commit()
    return _serializar(db, [p])[0]


@router.patch("/playbooks/{playbook_id}", response_model=PlaybookOut)
def atualizar_playbook(playbook_id: int, dados: PlaybookAtualizar, ctx: Ctx):
    """Grava só o enviado. Conteúdo, vínculo ou orientação alterados → nova versão (tarefas e aplicações já criadas
    preservam a versão atribuída). Ativar (ou mudar o vínculo de um ativo) confere o conflito antes de salvar."""
    db = ctx.db
    p = sv.obter(ctx, Playbook, playbook_id, NAO_ENCONTRADO, responsavel=None)
    d = dados.model_dump(exclude_unset=True)
    for campo in ("nome", "objetivo", "ativo"):
        if campo in d and d[campo] is None:
            d.pop(campo)
    v = spb.versao_atual(db, p)
    atual = {"nome": p.nome, "funil_id": p.funil_id, "etapa_id": p.etapa_id, "objetivo": p.objetivo,
             "perguntas": list(v.perguntas) if v else dom.normalizar_itens(dom.linhas(p.perguntas_discovery), "p"),
             "criterios": list(v.criterios) if v else dom.normalizar_itens(dom.linhas(p.criterios_avanco), "c"),
             "objecoes": p.objecoes, "proxima_acao": p.proxima_acao_padrao}
    novo: dict = {}
    for campo in ("nome", "funil_id", "etapa_id", "objetivo", "objecoes"):
        if campo in d:
            novo[campo] = d[campo].strip() if isinstance(d[campo], str) else d[campo]
    if "proxima_acao" in d or "proxima_acao_padrao" in d:
        novo["proxima_acao"] = ((d["proxima_acao"] if "proxima_acao" in d else d["proxima_acao_padrao"]) or "").strip()
    if "funil_id" in novo and "etapa_id" not in novo and novo["funil_id"] != p.funil_id:
        novo["etapa_id"] = None  # trocou o funil: a etapa precisa ser escolhida de novo
    perg = _itens_de(d, "perguntas", "perguntas_discovery")
    if perg is not None:
        novo["perguntas"] = dom.normalizar_itens(perg, "p", ids_usados=spb.ids_usados(db, p.id, "perguntas"),
                                                 o_que="pergunta")
    crit = _itens_de(d, "criterios", "criterios_avanco")
    if crit is not None:
        novo["criterios"] = dom.normalizar_itens(crit, "c", ids_usados=spb.ids_usados(db, p.id, "criterios"),
                                                 o_que="critério")
    final = {**atual, **novo}
    responsavel_id = d.get("responsavel_id") or p.responsavel_id or ctx.usuario.id
    _validar(db, nome=final["nome"], funil_id=final["funil_id"], etapa_id=final["etapa_id"],
             objetivo=final["objetivo"], criterios=final["criterios"], proxima_acao=final["proxima_acao"],
             responsavel_id=responsavel_id)
    ativo = d.get("ativo", p.ativo)
    if ativo and (not p.ativo or final["funil_id"] != p.funil_id or final["etapa_id"] != p.etapa_id):
        spb.conferir_conflito(db, playbook_id=p.id, funil_id=final["funil_id"], etapa_id=final["etapa_id"])
    alterados = dom.campos_alterados(atual, novo)
    antes = {**audit.snapshot(p), "perguntas": atual["perguntas"], "criterios": atual["criterios"]}
    p.nome, p.funil_id, p.etapa_id, p.objetivo = final["nome"], final["funil_id"], final["etapa_id"], final["objetivo"]
    p.objecoes = final["objecoes"] or None
    p.proxima_acao_padrao = final["proxima_acao"]
    p.perguntas_discovery = dom.texto_dos_itens(final["perguntas"]) or None
    p.criterios_avanco = dom.texto_dos_itens(final["criterios"])
    p.responsavel_id = responsavel_id
    p.ativo = ativo
    nova_versao = None
    if alterados or v is None:
        p.versao = (p.versao or 0) + 1 if v is not None else (p.versao or 1)
        nova_versao = spb.publicar_versao(db, p, perguntas=final["perguntas"], criterios=final["criterios"],
                                          autor_id=ctx.usuario.id)
    depois = {**audit.snapshot(p), "perguntas": final["perguntas"], "criterios": final["criterios"]}
    a, dd = audit.diff(antes, depois)
    if a or dd:
        descricao = p.nome + (f" · nova versão {p.versao} ({', '.join(alterados)})" if nova_versao and alterados
                              else "")
        acao = "playbook.atualizar" if alterados or "ativo" not in dd else (
            "playbook.ativar" if p.ativo else "playbook.pausar")
        ctx.auditar(acao, "playbook", p.id, descricao=descricao, antes=a, depois=dd)
    db.commit()
    return _serializar(db, [p])[0]


# ================================================================================================ T05 — card da etapa
def _consulta(apl: PlaybookAplicacao | None, nomes: dict[int, str]) -> ConsultaOut:
    if apl is None:
        return ConsultaOut(situacao="pendente")
    return ConsultaOut(situacao=dom.situacao_consulta(apl.confirmada_em is not None), confirmada_em=apl.confirmada_em,
                       confirmada_por_id=apl.confirmada_por_id,
                       confirmada_por_nome=nomes.get(apl.confirmada_por_id), origem=apl.confirmacao_origem)


def _roteiro(db, v: PlaybookVersao, completo: bool = False) -> RoteiroResumoOut:
    p = db.get(Playbook, v.playbook_id)
    atual = p.versao
    base = dict(playbook_id=p.id, nome=v.nome, versao=v.versao, versao_id=v.id, funil_id=v.funil_id,
                funil_nome=sv.nomes_funis(db, [v.funil_id]).get(v.funil_id), etapa_id=v.etapa_id,
                etapa_nome=sv.nomes_etapas(db, [v.etapa_id]).get(v.etapa_id), objetivo=v.objetivo,
                situacao="ativo" if p.ativo else "pausado", versao_atual=atual,
                original=dom.orientacao_original(versao_atribuida=v.versao, versao_atual=atual, playbook_ativo=p.ativo))
    if completo:
        return RoteiroCompletoOut(**base, perguntas=v.perguntas or [], criterios=v.criterios or [],
                                  objecoes=v.objecoes, proxima_acao=v.proxima_acao)
    return RoteiroResumoOut(**base)


def _tarefas_out(db, ats: list[Atividade]) -> list[TarefaVinculoOut]:
    nomes = sv.nomes_usuarios(db, (a.responsavel_id for a in ats))
    return [TarefaVinculoOut(id=a.id, assunto=a.assunto, tipo=a.tipo, responsavel_id=a.responsavel_id,
                             responsavel_nome=nomes.get(a.responsavel_id), prazo=a.prazo, status=a.status,
                             exige_consulta=a.exige_consulta, fluxo_execucao_id=a.fluxo_execucao_id) for a in ats]


def _tarefas_da_aplicacao(db, apl_id: int) -> list[Atividade]:
    """Pendentes primeiro, depois as mais recentes."""
    return list(db.scalars(select(Atividade).where(Atividade.playbook_aplicacao_id == apl_id)
                           .order_by(Atividade.status.desc(), Atividade.id.desc())))


def _workflow(db, execucao_id: int | None) -> WorkflowVinculoOut | None:
    if execucao_id is None:
        return None
    from app.modules.orquestracao.models import Fluxo, FluxoExecucao, FluxoVersao

    ex = db.get(FluxoExecucao, execucao_id)
    if ex is None:
        return None
    fv = db.get(FluxoVersao, ex.fluxo_versao_id)
    f = db.get(Fluxo, ex.fluxo_id)
    return WorkflowVinculoOut(execucao_id=ex.id, fluxo_id=ex.fluxo_id, fluxo_nome=(fv.nome if fv else None) or
                              (f.nome if f else None), versao=fv.versao if fv else None, situacao=ex.situacao)


def _execucao_da_entrada(db, op: Oportunidade, entrada: OportunidadeEtapaEntrada | None) -> int | None:
    if entrada is None:
        return None
    from app.modules.orquestracao.models import FluxoExecucao

    return db.scalar(select(FluxoExecucao.id).where(
        FluxoExecucao.objeto_tipo == "oportunidade", FluxoExecucao.objeto_id == op.id,
        FluxoExecucao.ocorrencia == entrada.ocorrencia, FluxoExecucao.teste.is_(False))
        .order_by(FluxoExecucao.id.desc()).limit(1))


def _mantenedores(db) -> list[PessoaRefOut]:
    """Quem pode criar/configurar roteiros (comercial.recursos.editar ou administrador)."""
    us = db.scalars(select(Usuario).where(Usuario.ativo.is_(True)).order_by(Usuario.nome))
    return [PessoaRefOut(id=u.id, nome=u.nome) for u in us if u.pode("comercial.recursos.editar")]


@router.get("/oportunidades/{op_id}/playbook", response_model=PlaybookEtapaOut)
def playbook_da_etapa(op_id: int, ctx: Ctx):
    """Card "Playbook da etapa" (T05). Abrir a ficha NÃO cria execução, aplicação nem roteiro."""
    db = ctx.db
    op = sv.obter_oportunidade(ctx, op_id)
    apl, versao = spb.resolver_contexto(db, op)
    entrada = spb.entrada_atual(db, op)
    nomes_funil = sv.nomes_funis(db, [op.funil_id])
    nomes_etapa = sv.nomes_etapas(db, [op.etapa_id])
    total_apls = db.scalar(select(func.count()).select_from(PlaybookAplicacao).where(
        PlaybookAplicacao.oportunidade_id == op.id)) or 0
    tarefa = None
    execucao_id = None
    if apl is not None:
        ts = _tarefas_da_aplicacao(db, apl.id)
        tarefa = ts[0] if ts else None
        execucao_id = next((t.fluxo_execucao_id for t in ts if t.fluxo_execucao_id), None)
    if execucao_id is None:
        execucao_id = _execucao_da_entrada(db, op, entrada)
    if tarefa is None and execucao_id is not None:
        tarefa = db.scalar(select(Atividade).where(Atividade.fluxo_execucao_id == execucao_id)
                           .order_by(Atividade.status.desc(), Atividade.id.desc()).limit(1))
    nomes = sv.nomes_usuarios(db, [apl.confirmada_por_id] if apl else [])
    criterios = dom.contar_criterios(versao.criterios if versao else [], apl.criterios_marcados if apl else [])
    pode_criar = ctx.pode("comercial.recursos.editar")
    return PlaybookEtapaOut(
        oportunidade_id=op.id, encerrada=op.resultado != "aberta", funil_id=op.funil_id,
        funil_nome=nomes_funil.get(op.funil_id), etapa_id=op.etapa_id, etapa_nome=nomes_etapa.get(op.etapa_id),
        situacao="com_roteiro" if versao is not None else "sem_roteiro",
        playbook=_roteiro(db, versao) if versao is not None else None,
        aplicacao_id=apl.id if apl else None, consulta=_consulta(apl, nomes),
        criterios=CriteriosContagemOut(feitos=criterios[0], total=criterios[1]),
        workflow=_workflow(db, execucao_id), tarefa=_tarefas_out(db, [tarefa])[0] if tarefa else None,
        pode_criar_roteiro=pode_criar and versao is None, mantenedores=[] if pode_criar else _mantenedores(db),
        historico_qtd=total_apls - (1 if apl is not None else 0))


@router.get("/oportunidades/{op_id}/playbook/historico", response_model=list[HistoricoRoteiroOut])
def historico_playbook(op_id: int, ctx: Ctx):
    """Consultas anteriores da oportunidade (todas as etapas e versões), da mais recente para a mais antiga."""
    db = ctx.db
    op = sv.obter_oportunidade(ctx, op_id)
    apls = list(db.scalars(select(PlaybookAplicacao).where(PlaybookAplicacao.oportunidade_id == op.id)
                           .order_by(PlaybookAplicacao.id.desc())))
    entrada = spb.entrada_atual(db, op)
    versoes = {v.id: v for v in db.scalars(select(PlaybookVersao).where(
        PlaybookVersao.id.in_({a.playbook_versao_id for a in apls})))} if apls else {}
    entradas = {e.id: e for e in db.scalars(select(OportunidadeEtapaEntrada).where(
        OportunidadeEtapaEntrada.id.in_({a.entrada_id for a in apls if a.entrada_id})))} if apls else {}
    funis = sv.nomes_funis(db, (v.funil_id for v in versoes.values()))
    etapas = sv.nomes_etapas(db, [v.etapa_id for v in versoes.values()] + [e.etapa_id for e in entradas.values()])
    nomes = sv.nomes_usuarios(db, (a.confirmada_por_id for a in apls))
    out = []
    for a in apls:
        v = versoes[a.playbook_versao_id]
        e = entradas.get(a.entrada_id)
        feitos, total = dom.contar_criterios(v.criterios, a.criterios_marcados)
        etapa_id = e.etapa_id if e else v.etapa_id
        out.append(HistoricoRoteiroOut(
            aplicacao_id=a.id, playbook_id=v.playbook_id, playbook_nome=v.nome, versao=v.versao,
            funil_nome=funis.get(v.funil_id), etapa_id=etapa_id, etapa_nome=etapas.get(etapa_id),
            entrou_em=e.entrou_em if e else None, etapa_atual=entrada is not None and a.entrada_id == entrada.id,
            consulta=_consulta(a, nomes), criterios=CriteriosContagemOut(feitos=feitos, total=total),
            respostas_qtd=len(a.respostas or {}), tarefas=_tarefas_out(db, _tarefas_da_aplicacao(db, a.id)),
            atualizado_em=a.atualizado_em))
    return out


# ================================================================================================ T06 — aplicação
def _obter_aplicacao(ctx: Ctx, apl_id: int) -> tuple[PlaybookAplicacao, Oportunidade]:
    apl = ctx.db.get(PlaybookAplicacao, apl_id)
    if apl is None:
        raise HTTPException(404, APLICACAO_NAO_ENCONTRADA)
    op = ctx.db.get(Oportunidade, apl.oportunidade_id)
    if op is None or not ctx.pode_acessar(op.responsavel_id):
        raise HTTPException(404, APLICACAO_NAO_ENCONTRADA)
    return apl, op


def aplicacao_out(db, apl: PlaybookAplicacao, op: Oportunidade, atividade: Atividade | None = None) -> AplicacaoOut:
    v = db.get(PlaybookVersao, apl.playbook_versao_id)
    entrada = db.get(OportunidadeEtapaEntrada, apl.entrada_id) if apl.entrada_id else None
    atual = spb.entrada_atual(db, op)
    etapa_atual = (atual is not None and apl.entrada_id == atual.id) or (
        atual is None and entrada is None and v.etapa_id == op.etapa_id)
    tarefas = _tarefas_da_aplicacao(db, apl.id)
    resp_ativ = atividade or next((t for t in tarefas if t.status == "pendente"), None)
    responsavel_id = resp_ativ.responsavel_id if resp_ativ else op.responsavel_id
    etapa_id = entrada.etapa_id if entrada else v.etapa_id
    etapas = sv.nomes_etapas(db, [etapa_id, op.etapa_id])
    nomes = sv.nomes_usuarios(db, [responsavel_id, apl.confirmada_por_id])
    p = db.get(Playbook, v.playbook_id)
    feitos, total = dom.contar_criterios(v.criterios, apl.criterios_marcados)
    aviso_etapa = None
    if not etapa_atual:
        aviso_etapa = ("Este roteiro pertence à etapa da tarefa original. A oportunidade agora está em "
                       f"{etapas.get(op.etapa_id) or 'outra etapa'}.")
    return AplicacaoOut(
        id=apl.id, revisao=apl.revisao, oportunidade_id=op.id, oportunidade_titulo=op.titulo,
        oportunidade_aberta=op.resultado == "aberta", empresa_id=op.empresa_id,
        empresa_nome=sv.nomes_empresas(db, [op.empresa_id]).get(op.empresa_id),
        funil_id=entrada.funil_id if entrada else v.funil_id,
        funil_nome=sv.nomes_funis(db, [entrada.funil_id if entrada else v.funil_id]).get(
            entrada.funil_id if entrada else v.funil_id),
        etapa_id=etapa_id, etapa_nome=etapas.get(etapa_id), etapa_atual_nome=etapas.get(op.etapa_id),
        etapa_atual=etapa_atual, aviso_etapa=aviso_etapa, entrada_id=apl.entrada_id,
        entrou_em=entrada.entrou_em if entrada else None, responsavel_id=responsavel_id,
        responsavel_nome=nomes.get(responsavel_id), playbook=_roteiro(db, v, completo=True),
        aviso_original=dom.aviso_original(versao_atribuida=v.versao, versao_atual=p.versao,
                                          playbook_ativo=p.ativo),
        respostas=apl.respostas or {}, criterios_marcados=list(apl.criterios_marcados or []),
        observacoes=apl.observacoes, criterios_contagem=CriteriosContagemOut(feitos=feitos, total=total),
        consulta=_consulta(apl, nomes), tarefas=_tarefas_out(db, tarefas), atualizado_em=apl.atualizado_em)


@router.get("/playbook-aplicacoes/{aplicacao_id}", response_model=AplicacaoOut)
def obter_aplicacao(aplicacao_id: int, ctx: Ctx):
    apl, op = _obter_aplicacao(ctx, aplicacao_id)
    return aplicacao_out(ctx.db, apl, op)


@router.post("/playbook-aplicacoes/contexto", response_model=AplicacaoOut)
def aplicacao_do_contexto(dados: AplicacaoContextoIn, ctx: Ctx):
    """Obter-ou-criar a aplicação. Pela tarefa: a aplicação ATRIBUÍDA à tarefa (versão original, mesmo que o catálogo
    tenha mudado ou pausado). Pela oportunidade: entrada atual + versão ativa (a mesma que a tarefa do fluxo usa)."""
    db = ctx.db
    atividade = None
    criada = False
    if dados.atividade_id is not None:
        atividade = sv.obter(ctx, Atividade, dados.atividade_id, "Atividade não encontrada.", visao="atividades")
        if atividade.playbook_aplicacao_id is None and atividade.playbook_versao_id is None:
            raise RegraViolada("Esta tarefa não tem roteiro de apoio indicado.")
        if atividade.oportunidade_id is None:
            raise RegraViolada("A tarefa não está vinculada a uma oportunidade.")
        op = db.get(Oportunidade, atividade.oportunidade_id)
        if op is None or not ctx.pode_acessar(op.responsavel_id):
            raise HTTPException(404, sv.NAO_ENCONTRADA)
        if atividade.playbook_aplicacao_id is not None:
            apl = db.get(PlaybookAplicacao, atividade.playbook_aplicacao_id)
        else:  # tarefa com versão atribuída e sem aplicação: cria no contexto da entrada atual
            apl = spb.obter_ou_criar_aplicacao(db, op, spb.entrada_para_aplicacao(db, op, ctx.usuario.id),
                                               db.get(PlaybookVersao, atividade.playbook_versao_id))
            atividade.playbook_aplicacao_id = apl.id
            criada = True
    elif dados.oportunidade_id is not None:
        op = sv.obter_oportunidade(ctx, dados.oportunidade_id)
        criada = spb.resolver_contexto(db, op)[0] is None
        apl = spb.obter_ou_criar_do_contexto(db, op, ctx.usuario.id)
    else:
        raise RegraViolada("Informe a oportunidade ou a tarefa do roteiro.")
    if criada:
        ctx.auditar("playbook_aplicacao.abrir", "playbook_aplicacao", apl.id,
                    descricao=f"Roteiro aberto na oportunidade {op.titulo}",
                    depois={"oportunidade_id": op.id, "entrada_id": apl.entrada_id,
                            "playbook_versao_id": apl.playbook_versao_id, "atividade_id": dados.atividade_id})
        db.commit()
    return aplicacao_out(db, apl, op, atividade)


def _conflito(ctx: Ctx, apl: PlaybookAplicacao, op: Oportunidade) -> JSONResponse:
    return JSONResponse(status_code=409, content={
        "detail": MSG_REVISAO, "atual": jsonable_encoder(aplicacao_out(ctx.db, apl, op))})


def _aplicar_preenchimento(apl: PlaybookAplicacao, v: PlaybookVersao, d: dict) -> None:
    if "respostas" in d and d["respostas"] is not None:
        respostas = dict(apl.respostas or {})
        for pid, texto in d["respostas"].items():
            respostas[pid] = texto
        apl.respostas = dom.validar_respostas(v.perguntas, respostas)
    if "criterios_marcados" in d and d["criterios_marcados"] is not None:
        apl.criterios_marcados = dom.validar_criterios_marcados(v.criterios, d["criterios_marcados"])
    if "observacoes" in d:
        apl.observacoes = dom.validar_observacoes(d["observacoes"])


def _snapshot_apl(apl: PlaybookAplicacao) -> dict:
    return {"respostas": dict(apl.respostas or {}), "criterios_marcados": list(apl.criterios_marcados or []),
            "observacoes": apl.observacoes,
            "confirmada_em": apl.confirmada_em.isoformat() if apl.confirmada_em else None,
            "confirmada_por_id": apl.confirmada_por_id, "confirmacao_origem": apl.confirmacao_origem,
            "revisao": apl.revisao}


@router.put("/playbook-aplicacoes/{aplicacao_id}", response_model=AplicacaoOut,
            responses={409: {"description": "A aplicação mudou: `{detail, atual: AplicacaoOut}`"}})
def salvar_aplicacao(aplicacao_id: int, dados: AplicacaoSalvarIn, ctx: Ctx):
    """Salva respostas, critérios e observações (só os enviados). A consulta continua como estava (não confirma)."""
    apl, op = _obter_aplicacao(ctx, aplicacao_id)
    if not dom.revisao_confere(apl.revisao, dados.revisao):
        return _conflito(ctx, apl, op)
    v = ctx.db.get(PlaybookVersao, apl.playbook_versao_id)
    antes = _snapshot_apl(apl)
    _aplicar_preenchimento(apl, v, dados.model_dump(exclude_unset=True))
    apl.revisao += 1
    a, d = audit.diff(antes, _snapshot_apl(apl))
    ctx.auditar("playbook_aplicacao.salvar", "playbook_aplicacao", apl.id,
                descricao=f"Respostas do roteiro {v.nome} v{v.versao} · {op.titulo}", antes=a, depois=d)
    ctx.db.commit()
    return aplicacao_out(ctx.db, apl, op)


def _registrar_no_fluxo(db, apl: PlaybookAplicacao, usuario_id: int) -> None:
    """Reflete a confirmação no histórico das execuções de workflow das tarefas desta aplicação."""
    from app.modules.orquestracao.models import FluxoExecucao

    ids = {t.fluxo_execucao_id for t in _tarefas_da_aplicacao(db, apl.id) if t.fluxo_execucao_id}
    for ex in db.scalars(select(FluxoExecucao).where(FluxoExecucao.id.in_(ids))) if ids else []:
        ex.historico = [*(ex.historico or []), {
            "quando": agora().isoformat(), "usuario_id": usuario_id, "acao": "consulta_confirmada", "de": None,
            "para": None, "motivo": None, "aplicacao_id": apl.id}]


@router.post("/playbook-aplicacoes/{aplicacao_id}/confirmar", response_model=AplicacaoOut,
             responses={409: {"description": "A aplicação mudou: `{detail, atual: AplicacaoOut}`"}})
def confirmar_consulta(aplicacao_id: int, dados: AplicacaoConfirmarIn, ctx: Ctx):
    """Salva o preenchimento enviado e registra a confirmação (usuário autenticado, horário, versão, origem).
    Não marca critérios: consulta e cumprimento dos critérios são informações distintas."""
    db = ctx.db
    apl, op = _obter_aplicacao(ctx, aplicacao_id)
    if not dom.revisao_confere(apl.revisao, dados.revisao):
        return _conflito(ctx, apl, op)
    v = db.get(PlaybookVersao, apl.playbook_versao_id)
    antes = _snapshot_apl(apl)
    d = dados.model_dump(exclude_unset=True)
    _aplicar_preenchimento(apl, v, d)
    apl.confirmada_em = agora()
    apl.confirmada_por_id = ctx.usuario.id
    apl.confirmacao_origem = dom.validar_origem(dados.origem)
    apl.revisao += 1
    feitos, total = dom.contar_criterios(v.criterios, apl.criterios_marcados)
    sv.registrar_evento(db, op.id, "playbook", f"Consulta ao playbook {v.nome} (versão {v.versao}) confirmada por "
                        f"{ctx.usuario.nome} · {feitos} de {total} critérios preenchidos", ctx.usuario.id)
    _registrar_no_fluxo(db, apl, ctx.usuario.id)
    a, dd = audit.diff(antes, _snapshot_apl(apl))
    ctx.auditar("playbook_aplicacao.confirmar", "playbook_aplicacao", apl.id,
                descricao=f"Consulta confirmada: {v.nome} v{v.versao} · {op.titulo} (origem: {apl.confirmacao_origem})",
                antes=a, depois={**dd, "playbook_versao_id": v.id})
    db.commit()
    return aplicacao_out(db, apl, op)


@router.post("/playbook-aplicacoes/{aplicacao_id}/proxima-atividade", response_model=ProximaAtividadeOut)
def preparar_proxima_atividade(aplicacao_id: int, ctx: Ctx):
    """Rascunho da próxima atividade a partir do roteiro (assunto = próxima ação sugerida). NADA é gravado: a
    atividade só existe quando a pessoa confirma o formulário (POST /comercial/atividades)."""
    db = ctx.db
    apl, op = _obter_aplicacao(ctx, aplicacao_id)
    if op.resultado != "aberta":
        raise RegraViolada("A oportunidade está encerrada: reabra-a para planejar a próxima atividade.")
    v = db.get(PlaybookVersao, apl.playbook_versao_id)
    atual = spb.entrada_atual(db, op)
    etapa_atual = (atual is not None and apl.entrada_id == atual.id) or atual is None
    ref = sv.hoje()
    prazo = ref + timedelta(days=1)
    while prazo.weekday() >= 5:  # próximo dia útil (seg–sex)
        prazo += timedelta(days=1)
    nomes = sv.nomes_usuarios(db, [op.responsavel_id])
    return ProximaAtividadeOut(
        assunto=(v.proxima_acao or "Combinar o próximo passo com o cliente").strip()[:200], tipo="reuniao",
        responsavel_id=op.responsavel_id, responsavel_nome=nomes.get(op.responsavel_id), empresa_id=op.empresa_id,
        empresa_nome=db.get(Empresa, op.empresa_id).nome if op.empresa_id else None, oportunidade_id=op.id,
        oportunidade_titulo=op.titulo, objetivo=v.objetivo, prazo=prazo, hora_inicio=time(10, 0),
        hora_fim=time(10, 30), participantes_ids=[op.contato_id] if op.contato_id else [],
        playbook_aplicacao_id=apl.id, playbook_versao_id=v.id,
        oportunidade_carimbo=dom.carimbo_proxima_acao(proxima_acao=op.proxima_acao,
                                                      proxima_acao_prazo=op.proxima_acao_prazo,
                                                      etapa_id=op.etapa_id, entrada_id=atual.id if atual else None),
        etapa_atual=etapa_atual,
        aviso=None if etapa_atual else ("Este roteiro é de uma etapa anterior: a atividade será salva sem alterar a "
                                        "próxima ação da etapa atual."))
