"""Gestão comercial (visão do gestor): GET do painel, próxima ação de um negócio e metas do mês.

Contrato: docs/contrato-gestao-comercial.md. Contas em app/domain/gestao_comercial.py; permissão em core/permissoes.py
(`comercial.gestao.*`). Escopo: interseção das visões "equipes" e "registros" (None = toda a organização)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select

from app.core import audit
from app.core.config import settings
from app.core.deps import Ctx
from app.core.models import Equipe, Usuario
from app.domain import RegraViolada
from app.domain import gestao_comercial as dom
from app.domain.atividade import validar_atividade
from app.domain.dinheiro import arredondar
from app.domain.funil import ItemForecast, forecast_ponderado
from app.modules.comercial import regras
from app.modules.comercial import servico as sv
from app.modules.comercial.models import Atividade, Etapa, Funil, Meta, Oportunidade
from app.modules.comercial.rotas_gestao import _ids_visiveis_gestao, _metas_visiveis

router = APIRouter(prefix="/gestao", tags=["comercial · gestão comercial"])


# ------------------------------------------------------------------------------------------------ schemas
class Opcao(BaseModel):
    id: int
    nome: str


class LeituraOut(BaseModel):
    titulo: str
    texto: str


class PessoaOut(BaseModel):
    responsavel_id: int
    nome: str
    ganho: Decimal
    meta: Decimal | None
    atingimento_pct: int | None
    carteira: Decimal
    atencao_qtd: int
    ganhas_qtd: int
    encerradas_qtd: int
    conversao_pct: int | None


class AlertaOut(BaseModel):
    tipo: Literal["sem_proxima_acao", "acao_atrasada", "etapa_prolongada"]
    rotulo: str
    motivo: str


class AtividadeNegocioOut(BaseModel):
    id: int
    assunto: str
    responsavel_id: int
    prazo: date
    objetivo: str | None


class NegocioOut(BaseModel):
    id: int
    titulo: str
    empresa_nome: str | None
    responsavel_id: int
    responsavel_nome: str | None
    etapa_nome: str | None
    probabilidade: int
    valor: Decimal
    ponderado: Decimal
    necessidade: str | None
    previsao_fechamento: date
    alertas: list[AlertaOut]
    atividade: AtividadeNegocioOut | None


class EtapaFunilOut(BaseModel):
    etapa: str
    etapa_id: int | None
    funil_id: int
    funil_nome: str | None
    quantidade: int
    valor: Decimal
    pct: int | None


class PlanoOut(BaseModel):
    atividade_id: int
    assunto: str
    oportunidade_id: int
    empresa_nome: str | None
    responsavel_nome: str | None
    prazo: date
    situacao: Literal["concluida", "atrasada", "programada"]


class MetaMesOut(BaseModel):
    id: int
    nome: str
    responsavel_nome: str
    funil_nome: str | None
    alvo: Decimal


class PodeOut(BaseModel):
    acao: bool
    metas: bool


class GestaoOut(BaseModel):
    mes: str
    hoje: date
    meta: Decimal | None
    ganho: Decimal
    ganhas_qtd: int
    falta: Decimal | None
    ponderado: Decimal
    previsao: Decimal
    descoberto: Decimal | None
    realizado_pct: int | None
    previsto_pct: int | None
    abertas_qtd: int
    abertas_valor: Decimal
    sem_previsao_qtd: int
    leitura: LeituraOut
    responsaveis: list[Opcao]
    funis: list[Opcao]
    equipe: list[PessoaOut]
    negocios: list[NegocioOut]
    funil: list[EtapaFunilOut]
    plano: list[PlanoOut]
    metas: list[MetaMesOut]
    formulas: dict[str, str]
    pode: PodeOut


class AcaoIn(BaseModel):
    assunto: str = Field(min_length=1, max_length=dom.LIMITE_ASSUNTO)
    responsavel_id: int
    prazo: date
    orientacao: str | None = Field(default=None, max_length=5000)


class AcaoOut(BaseModel):
    atividade_id: int
    criada: bool


class MetaAlvoIn(BaseModel):
    id: int
    alvo: Decimal = Field(max_digits=15, decimal_places=2)


class MetasIn(BaseModel):
    metas: list[MetaAlvoIn] = Field(min_length=1, max_length=500)


class MetasOut(BaseModel):
    atualizadas: int


# ------------------------------------------------------------------------------------------------ apoio
def _metas_do_gestor(ctx: Ctx, ids: set[int] | None):
    """Metas de vendas ganhas (R$) no escopo: das pessoas visíveis e das equipes ativas que ELE LIDERA. Mais estrito que
    a tela Metas, que também mostra a meta da equipe de que a pessoa só participa."""
    q = _metas_visiveis(ctx).where(Meta.indicador == dom.INDICADOR_META)
    if ids is None:
        return q
    lideradas = select(Equipe.id).where(Equipe.lider_id == ctx.usuario.id, Equipe.ativo.is_(True))
    return q.where(or_(Meta.responsavel_id.in_(ids), Meta.equipe_id.in_(lideradas)))


def _atividades(ctx: Ctx, op_ids: list[int], status: str) -> list[Atividade]:
    """Atividades do Comercial vinculadas aos negócios, da mais próxima para a mais distante."""
    if not op_ids:
        return []
    return list(ctx.db.scalars(select(Atividade).where(
        Atividade.oportunidade_id.in_(op_ids), Atividade.status == status, Atividade.modulo != "financeiro")
        .order_by(Atividade.prazo, Atividade.hora_inicio, Atividade.id)))


def _ve_atividade(ctx: Ctx, ids: set[int] | None):
    """Filtro: a atividade de quem está fora do escopo conta para o alerta, mas não é mostrada nem alterada aqui."""
    visiveis = ctx.usuarios_visiveis("atividades")
    return lambda a: (ids is None or a.responsavel_id in ids) and (
        visiveis is None or a.responsavel_id in visiveis)


def _dia(instante: datetime | None) -> date | None:
    return instante.astimezone(ZoneInfo(settings.fuso)).date() if instante else None


# ------------------------------------------------------------------------------------------------ painel
@router.get("", response_model=GestaoOut)
def painel(ctx: Ctx, mes: str | None = None, responsavel_id: int | None = None, funil_id: int | None = None):
    db, hoje = ctx.db, sv.hoje()
    mes, inicio, fim = dom.periodo_do_mes(mes, hoje)
    ids = _ids_visiveis_gestao(ctx)
    if responsavel_id is not None and ((ids is not None and responsavel_id not in ids)
                                       or db.get(Usuario, responsavel_id) is None):
        raise HTTPException(404, "Responsável não encontrado.")
    if funil_id is not None and db.get(Funil, funil_id) is None:
        raise HTTPException(404, "Funil não encontrado.")

    def escopo(q):
        if ids is not None:
            q = q.where(Oportunidade.responsavel_id.in_(ids))
        if responsavel_id is not None:
            q = q.where(Oportunidade.responsavel_id == responsavel_id)
        return q if funil_id is None else q.where(Oportunidade.funil_id == funil_id)

    abertas = list(db.scalars(escopo(select(Oportunidade).where(Oportunidade.resultado == "aberta"))))
    do_mes = [o for o in abertas if sv.no_periodo(o.previsao_fechamento, inicio, fim)]
    ganhas = list(db.scalars(escopo(select(Oportunidade).where(
        Oportunidade.resultado == "ganha", Oportunidade.ganha_em.between(inicio, fim)))))
    perdidas = list(db.scalars(escopo(select(Oportunidade).where(
        Oportunidade.resultado == "perdida", Oportunidade.perdida_em.between(inicio, fim)))))
    funis = {f.id: f for f in db.scalars(select(Funil))}
    etapas = {e.id: e for e in db.scalars(select(Etapa))}
    valor = {o.id: sv.valor_contrato_de(o) for o in do_mes}
    prob = {o.id: etapas[o.etapa_id].probabilidade if o.etapa_id in etapas else 0 for o in do_mes}

    metas = {m.id: m for m in db.scalars(_metas_do_gestor(ctx, ids).where(Meta.inicio == inicio, Meta.fim == fim)
                                         .order_by(Meta.id))}
    usadas = dom.metas_consideradas(
        [dom.MetaMes(m.id, m.alvo, m.responsavel_id if m.responsavel_tipo == "pessoa" else None, m.funil_id)
         for m in metas.values()], responsavel_id=responsavel_id, funil_id=funil_id)
    r = dom.apurar(metas=usadas, ganhos=[o.valor_unico for o in ganhas],
                   abertas=[ItemForecast(valor[o.id], prob[o.id]) for o in do_mes])

    # negócios do mês, alertas e plano
    op_ids = [o.id for o in do_mes]
    pendentes = _atividades(ctx, op_ids, "pendente")
    ve = _ve_atividade(ctx, ids)
    prazo: dict[int, date] = {}
    proxima: dict[int, Atividade] = {}
    for a in pendentes:
        prazo.setdefault(a.oportunidade_id, a.prazo)
        if ve(a):
            proxima.setdefault(a.oportunidade_id, a)
    concluidas = [a for a in _atividades(ctx, op_ids, "concluida") if sv.no_periodo(_dia(a.concluida_em), inicio, fim)]
    plano = [a for a in pendentes + concluidas if ve(a)]
    alertas = {o.id: dom.alertas_do_negocio(
        prazo_pendente=prazo.get(o.id), entrou_etapa_em=o.entrou_etapa_em, hoje=hoje,
        limite_dias=etapas[o.etapa_id].limite_dias if o.etapa_id in etapas else None,
        etapa=etapas[o.etapa_id].nome if o.etapa_id in etapas else None) for o in do_mes}
    do_mes.sort(key=lambda o: dom.ordem_prioridade(alertas[o.id], valor[o.id], o.id))

    # pessoas: quem tem negócio no escopo (de qualquer época) ou meta no mês
    com_negocio = set(db.scalars(escopo(select(Oportunidade.responsavel_id)).distinct()))
    no_mes = ({o.responsavel_id for o in abertas + ganhas + perdidas}
              | {m.responsavel_id for m in usadas if m.responsavel_id is not None})
    usuarios = {u.id: u for u in db.scalars(select(Usuario).order_by(Usuario.nome, Usuario.id))}
    equipe = {i: dom.LinhaEquipe(i, usuarios[i].nome) for i in com_negocio | no_mes
              if usuarios[i].ativo or i in no_mes}
    for o in ganhas:
        equipe[o.responsavel_id].ganhos.append(o.valor_unico)
    for o in perdidas:
        equipe[o.responsavel_id].perdidas_qtd += 1
    for o in do_mes:
        equipe[o.responsavel_id].carteira.append(valor[o.id])
        equipe[o.responsavel_id].atencao_qtd += bool(alertas[o.id])

    empresas = sv.nomes_empresas(db, (o.empresa_id for o in do_mes))
    empresa_da_op = {o.id: empresas.get(o.empresa_id) for o in do_mes}
    abertas_valor = dom.somar(valor.values())
    sem_previsao = sum(1 for o in abertas if o.previsao_fechamento is None)
    equipes = dict(db.execute(select(Equipe.id, Equipe.nome)).all())
    gestao_editar = ctx.pode("comercial.gestao.editar")

    def dono_da_meta(m: Meta) -> str:
        if m.responsavel_id in usuarios:
            return usuarios[m.responsavel_id].nome
        return equipes.get(m.equipe_id) or m.equipe or "Toda a equipe"

    return GestaoOut(
        mes=mes, hoje=hoje, meta=r.meta, ganho=r.ganho, ganhas_qtd=len(ganhas), falta=r.falta, ponderado=r.ponderado,
        previsao=r.previsao, descoberto=r.descoberto, realizado_pct=r.realizado_pct, previsto_pct=r.previsto_pct,
        abertas_qtd=len(do_mes), abertas_valor=abertas_valor, sem_previsao_qtd=sem_previsao,
        leitura=LeituraOut(**dom.leitura(r, abertas_qtd=len(do_mes), abertas_valor=abertas_valor,
                                         atencao_qtd=sum(1 for a in alertas.values() if a),
                                         sem_previsao_qtd=sem_previsao)),
        responsaveis=[Opcao(id=u.id, nome=u.nome) for u in usuarios.values()
                      if u.ativo and (ids is None or u.id in ids)],
        funis=[Opcao(id=f.id, nome=f.nome) for f in sorted(funis.values(), key=lambda f: (f.nome.casefold(), f.id))
               if f.ativo or f.id == funil_id or any(o.funil_id == f.id for o in abertas)],
        equipe=[PessoaOut(**p) for p in dom.resumo_equipe(list(equipe.values()), usadas)],
        negocios=[NegocioOut(
            id=o.id, titulo=o.titulo, empresa_nome=empresa_da_op[o.id], responsavel_id=o.responsavel_id,
            responsavel_nome=usuarios[o.responsavel_id].nome,
            etapa_nome=etapas[o.etapa_id].nome if o.etapa_id in etapas else None, probabilidade=prob[o.id],
            valor=valor[o.id], ponderado=forecast_ponderado([ItemForecast(valor[o.id], prob[o.id])]),
            necessidade=o.necessidade, previsao_fechamento=o.previsao_fechamento,
            alertas=[AlertaOut(tipo=a.tipo, rotulo=a.rotulo, motivo=a.motivo) for a in alertas[o.id]],
            atividade=AtividadeNegocioOut(id=a.id, assunto=a.assunto, responsavel_id=a.responsavel_id, prazo=a.prazo,
                                          objetivo=a.objetivo) if (a := proxima.get(o.id)) else None)
            for o in do_mes],
        funil=_funil(do_mes, valor, abertas_valor, funis, etapas, funil_id),
        plano=[PlanoOut(atividade_id=a.id, assunto=a.assunto, oportunidade_id=a.oportunidade_id,
                        empresa_nome=empresa_da_op[a.oportunidade_id],
                        responsavel_nome=usuarios[a.responsavel_id].nome, prazo=a.prazo,
                        situacao=dom.situacao_do_plano(status=a.status, prazo=a.prazo, hoje=hoje)) for a in plano],
        metas=[MetaMesOut(id=m.id, nome=m.nome, responsavel_nome=dono_da_meta(m),
                          funil_nome=funis[m.funil_id].nome if m.funil_id in funis else None, alvo=arredondar(m.alvo))
               for m in (metas[u.id] for u in usadas)],
        formulas=dom.FORMULAS,
        pode=PodeOut(acao=gestao_editar, metas=gestao_editar and ctx.pode("comercial.metas.editar")))


def _funil(do_mes: list[Oportunidade], valor: dict[int, Decimal], total: Decimal, funis: dict[int, Funil],
           etapas: dict[int, Etapa], funil_id: int | None) -> list[EtapaFunilOut]:
    """Etapas na ordem de cada funil. Funil inativo só aparece se tiver negócio no mês ou se foi o escolhido."""
    out = []
    for f in sorted(funis.values(), key=lambda f: (f.nome.casefold(), f.id)):
        do_funil = [o for o in do_mes if o.funil_id == f.id]
        if (funil_id is not None and f.id != funil_id) or not (f.ativo or do_funil or f.id == funil_id):
            continue
        linhas: list[tuple[int | None, str]] = [(e.id, e.nome) for e in sorted(
            etapas.values(), key=lambda e: (e.ordem, e.id)) if e.funil_id == f.id]
        if any(o.etapa_id is None for o in do_funil):
            linhas.append((None, "Sem etapa"))
        for etapa_id, nome in linhas:
            da = [o for o in do_funil if o.etapa_id == etapa_id]
            soma = dom.somar(valor[o.id] for o in da)
            out.append(EtapaFunilOut(etapa=nome, etapa_id=etapa_id, funil_id=f.id, funil_nome=f.nome,
                                     quantidade=len(da), valor=soma, pct=dom.percentual(soma, total)))
    return out


# ------------------------------------------------------------------------------------------------ próxima ação
@router.post("/oportunidades/{op_id}/acao", response_model=AcaoOut)
def definir_acao(op_id: int, dados: AcaoIn, ctx: Ctx):
    """Atualiza a atividade pendente mais próxima (ou cria uma tarefa) e o próximo passo da oportunidade. Não envia
    mensagem e não muda valor nem previsão."""
    db, hoje = ctx.db, sv.hoje()
    ids = _ids_visiveis_gestao(ctx)
    op = sv.obter_oportunidade(ctx, op_id)
    if ids is not None and op.responsavel_id not in ids:
        raise HTTPException(404, sv.NAO_ENCONTRADA)
    db.refresh(op, with_for_update=True)  # dois cliques seguidos não criam duas tarefas
    assunto = dom.validar_acao(resultado=op.resultado, assunto=dados.assunto, prazo=dados.prazo, hoje=hoje)
    resp = db.get(Usuario, dados.responsavel_id)
    if resp is None or (ids is not None and resp.id not in ids):
        raise HTTPException(404, "Responsável não encontrado.")
    if not resp.ativo:
        raise RegraViolada("Responsável inativo. Escolha uma pessoa ativa da equipe.")

    antes_op = audit.snapshot(op)
    ve = _ve_atividade(ctx, ids)
    a = next((x for x in _atividades(ctx, [op.id], "pendente") if ve(x)), None)
    criada = a is None
    antes = None
    if a is None:
        a = Atividade(tipo="tarefa", status="pendente", modulo="comercial", origem="manual", oportunidade_id=op.id,
                      empresa_id=op.empresa_id)
        db.add(a)
    else:
        antes = audit.snapshot(a)
    # reunião: o horário é do próprio dia do prazo, então muda a data e o início/fim continuam válidos
    validar_atividade(assunto=assunto, tipo=a.tipo, prazo=dados.prazo, hora_inicio=a.hora_inicio, hora_fim=a.hora_fim)
    a.assunto, a.responsavel_id, a.prazo = assunto, resp.id, dados.prazo
    if "orientacao" in dados.model_fields_set:
        a.objetivo = (dados.orientacao or "").strip() or None
    op.proxima_acao, op.proxima_acao_prazo = assunto, dados.prazo
    db.flush()

    prazo = dados.prazo.strftime("%d/%m/%Y")
    mudou = criada
    if criada:
        sv.registrar_evento(db, op.id, "atividade", f"Atividade criada: Tarefa / {assunto} · {prazo}", ctx.usuario.id)
        ctx.auditar("atividade.criar", "atividade", a.id, descricao=f"Tarefa / {assunto}", depois=audit.snapshot(a))
    else:
        x, y = audit.diff(antes, audit.snapshot(a))
        if x or y:
            mudou = True
            ctx.auditar("atividade.atualizar", "atividade", a.id, descricao=assunto, antes=x, depois=y)
    x, y = audit.diff(antes_op, audit.snapshot(op))
    if x or y:
        mudou = True
        ctx.auditar("oportunidade.atualizar", "oportunidade", op.id,
                    descricao=f"{op.titulo} · próxima ação definida pelo gestor", antes=x, depois=y)
    if mudou:
        sv.registrar_evento(db, op.id, "proxima_acao", f"Próxima ação: {assunto} até {prazo} · {resp.nome} (definida "
                            "pelo gestor)", ctx.usuario.id)
    db.commit()
    return AcaoOut(atividade_id=a.id, criada=criada)


# ------------------------------------------------------------------------------------------------ metas do mês
@router.put("/metas", response_model=MetasOut)
def atualizar_metas(dados: MetasIn, ctx: Ctx):
    """Tudo ou nada: valida todas antes de gravar. `atualizadas` conta só as que mudaram de valor."""
    ctx.exigir("comercial.metas.editar")
    alvos = {m.id: m.alvo for m in dados.metas}
    if len(alvos) != len(dados.metas):
        raise RegraViolada("A mesma meta foi enviada mais de uma vez. Envie cada meta uma única vez.")
    metas = {m.id: m for m in ctx.db.scalars(
        _metas_do_gestor(ctx, _ids_visiveis_gestao(ctx)).where(Meta.id.in_(alvos)))}
    if len(metas) != len(alvos):
        raise HTTPException(404, "Meta não encontrada.")
    for i, m in metas.items():
        regras.validar_meta(nome=m.nome, responsavel_tipo=m.responsavel_tipo, responsavel_id=m.responsavel_id,
                            equipe=m.equipe, inicio=m.inicio, fim=m.fim, indicador=m.indicador, alvo=alvos[i],
                            equipe_id=m.equipe_id, equipe_legada=True)
    n = 0
    for i, m in metas.items():
        antes = audit.snapshot(m)
        m.alvo = arredondar(alvos[i])
        x, y = audit.diff(antes, audit.snapshot(m))
        if x or y:
            n += 1
            ctx.auditar("meta.atualizar", "meta", m.id, descricao=m.nome, antes=x, depois=y)
    ctx.db.commit()
    return MetasOut(atualizadas=n)
