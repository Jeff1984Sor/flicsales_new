"""Chat interno do Comercial (contrato parte 3, §6) — /api/comercial/chat/*.

Permissão (parte 4, §1.7): o chat virou módulo próprio — TODAS as rotas são livres para qualquer usuário logado (o
Financeiro também conversa). Cada um só vê as conversas de que participa: quem não participa recebe 404 (não revela
que ela existe). Vincular um registro à mensagem continua exigindo poder ver o registro.
Regras puras em app/domain/chat.py. Mensagens não são auditadas uma a uma (é conversa) e nunca se apagam; criar
conversa, adicionar participante e sair do grupo vão para o Histórico de ações.
O texto do chat é dado: a IA não lê o chat interno nesta fase.
"""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.db import agora
from app.core.deps import Contexto, Ctx
from app.core.models import Equipe, EquipeUsuario, Usuario
from app.core.permissoes import adicionar_regras
from app.domain import RegraViolada
from app.domain import chat as dom
from app.modules.comercial.models import (
    Atividade,
    ChatConversa,
    ChatMensagem,
    ChatParticipante,
    Oportunidade,
    Proposta,
)
from app.modules.nucleo.models import Empresa, Pessoa

adicionar_regras([("*", r"/comercial/chat/", None)])  # livre para qualquer logado (parte 4, §1.7)

router = APIRouter(prefix="/chat", tags=["comercial-chat"])

NAO_ENCONTRADA = "Conversa não encontrada."


# ------------------------------------------------------------------------------------------------------- schemas
class ParticipanteOut(BaseModel):
    id: int
    nome: str


class UltimaMensagemOut(BaseModel):
    texto: str
    autor_nome: str | None
    criado_em: datetime


class ConversaOut(BaseModel):
    id: int
    tipo: str
    nome: str
    equipe_id: int | None
    participantes: list[ParticipanteOut]
    ultima_mensagem: UltimaMensagemOut | None
    nao_lidas: int


class ConversaCriar(BaseModel):
    tipo: Literal["direta", "grupo"]
    usuario_id: int | None = None  # direta
    nome: str | None = None  # grupo
    participantes_ids: list[int] = Field(default_factory=list)
    equipe_id: int | None = None


class RegistroOut(BaseModel):
    tipo: str
    id: int
    rotulo: str
    href: str


class MensagemOut(BaseModel):
    id: int
    autor_id: int
    autor_nome: str | None
    texto: str
    criado_em: datetime
    registro: RegistroOut | None


class MensagemCriar(BaseModel):
    texto: str
    registro_tipo: Literal["oportunidade", "empresa", "pessoa", "proposta", "atividade"] | None = None
    registro_id: int | None = None


class LidaIn(BaseModel):
    ate_id: int


class LidaOut(BaseModel):
    conversa_id: int
    lida_ate_id: int | None
    nao_lidas: int


class NaoLidasOut(BaseModel):
    total: int


class ParticipanteIn(BaseModel):
    usuario_id: int


# ------------------------------------------------------------------------------------------------------- apoio
def _participacao(ctx: Contexto, conversa_id: int) -> tuple[ChatConversa, ChatParticipante]:
    c = ctx.db.get(ChatConversa, conversa_id)
    p = ctx.db.get(ChatParticipante, (conversa_id, ctx.usuario.id)) if c else None
    if c is None or p is None:
        raise HTTPException(404, NAO_ENCONTRADA)
    return c, p


def _usuario_disponivel(ctx: Contexto, usuario_id: int) -> Usuario:
    u = ctx.db.get(Usuario, usuario_id)
    if u is None or not u.ativo or not u.acesso_sistema:
        raise RegraViolada("Usuário não encontrado, inativo ou sem acesso ao sistema. Escolha outra pessoa.")
    return u


def _ultima_id(ctx: Contexto, conversa_id: int) -> int | None:
    return ctx.db.scalar(select(func.max(ChatMensagem.id)).where(ChatMensagem.conversa_id == conversa_id))


def _nao_lidas_por_conversa(ctx: Contexto, conversa_ids: list[int] | None = None) -> dict[int, int]:
    """Mesma regra de dom.e_nao_lida, em SQL: de outros autores e com id acima da marca de lida do usuário."""
    uid = ctx.usuario.id
    q = (
        select(ChatMensagem.conversa_id, func.count(ChatMensagem.id))
        .join(ChatParticipante, (ChatParticipante.conversa_id == ChatMensagem.conversa_id)
              & (ChatParticipante.usuario_id == uid))
        .where(ChatMensagem.autor_id != uid, ChatMensagem.id > func.coalesce(ChatParticipante.lida_ate_id, 0))
        .group_by(ChatMensagem.conversa_id)
    )
    if conversa_ids is not None:
        q = q.where(ChatMensagem.conversa_id.in_(conversa_ids))
    return dict(ctx.db.execute(q).all())


