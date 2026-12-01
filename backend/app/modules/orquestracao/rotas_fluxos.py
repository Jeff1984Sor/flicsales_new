"""Fluxos de trabalho (Núcleo › Fluxos de trabalho, T01–T03): definição em rascunho/ativo/pausado, conferência com
conflitos, versões, pendências, histórico, execução com decisão humana e entradas de teste (simulação sem gravar).

| Rota | Permissão (+ checagem na rota) |
|---|---|
| GET  /orquestracao/fluxos[?aplicacao=]          | orquestracao.fluxos.ver (só fluxos dos módulos que o usuário vê) |
| GET  /orquestracao/fluxos/modelos · /opcoes     | orquestracao.fluxos.ver |
| GET  /orquestracao/fluxos/pendencias            | orquestracao.fluxos.ver (execuções dos módulos visíveis) |
| GET  /orquestracao/fluxos/execucoes[/{id}]      | orquestracao.fluxos.ver |
| POST /orquestracao/fluxos/execucoes/{id}/decidir| orquestracao.fluxos.ver + ser o responsável atual (ou administrador) |
| POST /orquestracao/fluxos/conferir · /simular   | orquestracao.fluxos.editar (+ configurar a aplicação) — nada é gravado |
| POST /orquestracao/fluxos · PATCH /{id} · POST /{id}/ativar|pausar | orquestracao.fluxos.editar + configurar a(s) área(s) |

Configurar a área: Comercial = `comercial.recursos.editar`; Financeiro = `financeiro.cadastros.editar`; Geral = os dois.
"""

from datetime import date, datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core import audit
from app.core.db import agora
from app.core.deps import Ctx
from app.core.permissoes import adicionar_regras
from app.core.schemas import Pagina
from app.domain import RegraViolada
from app.domain import fluxos as dom
from app.modules.comercial.models import Atividade, Etapa, Funil, Playbook
from app.modules.orquestracao import fluxos_servico as srv
from app.modules.orquestracao.models import Fluxo, FluxoExecucao, FluxoVersao

# decidir é do RESPONSÁVEL designado (que pode não configurar fluxos): basta ver; a rota confere quem decide
adicionar_regras([("POST", r"/orquestracao/fluxos/execucoes/\d+/decidir$", "orquestracao.fluxos.ver")])

router = APIRouter(prefix="/fluxos")

CONFIGURAR_AREA = {"comercial": "comercial.recursos.editar", "financeiro": "financeiro.cadastros.editar"}


# ------------------------------------------------------------------------------------------------ schemas
class FluxoIn(BaseModel):
    nome: str = Field(max_length=150)
    modelo: Literal["revisao", "aprovacao", "distribuicao", "tarefa"]
    aplicacao: Literal["comercial", "financeiro", "geral"]
    config: dict[str, Any] = Field(default_factory=dict)


class FluxoPatch(BaseModel):
    nome: str | None = Field(default=None, max_length=150)
    modelo: Literal["revisao", "aprovacao", "distribuicao", "tarefa"] | None = None
    aplicacao: Literal["comercial", "financeiro", "geral"] | None = None
    config: dict[str, Any] | None = None


class ConferirIn(FluxoIn):
    fluxo_id: int | None = None


class FluxoOut(BaseModel):
    id: int
    nome: str
    modelo: str
    modelo_rotulo: str
    aplicacao: str
    aplicacao_rotulo: str
    situacao: str
    config: dict[str, Any]
    versao: int
    autor_id: int | None
    autor_nome: str | None
    ativado_em: datetime | None
    criado_em: datetime
    atualizado_em: datetime
    frase: dict[str, Any]
    pendencias: int
    execucoes: int
    pode_configurar: bool


class Indicadores(BaseModel):
    fluxos_ativos: int
    pendencias_humanas: int
    registros_distribuidos: int
    tarefas_geradas: int


class ListaFluxos(BaseModel):
    itens: list[FluxoOut]
    indicadores: Indicadores
    pode_criar: dict[str, bool]


class ConflitoOut(BaseModel):
    fluxo_id: int | None
    fluxo_nome: str
    modulo: str
    motivo: str
    mensagem: str


