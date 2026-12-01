"""Fluxos de trabalho de demonstração (spec Workflows/Playbooks, seções 13 e 14). Idempotente: cria só o que falta
(pelo nome) e nunca altera um fluxo já existente. Não faz commit.

Chame DEPOIS do seed do Comercial (funil "Serviços B2B" e playbook "Discovery consultivo"): assim a oportunidade da
Horizonte em Discovery já recebe a execução e a tarefa "Consultar playbook e preparar discovery de Horizonte Gestão"
para a Marina, com o roteiro anexado (passo 1 do exemplo da seção 13).
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import agora
from app.core.models import Usuario
from app.domain import fluxos as dom
from app.modules.comercial.models import Etapa, Funil, Oportunidade
from app.modules.orquestracao import fluxos_servico as srv
from app.modules.orquestracao.models import Fluxo

FUNIL_DEMO = "Serviços B2B"
FLUXO_DISCOVERY = "Orientar discovery com playbook"


def _etapa(db: Session, funil: Funil | None, nome: str) -> Etapa | None:
    if funil is None:
        return None
    return db.scalar(select(Etapa).where(Etapa.funil_id == funil.id, Etapa.nome == nome))


def _criar(db: Session, *, nome: str, modelo: str, aplicacao: str, config: dict[str, Any], situacao: str,
           autor_id: int | None) -> Fluxo | None:
    if db.scalar(select(Fluxo.id).where(Fluxo.nome == nome)):
        return None
    cfg = dom.normalizar_config(modelo, aplicacao, config, completo=True)
    cfg = srv.validar_referencias(db, modelo, aplicacao, cfg)
    f = Fluxo(nome=nome, modelo=modelo, aplicacao=aplicacao, situacao="rascunho", config=cfg, versao=1, estado={},
              autor_id=autor_id)
    db.add(f)
    db.flush()
    if situacao == "ativo":
        if srv.conflitos(db, f):
            return f  # outro fluxo ativo já cobre a mesma entrada: fica em rascunho
        f.situacao, f.ativado_em = "ativo", agora()
        srv.publicar_versao(db, f, autor_id)
    return f


def semear_fluxos(db: Session) -> list[str]:
    """Cria os exemplos (devolve os nomes criados)."""
    u = {x.login: x for x in db.scalars(select(Usuario).where(Usuario.login.in_(("francine", "marina", "lucas", "fin"))))}
    francine, marina, lucas, fin = (u.get(k) for k in ("francine", "marina", "lucas", "fin"))
    funil = db.scalar(select(Funil).where(Funil.nome == FUNIL_DEMO))
    discovery, negociacao = _etapa(db, funil, "Discovery"), _etapa(db, funil, "Negociação")
    autor = francine.id if francine else None
    criados: list[str] = []

    def criar(**kw) -> None:
        if _criar(db, autor_id=autor, **kw) is not None:
            criados.append(kw["nome"])

    if funil and discovery:
        criar(nome=FLUXO_DISCOVERY, modelo="tarefa", aplicacao="comercial", situacao="ativo", config={"comercial": {
            "regra": {"funil_id": funil.id, "etapa_id": discovery.id}, "responsavel": "registro",
            "tarefa": "Consultar playbook e preparar discovery de {{empresa}}", "prazo_dias": 2,
            "playbook": {"modo": "automatico", "playbook_id": None}, "exigir_consulta": True}})
    if marina:
        criar(nome="Aprovar descontos acima de 5%", modelo="aprovacao", aplicacao="comercial", situacao="ativo",
              config={"comercial": {"regra": {"desconto_pct": "5"}, "responsavel_id": marina.id,
                                    "tarefa": "Aprovar desconto da proposta de {{empresa}}", "prazo_dias": 1,
                                    "playbook": {"modo": "nenhum"}}})
    if marina and lucas:
        criar(nome="Distribuir leads do site", modelo="distribuicao", aplicacao="comercial", situacao="ativo",
              config={"comercial": {"regra": {"origem": "Site"}, "participantes": [marina.id, lucas.id],
                                    "forma": "alternada", "tarefa": "Fazer primeiro contato com {{contato}} · {{empresa}}",
                                    "prazo_dias": 1}})
    if francine:
        criar(nome="Aprovar pagamentos acima de R$ 3.000", modelo="aprovacao", aplicacao="financeiro",
              situacao="ativo", config={"financeiro": {"regra": {"valor_limite": "3000.00"},
                                                       "responsavel_id": francine.id,
                                                       "tarefa": "Aprovar pagamento de {{empresa}}", "prazo_dias": 1}})
        criar(nome="Revisar cadastros incompletos", modelo="revisao", aplicacao="geral", situacao="rascunho",
              config={m: {"responsavel_id": francine.id, "tarefa": "Revisar cadastro de {{empresa}}", "prazo_dias": 1}
                      for m in dom.MODULOS})
    if funil and negociacao and fin:
        criar(nome="Próximas ações no Comercial e Financeiro", modelo="tarefa", aplicacao="geral", situacao="ativo",
              config={"comercial": {"regra": {"funil_id": funil.id, "etapa_id": negociacao.id},
                                    "tarefa": "Confirmar próximos passos com {{empresa}}", "prazo_dias": 2,
                                    "playbook": {"modo": "automatico"}, "exigir_consulta": False},
                      "financeiro": {"regra": {"atraso_minimo_dias": 1}, "responsavel_id": fin.id,
                                     "tarefa": "Revisar cobrança de {{empresa}}", "prazo_dias": 2}})
    db.flush()
    _exemplo_horizonte(db)
    return criados


def _exemplo_horizonte(db: Session) -> None:
    """Passo 1 da seção 13: a oportunidade que já está em Discovery recebe a execução e a tarefa (se o roteiro da
    etapa existe). Idempotente pela ocorrência da entrada."""
    from app.modules.comercial import servico_playbook

    f = db.scalar(select(Fluxo).where(Fluxo.nome == FLUXO_DISCOVERY, Fluxo.situacao == "ativo"))
    if f is None:
        return
    regra = (f.config.get("comercial") or {}).get("regra") or {}
    if servico_playbook.versao_ativa(db, regra.get("funil_id"), regra.get("etapa_id")) is None:
        return
    ops = db.scalars(select(Oportunidade).where(Oportunidade.funil_id == regra.get("funil_id"),
                                                Oportunidade.etapa_id == regra.get("etapa_id"),
                                                Oportunidade.resultado == "aberta").order_by(Oportunidade.id))
    for op in ops:
        entrada = servico_playbook.entrada_atual(db, op) or servico_playbook.registrar_entrada_etapa(
            db, op, usuario_id=op.responsavel_id, ocorrencia=f"seed-op{op.id}-etapa{op.etapa_id}")
        srv.disparar(db, evento="etapa_entrada", modulo="comercial", objeto_tipo="oportunidade", objeto_id=op.id,
                     ocorrencia=entrada.ocorrencia, usuario_id=None)