def _serializar_conversas(ctx: Contexto, conversas: list[ChatConversa]) -> list[ConversaOut]:
    if not conversas:
        return []
    db = ctx.db
    ids = [c.id for c in conversas]
    parts = db.execute(select(ChatParticipante.conversa_id, ChatParticipante.usuario_id)
                       .where(ChatParticipante.conversa_id.in_(ids))).all()
    ult_ids = db.scalars(select(func.max(ChatMensagem.id)).where(ChatMensagem.conversa_id.in_(ids))
                         .group_by(ChatMensagem.conversa_id)).all()
    ultimas = {m.conversa_id: m for m in db.scalars(select(ChatMensagem).where(ChatMensagem.id.in_(ult_ids)))} \
        if ult_ids else {}
    nomes = dict(db.execute(select(Usuario.id, Usuario.nome).where(
        Usuario.id.in_({u for _, u in parts} | {m.autor_id for m in ultimas.values()}))).all())
    nao_lidas = _nao_lidas_por_conversa(ctx, ids)
    por_conversa: dict[int, list[int]] = {}
    for cid, uid in parts:
        por_conversa.setdefault(cid, []).append(uid)
    out = []
    for c in conversas:
        membros = sorted(por_conversa.get(c.id, []), key=lambda u: (nomes.get(u) or "").lower())
        outros = [nomes.get(u, "") for u in membros if u != ctx.usuario.id]
        m = ultimas.get(c.id)
        out.append(ConversaOut(
            id=c.id, tipo=c.tipo, nome=dom.nome_conversa(c.tipo, c.nome, outros), equipe_id=c.equipe_id,
            participantes=[ParticipanteOut(id=u, nome=nomes.get(u, "")) for u in membros],
            ultima_mensagem=UltimaMensagemOut(texto=dom.resumo(m.texto), autor_nome=nomes.get(m.autor_id),
                                              criado_em=m.criado_em) if m else None,
            nao_lidas=nao_lidas.get(c.id, 0),
        ))
    return out


# registro vinculado: (modelo, permissão de ver, coluna de responsável p/ "só meus" ou None, rótulo)
_REGISTROS = {
    "oportunidade": (Oportunidade, "comercial.oportunidades.ver", "responsavel_id", lambda o: o.titulo),
    "proposta": (Proposta, "comercial.propostas.ver", "responsavel_id", lambda p: f"{p.titulo} v{p.versao}"),
    "atividade": (Atividade, "comercial.atividades.ver", "responsavel_id", lambda a: a.assunto),
    "empresa": (Empresa, "nucleo.cadastros.ver", None, lambda e: e.nome),
    "pessoa": (Pessoa, "nucleo.cadastros.ver", None, lambda p: p.nome),
}


def _registro_visivel(ctx: Contexto, tipo: str, registro_id: int):
    """O registro, se existir e o usuário puder vê-lo (permissão do recurso + escopo "só meus"); senão None."""
    modelo, permissao, col_resp, _ = _REGISTROS[tipo]
    if not ctx.pode(permissao):
        return None
    obj = ctx.db.get(modelo, registro_id)
    if obj is None or (col_resp and not ctx.pode_acessar(getattr(obj, col_resp))):
        return None
    return obj


def _registro_out(ctx: Contexto, m: ChatMensagem, cache: dict) -> RegistroOut | None:
    if not m.registro_tipo or m.registro_id is None or m.registro_tipo not in _REGISTROS:
        return None
    chave = (m.registro_tipo, m.registro_id)
    if chave not in cache:
        obj = _registro_visivel(ctx, *chave)
        # quem lê sem acesso ao registro vê só que há um vínculo (o rótulo não vaza; a tela dele responde 404/sem acesso)
        cache[chave] = _REGISTROS[m.registro_tipo][3](obj) if obj is not None else "Registro sem acesso"
    return RegistroOut(tipo=m.registro_tipo, id=m.registro_id, rotulo=cache[chave],
                       href=dom.href_registro(m.registro_tipo, m.registro_id))