class ConferirOut(BaseModel):
    valido: bool
    erro: str | None
    config: dict[str, Any] | None
    frase: dict[str, Any] | None
    conflitos: list[ConflitoOut]
    pode_ativar: bool


class TarefaOut(BaseModel):
    id: int
    assunto: str
    modulo: str
    responsavel_id: int
    responsavel_nome: str | None
    prazo: date
    status: str
    oportunidade_id: int | None
    titulo_id: int | None
    empresa_id: int | None
    playbook_versao_id: int | None
    playbook_aplicacao_id: int | None
    exige_consulta: bool
    concluida_em: datetime | None


class ExecucaoOut(BaseModel):
    id: int
    fluxo_id: int
    fluxo_nome: str
    fluxo_versao: int
    modelo: str
    modelo_rotulo: str
    modulo: str
    evento: str
    evento_rotulo: str
    ocorrencia: str
    objeto_tipo: str
    objeto_id: int
    objeto_rotulo: str
    objeto_revisao: str | None
    revisao_atual: str | None
    dados_alterados: bool
    situacao: str
    situacao_rotulo: str
    assunto: str | None
    responsavel_atual_id: int | None
    responsavel_atual_nome: str | None
    prazo: date | None
    motivo: str | None
    decidido_por_id: int | None
    decidido_por_nome: str | None
    decidido_em: datetime | None
    criado_em: datetime
    concluida_em: datetime | None
    acoes: list[str]
    pode_decidir: bool


class ExecucaoDetalhe(ExecucaoOut):
    historico: list[dict[str, Any]]
    tarefas: list[TarefaOut]
    objeto: dict[str, Any]
    regra: str | None
    config_usada: dict[str, Any]


class DecidirIn(BaseModel):
    acao: Literal["concluir", "aprovar", "ajustes", "reprovar", "reenviar", "reprocessar", "atribuir"]
    motivo: str | None = Field(default=None, max_length=2000)
    revisao: str | None = None
    email_financeiro: str | None = Field(default=None, max_length=200)
    responsavel_id: int | None = None


class SimularIn(BaseModel):
    fluxo_id: int
    modulo: Literal["comercial", "financeiro"]
    objeto_id: int


# ------------------------------------------------------------------------------------------------ helpers
def _modulos_visiveis(ctx) -> set[str]:
    return {m for m, p in srv.PERMISSAO_DA_AREA.items() if ctx.pode(p)}


def _pode_configurar(ctx, aplicacao: str) -> bool:
    return ctx.pode("orquestracao.fluxos.editar") and all(ctx.pode(CONFIGURAR_AREA[m]) for m in dom.ramos(aplicacao))


def _exigir_configurar(ctx, aplicacao: str) -> None:
    if not _pode_configurar(ctx, aplicacao):
        alvo = {"comercial": "do Comercial", "financeiro": "do Financeiro",
                "geral": "dos dois módulos (Comercial e Financeiro)"}[aplicacao]
        raise HTTPException(403, f"Seu perfil não permite configurar fluxos {alvo}.")


def _ve_fluxo(ctx, f: Fluxo) -> bool:
    return bool(set(dom.ramos(f.aplicacao)) & _modulos_visiveis(ctx))


def _fluxo(ctx, fluxo_id: int) -> Fluxo:
    f = ctx.db.get(Fluxo, fluxo_id)
    if f is None or not _ve_fluxo(ctx, f):
        raise HTTPException(404, "Fluxo não encontrado.")
    return f


def _filtrar_execucoes(ctx, q):
    q = q.where(FluxoExecucao.modulo.in_(_modulos_visiveis(ctx) or {"-"}), FluxoExecucao.teste.is_(False))
    ids = ctx.usuarios_visiveis()
    if ids is not None:
        q = q.where(FluxoExecucao.responsavel_atual_id.in_(ids or {-1}))
    return q


