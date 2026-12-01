"""Financeiro › Tarefas: atividades do módulo Financeiro (modulo='financeiro'), geradas pelos fluxos de trabalho
(programar pagamento, cobrança de título vencido…). Concluir registra autor e horário e fecha a execução do fluxo
quando todas as suas tarefas terminaram. Nada é excluído.

| Rota | Permissão |
|---|---|
| GET  /financeiro/tarefas?situacao=&responsavel_id=&titulo_id= | financeiro.titulos.ver |
| GET  /financeiro/tarefas/{id}                                  | financeiro.titulos.ver |
| POST /financeiro/tarefas/{id}/concluir                         | financeiro.titulos.editar (+ escopo do perfil) |
"""

from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.db import agora, hoje
from app.core.deps import Ctx
from app.core.models import Usuario
from app.core.permissoes import adicionar_regras
from app.core.schemas import Pagina
from app.domain import RegraViolada
from app.modules.comercial.models import Atividade
from app.modules.financeiro.models import Titulo
from app.modules.financeiro.servico import pode_ver_pagar
from app.modules.nucleo.models import Empresa
from app.modules.orquestracao import fluxos_servico
from app.modules.orquestracao.models import Fluxo, FluxoExecucao, FluxoVersao

adicionar_regras([
    ("GET", r"/financeiro/tarefas(/\d+)?$", "financeiro.titulos.ver"),
    ("POST", r"/financeiro/tarefas/\d+/concluir$", "financeiro.titulos.editar"),
])

router = APIRouter(prefix="/tarefas")


class TarefaFinanceiraOut(BaseModel):
    id: int
    assunto: str
    tipo: str
    status: str
    prazo: date
    atrasada: bool
    responsavel_id: int
    responsavel_nome: str | None
    empresa_id: int | None
    empresa_nome: str | None
    titulo_id: int | None
    titulo_descricao: str | None
    titulo_direcao: str | None
    titulo_saldo: str | None
    objetivo: str | None
    resultado: str | None
    concluida_em: datetime | None
    concluida_por_id: int | None
    concluida_por_nome: str | None
    fluxo_execucao_id: int | None
    fluxo_nome: str | None
    fluxo_versao: int | None


class ConcluirIn(BaseModel):
    resultado: str | None = Field(default=None, max_length=2000)


def _visiveis(ctx, q):
    q = q.where(Atividade.modulo == "financeiro")
    q = ctx.filtrar_meus(q, Atividade.responsavel_id)
    if not pode_ver_pagar(ctx):  # quem não vê contas a pagar não vê as tarefas delas
        q = q.outerjoin(Titulo, Titulo.id == Atividade.titulo_id).where(
            (Atividade.titulo_id.is_(None)) | (Titulo.direcao != "pagar"))
    return q


def _saida(ctx, itens: list[Atividade]) -> list[TarefaFinanceiraOut]:
    db, h = ctx.db, hoje()
    nomes = {u.id: u.nome for u in db.scalars(select(Usuario))}
    out = []
    for a in itens:
        t = db.get(Titulo, a.titulo_id) if a.titulo_id else None
        e = db.get(Empresa, a.empresa_id) if a.empresa_id else None
        exe = db.get(FluxoExecucao, a.fluxo_execucao_id) if a.fluxo_execucao_id else None
        f = db.get(Fluxo, exe.fluxo_id) if exe else None
        v = db.get(FluxoVersao, exe.fluxo_versao_id) if exe else None
        out.append(TarefaFinanceiraOut(
            id=a.id, assunto=a.assunto, tipo=a.tipo, status=a.status, prazo=a.prazo,
            atrasada=a.status == "pendente" and a.prazo < h, responsavel_id=a.responsavel_id,
            responsavel_nome=nomes.get(a.responsavel_id), empresa_id=a.empresa_id, empresa_nome=e.nome if e else None,
            titulo_id=a.titulo_id, titulo_descricao=t.descricao if t else None, titulo_direcao=t.direcao if t else None,
            titulo_saldo=f"{t.saldo:.2f}" if t else None, objetivo=a.objetivo, resultado=a.resultado,
            concluida_em=a.concluida_em, concluida_por_id=a.concluida_por_id,
            concluida_por_nome=nomes.get(a.concluida_por_id) if a.concluida_por_id else None,
            fluxo_execucao_id=a.fluxo_execucao_id, fluxo_nome=f.nome if f else None,
            fluxo_versao=v.versao if v else None))
    return out


@router.get("", response_model=Pagina[TarefaFinanceiraOut])
def listar(ctx: Ctx, situacao: Literal["todas", "pendente", "concluida", "atrasada"] = "pendente",
           responsavel_id: int | None = None, titulo_id: int | None = None,
           pagina: int = Query(1, ge=1), por_pagina: int = Query(50, ge=1, le=200)):
    q = _visiveis(ctx, select(Atividade))
    if situacao == "atrasada":
        q = q.where(Atividade.status == "pendente", Atividade.prazo < hoje())
    elif situacao != "todas":
        q = q.where(Atividade.status == situacao)
    if responsavel_id:
        q = q.where(Atividade.responsavel_id == responsavel_id)
    if titulo_id:
        q = q.where(Atividade.titulo_id == titulo_id)
    total = ctx.db.scalar(select(func.count()).select_from(q.subquery())) or 0
    itens = list(ctx.db.scalars(q.order_by(Atividade.status.desc(), Atividade.prazo, Atividade.id)
                                .limit(por_pagina).offset((pagina - 1) * por_pagina)))
    return Pagina(itens=_saida(ctx, itens), total=total, pagina=pagina, por_pagina=por_pagina)


@router.get("/{tarefa_id}", response_model=TarefaFinanceiraOut)
def obter(tarefa_id: int, ctx: Ctx):
    a = ctx.db.scalar(_visiveis(ctx, select(Atividade).where(Atividade.id == tarefa_id)))
    if a is None:
        raise HTTPException(404, "Tarefa não encontrada.")
    return _saida(ctx, [a])[0]


@router.post("/{tarefa_id}/concluir", response_model=TarefaFinanceiraOut)
def concluir(tarefa_id: int, dados: ConcluirIn, ctx: Ctx):
    a = ctx.db.scalar(_visiveis(ctx, select(Atividade).where(Atividade.id == tarefa_id)))
    if a is None:
        raise HTTPException(404, "Tarefa não encontrada.")
    if a.status == "concluida":
        raise RegraViolada("Esta tarefa já foi concluída.")
    a.status, a.concluida_em, a.concluida_por_id = "concluida", agora(), ctx.usuario.id
    if dados.resultado and dados.resultado.strip():
        a.resultado = dados.resultado.strip()
    fluxos_servico.tarefa_concluida(ctx.db, a, ctx.usuario.id)
    ctx.auditar("atividade.concluir", "atividade", a.id, descricao=f"Tarefa do Financeiro: {a.assunto}",
                antes={"status": "pendente"}, depois={"status": "concluida", "resultado": a.resultado})
    ctx.db.commit()
    return _saida(ctx, [a])[0]