def _serializar_mensagens(ctx: Contexto, msgs: list[ChatMensagem]) -> list[MensagemOut]:
    nomes = dict(ctx.db.execute(select(Usuario.id, Usuario.nome).where(
        Usuario.id.in_({m.autor_id for m in msgs}))).all()) if msgs else {}
    cache: dict = {}
    return [MensagemOut(id=m.id, autor_id=m.autor_id, autor_nome=nomes.get(m.autor_id), texto=m.texto,
                        criado_em=m.criado_em, registro=_registro_out(ctx, m, cache)) for m in msgs]


def _adicionar(ctx: Contexto, conversa_id: int, usuario_id: int, lida_ate_id: int | None) -> None:
    ctx.db.add(ChatParticipante(conversa_id=conversa_id, usuario_id=usuario_id, lida_ate_id=lida_ate_id))


# ------------------------------------------------------------------------------------------------------- rotas
@router.get("/conversas", response_model=list[ConversaOut])
def listar_conversas(ctx: Ctx):
    """Só as conversas de que o usuário participa, da mais recente (última mensagem) para a mais antiga."""
    conversas = list(ctx.db.scalars(
        select(ChatConversa).join(ChatParticipante, ChatParticipante.conversa_id == ChatConversa.id)
        .where(ChatParticipante.usuario_id == ctx.usuario.id)))
    conversas.sort(key=lambda c: (c.ultima_mensagem_em or c.criado_em, c.id), reverse=True)
    return _serializar_conversas(ctx, conversas)


@router.post("/conversas", response_model=ConversaOut, status_code=201)
def criar_conversa(dados: ConversaCriar, ctx: Ctx, response: Response):
    """Direta: idempotente (devolve a existente com 200). Grupo: escolhidos (+ membros da equipe) + quem criou."""
    db, eu = ctx.db, ctx.usuario.id
    if dados.tipo == "direta":
        if dados.usuario_id is None:
            raise RegraViolada("Escolha com quem conversar.")
        a, b = dom.chave_direta(eu, dados.usuario_id)
        _usuario_disponivel(ctx, dados.usuario_id)
        existente = db.scalar(
            select(ChatConversa.id).join(ChatParticipante, ChatParticipante.conversa_id == ChatConversa.id)
            .where(ChatConversa.tipo == "direta", ChatParticipante.usuario_id.in_((a, b)))
            .group_by(ChatConversa.id).having(func.count(func.distinct(ChatParticipante.usuario_id)) == 2)
            .order_by(ChatConversa.id).limit(1))
        if existente is not None:
            response.status_code = 200
            return _serializar_conversas(ctx, [db.get(ChatConversa, existente)])[0]
        c = ChatConversa(tipo="direta", criado_por_id=eu)
        db.add(c)
        db.flush()
        for uid in (a, b):
            _adicionar(ctx, c.id, uid, None)
        participantes = [a, b]
    else:
        equipe = None
        membros: list[int] = []
        if dados.equipe_id is not None:
            equipe = db.get(Equipe, dados.equipe_id)
            if equipe is None or not equipe.ativo:
                raise RegraViolada("Equipe não encontrada ou inativa. Escolha uma equipe ativa.")
            membros = list(db.scalars(select(EquipeUsuario.usuario_id)
                                      .where(EquipeUsuario.equipe_id == equipe.id)))
            # da equipe entram só os membros que podem usar o sistema (não trava o grupo por um membro inativo)
            membros = [u for u in membros if (x := db.get(Usuario, u)) and x.ativo and x.acesso_sistema]
        nome = dom.validar_nome_grupo(dados.nome, equipe.nome if equipe else None)
        for uid in dados.participantes_ids:
            _usuario_disponivel(ctx, uid)
        participantes = dom.participantes_grupo(eu, dados.participantes_ids, membros)
        c = ChatConversa(tipo="grupo", nome=nome, equipe_id=equipe.id if equipe else None, criado_por_id=eu)
        db.add(c)
        db.flush()
        for uid in participantes:
            _adicionar(ctx, c.id, uid, None)
    ctx.auditar("chat.conversa_criar", "chat_conversa", c.id, descricao=c.nome or "Conversa direta",
                depois={"tipo": c.tipo, "nome": c.nome, "equipe_id": c.equipe_id, "participantes": participantes})
    db.commit()
    return _serializar_conversas(ctx, [c])[0]