def _execucao(ctx, exe_id: int) -> FluxoExecucao:
    exe = ctx.db.get(FluxoExecucao, exe_id)
    if exe is None or ctx.db.scalar(_filtrar_execucoes(ctx, select(FluxoExecucao.id).where(
            FluxoExecucao.id == exe_id))) is None:
        raise HTTPException(404, "Execução não encontrada.")
    return exe


def _fluxo_out(ctx, f: Fluxo, nm: dom.Nomes) -> FluxoOut:
    pend = ctx.db.scalar(select(func.count(FluxoExecucao.id)).where(
        FluxoExecucao.fluxo_id == f.id, FluxoExecucao.situacao.in_(dom.PENDENTES))) or 0
    total = ctx.db.scalar(select(func.count(FluxoExecucao.id)).where(FluxoExecucao.fluxo_id == f.id)) or 0
    return FluxoOut(id=f.id, nome=f.nome, modelo=f.modelo, modelo_rotulo=dom.ROTULO_MODELO[f.modelo],
                    aplicacao=f.aplicacao, aplicacao_rotulo=dom.ROTULO_APLICACAO[f.aplicacao], situacao=f.situacao,
                    config=f.config or {}, versao=f.versao, autor_id=f.autor_id,
                    autor_nome=nm.usuarios.get(f.autor_id) if f.autor_id else None, ativado_em=f.ativado_em,
                    criado_em=f.criado_em, atualizado_em=f.atualizado_em,
                    frase=dom.frase(f.modelo, f.aplicacao, f.config or {}, nm), pendencias=pend, execucoes=total,
                    pode_configurar=_pode_configurar(ctx, f.aplicacao))


def _assunto(exe: FluxoExecucao) -> str | None:
    for h in exe.historico or []:
        if h.get("assunto"):
            return h["assunto"]
    return None


def _exe_out(ctx, exe: FluxoExecucao, nm: dom.Nomes, cls=ExecucaoOut, **extra) -> Any:
    f = ctx.db.get(Fluxo, exe.fluxo_id)
    v = ctx.db.get(FluxoVersao, exe.fluxo_versao_id)
    obj = srv.carregar(ctx.db, exe.objeto_tipo, exe.objeto_id)
    atual = srv.revisao_objeto(ctx.db, exe.objeto_tipo, obj)
    pode = srv.pode_decidir(ctx.usuario, exe)
    acoes = list(dom.acoes_permitidas(exe.situacao, f.modelo)) if pode else []
    return cls(
        id=exe.id, fluxo_id=f.id, fluxo_nome=f.nome, fluxo_versao=v.versao if v else f.versao, modelo=f.modelo,
        modelo_rotulo=dom.ROTULO_MODELO[f.modelo], modulo=exe.modulo, evento=exe.evento,
        evento_rotulo=dom.ROTULO_EVENTO.get(exe.evento, exe.evento), ocorrencia=exe.ocorrencia,
        objeto_tipo=exe.objeto_tipo, objeto_id=exe.objeto_id, objeto_rotulo=srv.rotulo_objeto(ctx.db, exe.objeto_tipo, obj),
        objeto_revisao=exe.objeto_revisao, revisao_atual=atual,
        dados_alterados=bool(exe.objeto_revisao and atual and exe.objeto_revisao != atual
                             and exe.situacao in dom.AGUARDANDO),
        situacao=exe.situacao, situacao_rotulo=dom.ROTULO_SITUACAO.get(exe.situacao, exe.situacao),
        assunto=_assunto(exe), responsavel_atual_id=exe.responsavel_atual_id,
        responsavel_atual_nome=nm.usuarios.get(exe.responsavel_atual_id) if exe.responsavel_atual_id else None,
        prazo=exe.prazo, motivo=exe.motivo, decidido_por_id=exe.decidido_por_id,
        decidido_por_nome=nm.usuarios.get(exe.decidido_por_id) if exe.decidido_por_id else None,
        decidido_em=exe.decidido_em, criado_em=exe.criado_em, concluida_em=exe.concluida_em, acoes=acoes,
        pode_decidir=pode and bool(acoes), **extra)


def _objeto_dados(ctx, exe: FluxoExecucao) -> dict[str, Any]:
    obj = srv.carregar(ctx.db, exe.objeto_tipo, exe.objeto_id)
    if obj is None:
        return {}
    keep = {
        "empresa": ("id", "nome", "email_financeiro", "responsavel_id"),
        "proposta": ("id", "titulo", "versao", "status", "quantidade", "preco_unitario", "desconto_pct", "total",
                     "condicao", "validade", "responsavel_id", "oportunidade_id", "empresa_id"),
        "titulo": ("id", "direcao", "descricao", "valor_original", "saldo", "vencimento", "status", "aprovacao",
                   "responsavel_id", "empresa_id"),
        "oportunidade": ("id", "titulo", "funil_id", "etapa_id", "responsavel_id", "empresa_id", "contato_id",
                         "origem", "proxima_acao", "proxima_acao_prazo", "resultado"),
    }[exe.objeto_tipo]
    snap = audit.snapshot(obj)
    out = {k: snap.get(k) for k in keep}
    if "responsavel_id" in out:
        out["responsavel_nome"] = srv.nome_usuario(ctx.db, out["responsavel_id"])
    return out


def _detalhe(ctx, exe: FluxoExecucao) -> ExecucaoDetalhe:
    nm = srv.nomes(ctx.db)
    tarefas = [TarefaOut(id=a.id, assunto=a.assunto, modulo=a.modulo, responsavel_id=a.responsavel_id,
                         responsavel_nome=nm.usuarios.get(a.responsavel_id), prazo=a.prazo, status=a.status,
                         oportunidade_id=a.oportunidade_id, titulo_id=a.titulo_id, empresa_id=a.empresa_id,
                         playbook_versao_id=a.playbook_versao_id, playbook_aplicacao_id=a.playbook_aplicacao_id,
                         exige_consulta=bool(a.exige_consulta), concluida_em=a.concluida_em)
               for a in ctx.db.scalars(select(Atividade).where(Atividade.fluxo_execucao_id == exe.id)
                                       .order_by(Atividade.id))]
    v = ctx.db.get(FluxoVersao, exe.fluxo_versao_id)
    ramo = (v.config or {}).get(exe.modulo) or {} if v else {}
    historico = [{**h, "usuario_nome": nm.usuarios.get(h.get("usuario_id")) if h.get("usuario_id")
                  else "FlicSales · automático"} for h in exe.historico or []]
    return _exe_out(ctx, exe, nm, ExecucaoDetalhe, historico=historico, tarefas=tarefas,
                    objeto=_objeto_dados(ctx, exe), regra=dom.regra_texto(v.modelo, exe.modulo, ramo, nm) if v else None,
                    config_usada=ramo)


def _validar_definicao(ctx, nome: str, modelo: str, aplicacao: str, config: dict, *, completo: bool) -> dict:
    dom.validar_nome(nome)
    cfg = dom.normalizar_config(modelo, aplicacao, config, completo=completo)
    return srv.validar_referencias(ctx.db, modelo, aplicacao, cfg)


def _exigir_sem_conflito(ctx, f: Fluxo) -> None:
    cs = srv.conflitos(ctx.db, f)
    if cs:
        raise RegraViolada(cs[0].mensagem())


# ------------------------------------------------------------------------------------------------ rotas fixas
@router.get("", response_model=ListaFluxos)
def listar(ctx: Ctx, aplicacao: Literal["todas", "comercial", "financeiro", "geral"] = "todas"):
    nm = srv.nomes(ctx.db)
    q = select(Fluxo).order_by(Fluxo.situacao != "ativo", Fluxo.nome)
    if aplicacao != "todas":
        q = q.where(Fluxo.aplicacao == aplicacao)
    fluxos = [f for f in ctx.db.scalars(q) if _ve_fluxo(ctx, f)]
    ids = [f.id for f in fluxos] or [-1]
    base = _filtrar_execucoes(ctx, select(FluxoExecucao.id).where(FluxoExecucao.fluxo_id.in_(ids)))
    pend = ctx.db.scalar(select(func.count()).select_from(
        base.where(FluxoExecucao.situacao.in_(dom.PENDENTES)).subquery())) or 0
    dist = ctx.db.scalar(select(func.count()).select_from(
        base.where(FluxoExecucao.situacao.in_(("distribuido", "concluido")),
                   FluxoExecucao.fluxo_id.in_([f.id for f in fluxos if f.modelo == "distribuicao"] or [-1]))
        .subquery())) or 0
    tarefas = ctx.db.scalar(select(func.count(Atividade.id)).where(Atividade.fluxo_execucao_id.in_(base))) or 0
    return ListaFluxos(
        itens=[_fluxo_out(ctx, f, nm) for f in fluxos],
        indicadores=Indicadores(fluxos_ativos=sum(1 for f in fluxos if f.situacao == "ativo"),
                                pendencias_humanas=pend, registros_distribuidos=dist, tarefas_geradas=tarefas),
        pode_criar={a: _pode_configurar(ctx, a) for a in dom.APLICACOES})