@router.get("/conversas/{conversa_id}/mensagens", response_model=list[MensagemOut])
def listar_mensagens(ctx: Ctx, conversa_id: int, antes_de: int | None = None, depois_de: int | None = None,
                     limite: int = Query(dom.LIMITE_PADRAO, ge=1, le=dom.LIMITE_MAX)):
    """Em ordem cronológica. Sem cursor: as últimas `limite`. `antes_de`: as anteriores (rolar para cima).
    `depois_de`: as novas (atualização periódica)."""
    _participacao(ctx, conversa_id)
    if antes_de is not None and depois_de is not None:
        raise RegraViolada("Use antes_de ou depois_de, não os dois juntos.")
    q = select(ChatMensagem).where(ChatMensagem.conversa_id == conversa_id)
    lim = dom.limite_pagina(limite)
    if depois_de is not None:
        msgs = list(ctx.db.scalars(q.where(ChatMensagem.id > depois_de).order_by(ChatMensagem.id).limit(lim)))
    else:
        if antes_de is not None:
            q = q.where(ChatMensagem.id < antes_de)
        msgs = list(ctx.db.scalars(q.order_by(ChatMensagem.id.desc()).limit(lim)))[::-1]
    return _serializar_mensagens(ctx, msgs)


@router.post("/conversas/{conversa_id}/mensagens", response_model=MensagemOut, status_code=201)
def enviar_mensagem(conversa_id: int, dados: MensagemCriar, ctx: Ctx):
    c, eu = _participacao(ctx, conversa_id)
    texto = dom.validar_texto(dados.texto)
    vinculo = dom.validar_registro(dados.registro_tipo, dados.registro_id)
    if vinculo and _registro_visivel(ctx, *vinculo) is None:
        raise RegraViolada("Registro não encontrado.")
    m = ChatMensagem(conversa_id=c.id, autor_id=ctx.usuario.id, texto=texto,
                     registro_tipo=vinculo[0] if vinculo else None, registro_id=vinculo[1] if vinculo else None,
                     criado_em=agora())
    ctx.db.add(m)
    ctx.db.flush()
    c.ultima_mensagem_em = m.criado_em
    eu.lida_ate_id = m.id  # quem escreve já leu a conversa até aqui
    ctx.db.commit()
    return _serializar_mensagens(ctx, [m])[0]


@router.post("/conversas/{conversa_id}/lida", response_model=LidaOut)
def marcar_lida(conversa_id: int, dados: LidaIn, ctx: Ctx):
    c, eu = _participacao(ctx, conversa_id)
    eu.lida_ate_id = dom.nova_marca_lida(eu.lida_ate_id, dados.ate_id, _ultima_id(ctx, c.id))
    ctx.db.commit()
    return LidaOut(conversa_id=c.id, lida_ate_id=eu.lida_ate_id, nao_lidas=_nao_lidas_por_conversa(ctx, [c.id]).get(c.id, 0))


@router.get("/nao-lidas", response_model=NaoLidasOut)
def total_nao_lidas(ctx: Ctx):
    return NaoLidasOut(total=sum(_nao_lidas_por_conversa(ctx).values()))


@router.post("/conversas/{conversa_id}/participantes", response_model=ConversaOut)
def adicionar_participante(conversa_id: int, dados: ParticipanteIn, ctx: Ctx):
    """Só em grupo; quem participa pode adicionar. Quem entra vê o histórico, sem ele contar como não lido."""
    c, _ = _participacao(ctx, conversa_id)
    if c.tipo != "grupo":
        raise RegraViolada("Só dá para adicionar pessoas em grupos. Crie um grupo para conversar com mais gente.")
    u = _usuario_disponivel(ctx, dados.usuario_id)
    if ctx.db.get(ChatParticipante, (c.id, u.id)) is None:
        _adicionar(ctx, c.id, u.id, _ultima_id(ctx, c.id))
        ctx.auditar("chat.participante_adicionar", "chat_conversa", c.id, descricao=f"{u.nome} entrou em {c.nome}",
                    depois={"usuario_id": u.id})
        ctx.db.commit()
    return _serializar_conversas(ctx, [c])[0]


@router.post("/conversas/{conversa_id}/sair", response_model=dict)
def sair_do_grupo(conversa_id: int, ctx: Ctx):
    """Só grupo. As mensagens de quem saiu continuam na conversa (nada se apaga)."""
    c, eu = _participacao(ctx, conversa_id)
    if c.tipo != "grupo":
        raise RegraViolada("Não dá para sair de uma conversa direta.")
    ctx.db.delete(eu)
    ctx.auditar("chat.sair", "chat_conversa", c.id, descricao=f"{ctx.usuario.nome} saiu de {c.nome}",
                antes={"usuario_id": ctx.usuario.id})
    ctx.db.commit()
    return {"ok": True, "detail": "Você saiu do grupo."}