@router.get("/modelos")
def modelos(ctx: Ctx) -> list[dict[str, Any]]:
    """Os 4 modelos iniciais com exemplos por área (aprovação: propostas e pagamentos; distribuição: leads e
    cobranças)."""
    desc = {
        "revisao": ("Revisar cadastros incompletos", "Encaminhar um cadastro sem e-mail financeiro para conferência."),
        "aprovacao": ("Aprovar descontos acima de 5%", "Pedir aprovação de uma condição comercial ou de um pagamento "
                                                       "antes de prosseguir."),
        "distribuicao": ("Distribuir leads do site", "Escolher o responsável e criar a tarefa de primeiro contato "
                                                     "(ou de cobrança)."),
        "tarefa": ("Próximas ações no Comercial e Financeiro", "Criar uma tarefa quando o registro exigir o "
                                                               "próximo passo."),
    }
    exemplo = {
        ("aprovacao", "comercial"): {"regra": {"desconto_pct": "5"}, "prazo_dias": 1},
        ("aprovacao", "financeiro"): {"regra": {"valor_limite": "3000.00"}, "prazo_dias": 1},
        ("distribuicao", "comercial"): {"regra": {"origem": "Site"}, "forma": "alternada", "prazo_dias": 1},
        ("distribuicao", "financeiro"): {"regra": {"atraso_minimo_dias": 1}, "forma": "alternada", "prazo_dias": 1},
        ("tarefa", "comercial"): {"regra": {"funil_id": None, "etapa_id": None}, "prazo_dias": 2,
                                  "playbook": {"modo": "automatico", "playbook_id": None}, "exigir_consulta": True},
        ("tarefa", "financeiro"): {"regra": {"atraso_minimo_dias": 1}, "responsavel": "registro", "prazo_dias": 2},
        ("revisao", "comercial"): {"regra": {}, "prazo_dias": 1},
        ("revisao", "financeiro"): {"regra": {}, "prazo_dias": 1},
    }
    out = []
    for m in dom.MODELOS:
        nome, descricao = desc[m]
        out.append({
            "modelo": m, "rotulo": dom.ROTULO_MODELO[m], "nome_sugerido": nome, "descricao": descricao,
            "aplicacao_sugerida": "geral" if m in ("revisao", "tarefa") else "comercial",
            "areas": {mod: {"evento": dom.EVENTOS[(m, mod)], "quando": dom.ROTULO_EVENTO[dom.EVENTOS[(m, mod)]],
                            "objeto": dom.OBJETOS[(m, mod)], "tarefa_padrao": dom.TAREFA_PADRAO[(m, mod)],
                            "exemplo": {**exemplo[(m, mod)], "tarefa": dom.TAREFA_PADRAO[(m, mod)]},
                            "aceita_playbook": mod == "comercial" and m in ("aprovacao", "tarefa")}
                      for mod in dom.MODULOS},
        })
    return out


@router.get("/opcoes")
def opcoes(ctx: Ctx) -> dict[str, Any]:
    """Listas do assistente: pessoas elegíveis por área/etapa, funis e etapas, playbooks, origens e variáveis."""
    db = ctx.db
    nm = srv.nomes(db)

    def pessoas(perm: str) -> list[dict[str, Any]]:
        return sorted(({"id": i, "nome": nm.usuarios.get(i)} for i in srv.elegiveis(db, perm)),
                      key=lambda p: p["nome"] or "")
    funis = []
    for f in db.scalars(select(Funil).where(Funil.ativo.is_(True)).order_by(Funil.nome)):
        etapas = db.scalars(select(Etapa).where(Etapa.funil_id == f.id).order_by(Etapa.ordem, Etapa.id))
        funis.append({"id": f.id, "nome": f.nome, "etapas": [{"id": e.id, "nome": e.nome} for e in etapas]})
    playbooks = [{"id": p.id, "nome": p.nome, "funil_id": p.funil_id, "etapa_id": p.etapa_id, "ativo": p.ativo,
                  "versao": p.versao} for p in db.scalars(select(Playbook).order_by(Playbook.nome))]
    return {
        "pessoas": {"comercial": pessoas(srv.PERMISSAO_DA_AREA["comercial"]),
                    "financeiro": pessoas(srv.PERMISSAO_DA_AREA["financeiro"]),
                    "aprovacao_comercial": pessoas(srv.PERMISSAO_RESPONSAVEL[("aprovacao", "comercial")]),
                    "aprovacao_financeira": pessoas(srv.PERMISSAO_RESPONSAVEL[("aprovacao", "financeiro")])},
        "funis": funis, "playbooks": playbooks, "origens": list(dom.ORIGENS_LEAD),
        "formas": [{"id": "alternada", "rotulo": "Alternada"}, {"id": "menor_carteira", "rotulo": "Menor carteira"}],
        "variaveis": ["{{" + v + "}}" for v in dom.VARIAVEIS], "prazo_maximo": dom.PRAZO_MAXIMO,
        "calendario": dom.CALENDARIO,
    }


@router.get("/pendencias", response_model=list[ExecucaoOut])
def pendencias(ctx: Ctx, aplicacao: Literal["todas", "comercial", "financeiro", "geral"] = "todas"):
    q = _filtrar_execucoes(ctx, select(FluxoExecucao).where(FluxoExecucao.situacao.in_(dom.PENDENTES)))
    if aplicacao != "todas":
        q = q.join(Fluxo, Fluxo.id == FluxoExecucao.fluxo_id).where(Fluxo.aplicacao == aplicacao)
    nm = srv.nomes(ctx.db)
    itens = list(ctx.db.scalars(q.order_by(FluxoExecucao.prazo.is_(None), FluxoExecucao.prazo, FluxoExecucao.id)))
    return [_exe_out(ctx, e, nm) for e in itens]


@router.get("/execucoes", response_model=Pagina[ExecucaoOut])
def historico(ctx: Ctx, aplicacao: Literal["todas", "comercial", "financeiro", "geral"] = "todas",
              fluxo_id: int | None = None, situacao: str | None = None, objeto_tipo: str | None = None,
              objeto_id: int | None = None, pagina: int = Query(1, ge=1), por_pagina: int = Query(50, ge=1, le=200)):
    q = _filtrar_execucoes(ctx, select(FluxoExecucao))
    if aplicacao != "todas":
        q = q.join(Fluxo, Fluxo.id == FluxoExecucao.fluxo_id).where(Fluxo.aplicacao == aplicacao)
    if fluxo_id:
        q = q.where(FluxoExecucao.fluxo_id == fluxo_id)
    if situacao:
        q = q.where(FluxoExecucao.situacao == situacao)
    if objeto_tipo:
        q = q.where(FluxoExecucao.objeto_tipo == objeto_tipo)
    if objeto_id:
        q = q.where(FluxoExecucao.objeto_id == objeto_id)
    total = ctx.db.scalar(select(func.count()).select_from(q.subquery())) or 0
    nm = srv.nomes(ctx.db)
    itens = list(ctx.db.scalars(q.order_by(FluxoExecucao.id.desc()).limit(por_pagina)
                                .offset((pagina - 1) * por_pagina)))
    return Pagina(itens=[_exe_out(ctx, e, nm) for e in itens], total=total, pagina=pagina, por_pagina=por_pagina)


@router.get("/execucoes/{exe_id}", response_model=ExecucaoDetalhe)
def execucao(exe_id: int, ctx: Ctx):
    return _detalhe(ctx, _execucao(ctx, exe_id))


@router.post("/execucoes/{exe_id}/decidir", response_model=ExecucaoDetalhe,
             responses={409: {"description": "Dados alterados: {detail, revisao_atual}"}})
def decidir(exe_id: int, dados: DecidirIn, ctx: Ctx):
    exe = _execucao(ctx, exe_id)
    if not srv.pode_decidir(ctx.usuario, exe):
        raise HTTPException(403, "Só o responsável atual desta etapa (ou um administrador) pode registrar a decisão.")
    try:
        srv.decidir(ctx.db, exe, ctx.usuario, acao=dados.acao, motivo=dados.motivo, revisao=dados.revisao,
                    email_financeiro=dados.email_financeiro, responsavel_id=dados.responsavel_id)
    except srv.DadosAlterados as e:
        ctx.db.commit()  # o histórico da interrupção fica registrado
        return JSONResponse(status_code=409, content={"detail": e.mensagem, "revisao_atual": e.revisao_atual})
    ctx.db.commit()
    return _detalhe(ctx, exe)


@router.post("/conferir", response_model=ConferirOut)
def conferir(dados: ConferirIn, ctx: Ctx):
    """Passo Conferir: valida completo, monta a frase e aponta conflitos com fluxos ativos. Nada é gravado."""
    _exigir_configurar(ctx, dados.aplicacao)
    try:
        cfg = _validar_definicao(ctx, dados.nome, dados.modelo, dados.aplicacao, dados.config, completo=True)
    except RegraViolada as e:
        return ConferirOut(valido=False, erro=e.mensagem, config=None, frase=None, conflitos=[], pode_ativar=False)
    tmp = Fluxo(id=dados.fluxo_id, nome=dados.nome.strip(), modelo=dados.modelo, aplicacao=dados.aplicacao, config=cfg)
    cs = srv.conflitos(ctx.db, tmp, cfg)
    return ConferirOut(valido=True, erro=None, config=cfg, frase=dom.frase(dados.modelo, dados.aplicacao, cfg,
                                                                           srv.nomes(ctx.db)),
                       conflitos=[ConflitoOut(fluxo_id=c.fluxo_id, fluxo_nome=c.fluxo_nome, modulo=c.modulo,
                                              motivo=c.motivo, mensagem=c.mensagem()) for c in cs],
                       pode_ativar=not cs)


@router.post("/simular")
def simular(dados: SimularIn, ctx: Ctx) -> dict[str, Any]:
    """Entrada de teste (homologação): o que aconteceria com o registro — quem receberia, tarefa, prazo, playbook.
    NÃO grava nada e fica separada do recebimento real."""
    f = _fluxo(ctx, dados.fluxo_id)
    _exigir_configurar(ctx, f.aplicacao)
    try:
        out = srv.simular(ctx.db, f, dados.modulo, dados.objeto_id)
    except LookupError:
        raise HTTPException(404, "Registro não encontrado.") from None
    ctx.db.rollback()  # garantia: simulação nunca grava
    return out


@router.post("", response_model=FluxoOut, status_code=201)
def criar(dados: FluxoIn, ctx: Ctx):
    """Cria em RASCUNHO (campos podem faltar; valores inválidos são recusados). Ativar valida tudo."""
    _exigir_configurar(ctx, dados.aplicacao)
    cfg = _validar_definicao(ctx, dados.nome, dados.modelo, dados.aplicacao, dados.config, completo=False)
    f = Fluxo(nome=dados.nome.strip(), modelo=dados.modelo, aplicacao=dados.aplicacao, situacao="rascunho",
              config=cfg, versao=1, estado={}, autor_id=ctx.usuario.id)
    ctx.db.add(f)
    ctx.db.flush()
    ctx.auditar("fluxo.criar", "fluxo", f.id, descricao=f"{f.nome} ({dom.ROTULO_MODELO[f.modelo]} · "
                                                        f"{dom.ROTULO_APLICACAO[f.aplicacao]})",
                depois=audit.snapshot(f))
    ctx.db.commit()
    return _fluxo_out(ctx, f, srv.nomes(ctx.db))


@router.get("/{fluxo_id}", response_model=FluxoOut)
def obter(fluxo_id: int, ctx: Ctx):
    return _fluxo_out(ctx, _fluxo(ctx, fluxo_id), srv.nomes(ctx.db))


@router.patch("/{fluxo_id}", response_model=FluxoOut)
def atualizar(fluxo_id: int, dados: FluxoPatch, ctx: Ctx):
    """Grava só o enviado. Definição ATIVA: valida completa + conflitos e publica nova versão (execuções em curso
    preservam a sua)."""
    f = _fluxo(ctx, fluxo_id)
    _exigir_configurar(ctx, f.aplicacao)
    d = dados.model_dump(exclude_unset=True)
    if d.get("modelo") and d["modelo"] != f.modelo and f.situacao != "rascunho":
        raise RegraViolada("O modelo só muda em rascunho. Crie um fluxo novo para outro modelo.")
    nome = d.get("nome", f.nome)
    modelo = d.get("modelo") or f.modelo
    aplicacao = d.get("aplicacao") or f.aplicacao
    if aplicacao != f.aplicacao:
        _exigir_configurar(ctx, aplicacao)
    config = d["config"] if "config" in d and d["config"] is not None else f.config
    cfg = _validar_definicao(ctx, nome or "", modelo, aplicacao, config, completo=f.situacao == "ativo")
    antes = audit.snapshot(f)
    f.nome, f.modelo, f.aplicacao, f.config = nome.strip(), modelo, aplicacao, cfg
    if f.situacao == "ativo":
        _exigir_sem_conflito(ctx, f)
        srv.publicar_versao(ctx.db, f, ctx.usuario.id)
    ctx.db.flush()
    a, dep = audit.diff(antes, audit.snapshot(f))
    if a or dep:
        ctx.auditar("fluxo.editar", "fluxo", f.id, descricao=f"{f.nome} (versão {f.versao})", antes=a, depois=dep)
    ctx.db.commit()
    return _fluxo_out(ctx, f, srv.nomes(ctx.db))


@router.post("/{fluxo_id}/ativar", response_model=FluxoOut)
def ativar(fluxo_id: int, ctx: Ctx):
    """Rascunho/pausado → ativo: valida a definição completa, as pessoas e os conflitos; publica a versão."""
    f = _fluxo(ctx, fluxo_id)
    _exigir_configurar(ctx, f.aplicacao)
    if f.situacao == "ativo":
        raise RegraViolada("Este fluxo já está ativo.")
    f.config = _validar_definicao(ctx, f.nome, f.modelo, f.aplicacao, f.config, completo=True)
    _exigir_sem_conflito(ctx, f)
    de = f.situacao
    f.situacao, f.ativado_em = "ativo", agora()
    v = srv.publicar_versao(ctx.db, f, ctx.usuario.id)
    ctx.auditar("fluxo.ativar", "fluxo", f.id, descricao=f"{f.nome} (versão {v.versao})", antes={"situacao": de},
                depois={"situacao": "ativo", "versao": v.versao})
    ctx.db.commit()
    return _fluxo_out(ctx, f, srv.nomes(ctx.db))


@router.post("/{fluxo_id}/pausar", response_model=FluxoOut)
def pausar(fluxo_id: int, ctx: Ctx):
    """Pausado não inicia novas execuções; as que já começaram continuam com a configuração original."""
    f = _fluxo(ctx, fluxo_id)
    _exigir_configurar(ctx, f.aplicacao)
    if f.situacao != "ativo":
        raise RegraViolada("Só um fluxo ativo pode ser pausado.")
    f.situacao = "pausado"
    ctx.auditar("fluxo.pausar", "fluxo", f.id, descricao=f.nome, antes={"situacao": "ativo"},
                depois={"situacao": "pausado"})
    ctx.db.commit()
    return _fluxo_out(ctx, f, srv.nomes(ctx.db))
