"""Workflows (Fluxos de trabalho) — serviço que os outros módulos chamam. ASSINATURA ESTÁVEL (docs/contrato-workflows.md).

Eventos (`evento`) e quem dispara:
- "etapa_entrada"       Comercial, objeto oportunidade — ao criar a oportunidade e a cada mudança de etapa
                        (ocorrencia = OportunidadeEtapaEntrada.ocorrencia).
- "lead_recebido"       Comercial, objeto oportunidade — oportunidade criada (dados: {"origem": ...}).
- "proposta_aprovacao"  Comercial, objeto proposta — proposta encaminhada para aprovação (status em_aprovacao).
- "cadastro_salvo"      Comercial/Financeiro, objeto empresa — cadastro salvo (dados: {"origem_modulo": ...}).
- "pagamento_aprovacao" Financeiro, objeto titulo — título a pagar encaminhado para aprovação.
- "titulo_vencido"      Financeiro, objeto titulo — varredura do worker (ocorrencia por título + vencimento).

`disparar` avalia os fluxos ATIVOS compatíveis e devolve as execuções (novas ou já existentes para a mesma ocorrência:
idempotente). Nunca levanta erro por causa de um fluxo: falha vira execução em "excecao". Não faz commit.

Outras funções estáveis (usadas pelas rotas do Núcleo/Financeiro e pelo Comercial):
- `tarefa_concluida(db, atividade, usuario_id)` — chame ao concluir uma atividade ligada a execução (fecha
  "tarefa_criada"/"distribuido" quando todas as tarefas da execução terminaram).
- `aprovado_em_aprovacoes(db, titulo, usuario)` — aprovação feita pela tela Aprovações fecha a execução pendente.
- `simular(...)` — o que aconteceria, SEM gravar (Entradas de teste).
- `decidir(...)` — decisão humana (levanta `DadosAlterados` quando o objeto mudou: a rota devolve 409).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import audit
from app.core.config import settings
from app.core.db import agora, hoje
from app.core.models import Usuario
from app.domain import RegraViolada
from app.domain import fluxos as dom
from app.domain import titulos as dom_titulos
from app.domain.contatos import normalizar_email
from app.modules.comercial.models import (
    Atividade,
    Etapa,
    Funil,
    Oportunidade,
    OportunidadeEtapaEntrada,
    Playbook,
    PlaybookVersao,
    Proposta,
)
from app.modules.financeiro.models import Cobranca, Titulo
from app.modules.nucleo.models import Empresa, Pessoa
from app.modules.orquestracao.models import Fluxo, FluxoExecucao, FluxoVersao

log = logging.getLogger(__name__)

# acesso à ÁREA (mesmo critério das Automações): quem pode receber trabalho / ver execuções do módulo
PERMISSAO_DA_AREA = {"comercial": "comercial.atividades.ver", "financeiro": "financeiro.cobrancas.ver"}
# quem pode ser o responsável designado de cada etapa humana
PERMISSAO_RESPONSAVEL = {
    ("revisao", "comercial"): "comercial.atividades.ver",
    ("revisao", "financeiro"): "financeiro.cobrancas.ver",
    ("aprovacao", "comercial"): "comercial.propostas.editar",
    ("aprovacao", "financeiro"): "financeiro.aprovacoes.editar",
    ("tarefa", "financeiro"): "financeiro.cobrancas.ver",
}
APROVAR_PAGAMENTO = "financeiro.aprovacoes.editar"
ABERTAS = ("aguardando_revisao", "aguardando_aprovacao", "em_ajustes")
AREA = {"comercial": "Comercial", "financeiro": "Financeiro"}


class DadosAlterados(Exception):
    """O objeto mudou desde a análise: a decisão foi interrompida (a rota faz commit do histórico e devolve 409)."""

    def __init__(self, mensagem: str, revisao_atual: str) -> None:
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.revisao_atual = revisao_atual


# ================================================================================================ pessoas e nomes
def elegiveis(db: Session, permissao: str) -> set[int]:
    """Usuários ATIVOS, com acesso ao sistema e com a permissão."""
    us = db.scalars(select(Usuario).where(Usuario.ativo.is_(True)))
    return {u.id for u in us if getattr(u, "acesso_sistema", True) and u.pode(permissao)}


def nome_usuario(db: Session, uid: int | None) -> str | None:
    if not uid:
        return None
    u = db.get(Usuario, uid)
    return u.nome if u else None


def nomes(db: Session) -> dom.Nomes:
    return dom.Nomes(
        usuarios={u.id: u.nome for u in db.scalars(select(Usuario))},
        funis={f.id: f.nome for f in db.scalars(select(Funil))},
        etapas={e.id: e.nome for e in db.scalars(select(Etapa))},
        playbooks={p.id: p.nome for p in db.scalars(select(Playbook))},
    )


def validar_referencias(db: Session, modelo: str, aplicacao: str, config: dict) -> dict:
    """Confere no banco o que o domínio não vê: pessoas ativas com acesso, funil/etapa, roteiro específico.
    Devolve o config com o funil/etapa do roteiro específico preenchidos (para o conflito e a frase)."""
    for modulo in dom.ramos(aplicacao):
        ramo = config.get(modulo) or {}
        try:
            if modelo == "distribuicao":
                dom.validar_pessoas(ramo.get("participantes") or [], elegiveis(db, PERMISSAO_DA_AREA[modulo]),
                                    area=AREA[modulo], rotulo="participante")
            elif ramo.get("responsavel_id"):
                perm = PERMISSAO_RESPONSAVEL.get((modelo, modulo), PERMISSAO_DA_AREA[modulo])
                dom.validar_pessoas([ramo["responsavel_id"]], elegiveis(db, perm), area=AREA[modulo])
            regra = ramo.get("regra") or {}
            if modelo == "tarefa" and modulo == "comercial" and regra.get("etapa_id"):
                e = db.get(Etapa, regra["etapa_id"])
                if e is None or e.funil_id != regra.get("funil_id"):
                    raise RegraViolada("A etapa escolhida não pertence ao funil. Escolha a etapa de novo.")
            pb = ramo.get("playbook") or {}
            if pb.get("modo") == "especifico" and pb.get("playbook_id"):
                p = db.get(Playbook, pb["playbook_id"])
                if p is None:
                    raise RegraViolada("Roteiro específico não encontrado. Escolha outro ou use Automático.")
                pb["funil_id"], pb["etapa_id"] = p.funil_id, p.etapa_id
        except RegraViolada as e:
            if aplicacao == "geral":
                raise RegraViolada(f"{AREA[modulo]}: {e.mensagem}") from None
            raise
    # roteiro específico × etapa da regra (agora que o funil/etapa do roteiro é conhecido)
    if modelo == "tarefa" and "comercial" in config:
        pb, reg = config["comercial"].get("playbook") or {}, config["comercial"].get("regra") or {}
        if pb.get("modo") == "especifico" and pb.get("etapa_id") and reg.get("etapa_id") and (
                pb.get("funil_id"), pb.get("etapa_id")) != (reg.get("funil_id"), reg.get("etapa_id")):
            raise RegraViolada("O roteiro específico pertence a outro funil ou etapa. Escolha o roteiro da etapa da "
                               "regra ou use Automático.")
    return config


def definicao(f: Fluxo) -> dom.DefFluxo:
    return dom.DefFluxo(f.id, f.nome, f.modelo, f.aplicacao, f.config or {})


def conflitos(db: Session, f: Fluxo, config: dict | None = None) -> list[dom.Conflito]:
    ativos = [definicao(o) for o in db.scalars(select(Fluxo).where(Fluxo.situacao == "ativo", Fluxo.id != (f.id or 0)))]
    novo = dom.DefFluxo(f.id, f.nome, f.modelo, f.aplicacao, config if config is not None else (f.config or {}))
    return dom.conflitos(novo, ativos)


# ================================================================================================ versões
def versao_vigente(db: Session, f: Fluxo) -> FluxoVersao | None:
    return db.scalar(select(FluxoVersao).where(FluxoVersao.fluxo_id == f.id, FluxoVersao.versao == f.versao))


def publicar_versao(db: Session, f: Fluxo, autor_id: int | None) -> FluxoVersao:
    """Snapshot imutável da definição atual. Se a versão corrente já tem snapshot diferente, cria a próxima."""
    atual = versao_vigente(db, f)
    if atual is not None:
        if (atual.config, atual.nome, atual.modelo, atual.aplicacao) == (f.config, f.nome, f.modelo, f.aplicacao):
            return atual
        f.versao = (f.versao or 1) + 1
    v = FluxoVersao(fluxo_id=f.id, versao=f.versao, nome=f.nome, modelo=f.modelo, aplicacao=f.aplicacao,
                    config=f.config, autor_id=autor_id)
    db.add(v)
    db.flush()
    return v


# ================================================================================================ objetos
def carregar(db: Session, objeto_tipo: str, objeto_id: int) -> Any:
    modelo = {"empresa": Empresa, "proposta": Proposta, "titulo": Titulo, "oportunidade": Oportunidade}.get(objeto_tipo)
    return db.get(modelo, objeto_id) if modelo else None


def revisao_objeto(db: Session, objeto_tipo: str, obj: Any) -> str | None:
    """Carimbo do conteúdo analisado (proposta: versão + total + desconto + condição + validade + última versão da
    oportunidade; título: valor + vencimento + saldo + fornecedor; empresa: nome + e-mail financeiro)."""
    if obj is None:
        return None
    if objeto_tipo == "proposta":
        ultima = db.scalar(select(func.max(Proposta.versao)).where(Proposta.oportunidade_id == obj.oportunidade_id))
        return dom.carimbo(obj.versao, obj.total, obj.desconto_pct, obj.condicao, obj.validade, ultima)
    if objeto_tipo == "titulo":
        return dom.carimbo(obj.valor_original, obj.vencimento, obj.saldo, obj.empresa_id, obj.status)
    if objeto_tipo == "empresa":
        return dom.carimbo(obj.nome, (obj.email_financeiro or "").strip().lower())
    return None


def rotulo_objeto(db: Session, objeto_tipo: str, obj: Any) -> str:
    if obj is None:
        return "Registro não encontrado"
    if objeto_tipo == "empresa":
        return obj.nome
    if objeto_tipo == "oportunidade":
        emp = db.get(Empresa, obj.empresa_id) if obj.empresa_id else None
        return f"{obj.titulo} · {emp.nome}" if emp else obj.titulo
    if objeto_tipo == "proposta":
        emp = db.get(Empresa, obj.empresa_id)
        return f"{obj.titulo} · versão {obj.versao}" + (f" · {emp.nome}" if emp else "")
    if objeto_tipo == "titulo":
        emp = db.get(Empresa, obj.empresa_id)
        return f"{obj.descricao}" + (f" · {emp.nome}" if emp else "")
    return str(obj)


def _empresa_id(objeto_tipo: str, obj: Any) -> int | None:
    if objeto_tipo == "empresa":
        return obj.id
    return getattr(obj, "empresa_id", None)


def variaveis(db: Session, objeto_tipo: str, obj: Any, responsavel_id: int | None) -> dict[str, str | None]:
    emp_id = _empresa_id(objeto_tipo, obj)
    emp = db.get(Empresa, emp_id) if emp_id else None
    op = None
    if objeto_tipo == "oportunidade":
        op = obj
    elif objeto_tipo == "proposta":
        op = db.get(Oportunidade, obj.oportunidade_id)
    elif objeto_tipo == "titulo" and obj.origem_oportunidade_id:
        op = db.get(Oportunidade, obj.origem_oportunidade_id)
    contato = db.get(Pessoa, op.contato_id) if op is not None and op.contato_id else None
    etapa = db.get(Etapa, op.etapa_id) if op is not None and op.etapa_id else None
    return {"empresa": emp.nome if emp else None, "contato": contato.nome if contato else None,
            "oportunidade": op.titulo if op is not None else None,
            "titulo": obj.descricao if objeto_tipo == "titulo" else None,
            "etapa": etapa.nome if etapa else None, "responsavel": nome_usuario(db, responsavel_id)}


def _data_local(instante) -> date:
    if instante is None:
        return hoje()
    if instante.tzinfo is None:
        return instante.date()
    return instante.astimezone(ZoneInfo(settings.fuso)).date()


# ================================================================================================ avaliação (sem gravar)
@dataclass
class Plano:
    atende: bool
    motivo: str | None = None  # por que não atende / por que virou exceção
    situacao: str | None = None
    responsavel_id: int | None = None
    tarefa: str | None = None
    prazo: date | None = None
    playbook_versao: PlaybookVersao | None = None
    playbook_obs: str | None = None
    exige_consulta: bool = False
    revisao: str | None = None
    regra: str | None = None
    entrada: OportunidadeEtapaEntrada | None = None
    extras: dict[str, Any] = field(default_factory=dict)


def _playbook_para(db: Session, ramo: dict, op: Oportunidade | None, entrada_etapa: tuple | None
                   ) -> tuple[PlaybookVersao | None, str | None]:
    """Roteiro do ramo comercial: automático (ativo do funil+etapa no momento da atribuição) ou específico."""
    pb = ramo.get("playbook") or {}
    modo = pb.get("modo") or "nenhum"
    if modo == "nenhum" or op is None:
        return None, None
    funil_id, etapa_id = entrada_etapa or (op.funil_id, op.etapa_id)
    if modo == "automatico":
        from app.modules.comercial import servico_playbook

        v = servico_playbook.versao_ativa(db, funil_id, etapa_id)
        if v is None:
            f, e = db.get(Funil, funil_id) if funil_id else None, db.get(Etapa, etapa_id) if etapa_id else None
            return None, (f"Roteiro ausente para o funil {f.nome if f else '—'}, etapa {e.nome if e else '—'}.")
        return v, None
    p = db.get(Playbook, pb.get("playbook_id")) if pb.get("playbook_id") else None
    if p is None or not p.ativo or p.versao_atual_id is None:
        return None, "O roteiro específico configurado está pausado ou não existe."
    if p.etapa_id and (p.funil_id, p.etapa_id) != (funil_id, etapa_id):
        return None, "O roteiro específico é de outro funil ou etapa."
    return db.get(PlaybookVersao, p.versao_atual_id), None


def _resp_ok(db: Session, uid: int | None, permissao: str) -> bool:
    return bool(uid) and uid in elegiveis(db, permissao)


def _carteira(db: Session, modulo: str, ids: list[int]) -> dict[int, int]:
    if modulo == "comercial":
        rows = db.execute(select(Oportunidade.responsavel_id, func.count(Oportunidade.id))
                          .where(Oportunidade.resultado == "aberta", Oportunidade.responsavel_id.in_(ids))
                          .group_by(Oportunidade.responsavel_id))
    else:
        rows = db.execute(select(Cobranca.responsavel_id, func.count(Cobranca.id))
                          .where(Cobranca.situacao != "resolvida", Cobranca.responsavel_id.in_(ids))
                          .group_by(Cobranca.responsavel_id))
    return {uid: n for uid, n in rows}


def _titulo_vencido(t: Titulo, atraso: int, dia: date) -> str | None:
    if t.direcao != "receber":
        return "Só títulos a receber entram nesta regra."
    if t.status not in ("aberto", "parcial") or t.saldo <= 0:
        return "O título não tem saldo em aberto."
    if dom.dias_de_atraso(t.vencimento, dia) < atraso:
        return f"O título ainda não tem {atraso} dia(s) de atraso."
    return None


def avaliar(db: Session, *, modelo: str, ramo: dict, modulo: str, estado: dict | None, objeto_tipo: str, obj: Any,
            dados: dict | None, ocorrencia: str | None, dia: date, responsavel_forcado: int | None = None) -> Plano:
    """O que o ramo faria com o objeto (NÃO grava nada; a aplicação do roteiro só é criada em `_aplicar`)."""
    dados = dados or {}
    nm = nomes(db)
    regra_txt = dom.regra_texto(modelo, modulo, ramo, nm)
    if obj is None:
        return Plano(False, "O registro de entrada não está mais disponível.", regra=regra_txt)
    if dom.OBJETOS[(modelo, modulo)] != objeto_tipo:
        return Plano(False, "A entrada não é do tipo tratado por este ramo do fluxo.", regra=regra_txt)
    r = ramo.get("regra") or {}
    prazo_dias = ramo.get("prazo_dias") or 0
    base = dia
    p = Plano(True, regra=regra_txt, revisao=revisao_objeto(db, objeto_tipo, obj))
    texto = ramo.get("tarefa") or dom.TAREFA_PADRAO[(modelo, modulo)]

    if modelo == "revisao":
        if (obj.email_financeiro or "").strip():
            return Plano(False, "O cadastro já tem e-mail financeiro.", regra=regra_txt)
        if not obj.ativo:
            return Plano(False, "Cadastro inativo.", regra=regra_txt)
        p.situacao, p.responsavel_id = "aguardando_revisao", responsavel_forcado or ramo.get("responsavel_id")
        perm = PERMISSAO_RESPONSAVEL[(modelo, modulo)]
    elif modelo == "aprovacao" and modulo == "comercial":
        if obj.status != "em_aprovacao":
            return Plano(False, "A proposta não está encaminhada para aprovação.", regra=regra_txt)
        if not dom.maior_que(obj.desconto_pct or 0, r.get("desconto_pct") or 0):
            return Plano(False, "O desconto não é maior que o percentual da regra.", regra=regra_txt)
        escopo = dom._escopo_playbook(ramo)
        if escopo:
            op = db.get(Oportunidade, obj.oportunidade_id)
            if op is None or (op.funil_id, op.etapa_id) != escopo:
                return Plano(False, "A oportunidade não está na etapa do roteiro específico.", regra=regra_txt)
        p.situacao, p.responsavel_id = "aguardando_aprovacao", responsavel_forcado or ramo.get("responsavel_id")
        perm = PERMISSAO_RESPONSAVEL[(modelo, modulo)]
    elif modelo == "aprovacao":
        if obj.direcao != "pagar":
            return Plano(False, "Só contas a pagar passam por aprovação.", regra=regra_txt)
        if obj.status in ("rascunho", "cancelado") or obj.aprovacao == "aprovado":
            return Plano(False, "O título não está aguardando aprovação.", regra=regra_txt)
        if not dom.maior_que(obj.valor_original, r.get("valor_limite") or 0):
            return Plano(False, "O valor não é maior que o limite da regra.", regra=regra_txt)
        p.situacao, p.responsavel_id = "aguardando_aprovacao", responsavel_forcado or ramo.get("responsavel_id")
        perm = PERMISSAO_RESPONSAVEL[(modelo, modulo)]
    elif modelo == "distribuicao" and modulo == "comercial":
        if obj.resultado != "aberta":
            return Plano(False, "A oportunidade já foi encerrada.", regra=regra_txt)
        origem = (dados.get("origem") or obj.origem or "").strip()
        if r.get("origem") != "Todas" and origem.casefold() != (r.get("origem") or "").casefold():
            return Plano(False, f"Origem do lead ({origem or 'não informada'}) diferente da regra.", regra=regra_txt)
        perm = PERMISSAO_DA_AREA[modulo]
        p.situacao = "distribuido"
    elif modelo == "distribuicao":
        motivo = _titulo_vencido(obj, r.get("atraso_minimo_dias") or 1, dia)
        if motivo:
            return Plano(False, motivo, regra=regra_txt)
        aberta = db.scalar(select(Cobranca.id).where(Cobranca.titulo_id == obj.id, Cobranca.situacao != "resolvida")
                           .limit(1))
        if aberta:
            return Plano(False, "O título já tem uma cobrança em acompanhamento.", regra=regra_txt)
        perm = PERMISSAO_DA_AREA[modulo]
        p.situacao = "distribuido"
    elif modelo == "tarefa" and modulo == "comercial":
        if obj.resultado != "aberta":
            return Plano(False, "A oportunidade já foi encerrada.", regra=regra_txt)
        entrada = None
        if ocorrencia:
            entrada = db.scalar(select(OportunidadeEtapaEntrada).where(OportunidadeEtapaEntrada.ocorrencia == ocorrencia))
        if entrada is None:
            from app.modules.comercial import servico_playbook

            entrada = servico_playbook.entrada_atual(db, obj)
        funil_id, etapa_id = (entrada.funil_id, entrada.etapa_id) if entrada else (obj.funil_id, obj.etapa_id)
        if (funil_id, etapa_id) != (r.get("funil_id"), r.get("etapa_id")):
            return Plano(False, "A oportunidade não entrou na etapa do funil da regra.", regra=regra_txt)
        p.entrada = entrada
        base = _data_local(entrada.entrou_em) if entrada else dia
        p.situacao, p.responsavel_id = "tarefa_criada", responsavel_forcado or obj.responsavel_id
        perm = PERMISSAO_DA_AREA[modulo]
        p.playbook_versao, p.playbook_obs = _playbook_para(db, ramo, obj, (funil_id, etapa_id))
        p.exige_consulta = bool(ramo.get("exigir_consulta")) and p.playbook_versao is not None
        if ramo.get("exigir_consulta") and (ramo.get("playbook") or {}).get("modo") != "nenhum" \
                and p.playbook_versao is None:
            p.situacao, p.motivo = "excecao", f"Roteiro exigido não encontrado. {p.playbook_obs or ''}".strip()
    else:  # tarefa financeira
        motivo = _titulo_vencido(obj, r.get("atraso_minimo_dias") or 1, dia)
        if motivo:
            return Plano(False, motivo, regra=regra_txt)
        p.situacao = "tarefa_criada"
        p.responsavel_id = responsavel_forcado or (obj.responsavel_id if ramo.get("responsavel") == "registro"
                                                   else ramo.get("responsavel_id"))
        perm = PERMISSAO_RESPONSAVEL[(modelo, modulo)]

    if modelo == "distribuicao":
        participantes = ramo.get("participantes") or []
        if responsavel_forcado:
            escolhido = responsavel_forcado if _resp_ok(db, responsavel_forcado, perm) else None
        else:
            carteira = _carteira(db, modulo, participantes) if ramo.get("forma") == "menor_carteira" else None
            escolhido = dom.escolher_participante(participantes, elegiveis(db, perm), ramo.get("forma") or "alternada",
                                                  ultimo_id=((estado or {}).get(modulo) or {}).get("ultimo_id"),
                                                  carteira=carteira)
        p.responsavel_id = escolhido
        if escolhido is None:
            p.situacao, p.motivo = "excecao", "Sem responsável elegível: nenhum participante ativo com acesso à área."
    elif p.situacao != "excecao" and not _resp_ok(db, p.responsavel_id, perm):
        quem = nome_usuario(db, p.responsavel_id) or "não informado"
        p.situacao, p.motivo = "excecao", f"Responsável sem acesso ativo à área: {quem}."
    p.prazo = dom.somar_dias_uteis(base, int(prazo_dias))
    p.tarefa = dom.renderizar_tarefa(texto, variaveis(db, objeto_tipo, obj, p.responsavel_id))
    return p


# ================================================================================================ gravação
def _hist(exe: FluxoExecucao, acao: str, texto: str, *, usuario_id: int | None = None, de: str | None = None,
          para: str | None = None, motivo: str | None = None, **extra: Any) -> None:
    item = {"quando": agora().isoformat(), "usuario_id": usuario_id, "acao": acao, "texto": texto, "de": de,
            "para": para, "motivo": motivo, **extra}
    exe.historico = [*(exe.historico or []), item]


def _auditar(db: Session, usuario_id: int | None, acao: str, exe: FluxoExecucao, descricao: str,
             antes: dict | None = None, depois: dict | None = None) -> None:
    u = db.get(Usuario, usuario_id) if usuario_id else None
    audit.registrar(db, usuario=u, acao=acao, entidade="fluxo_execucao", entidade_id=exe.id, descricao=descricao,
                    antes=antes, depois=depois)


def _criar_tarefa(db: Session, exe: FluxoExecucao, *, assunto: str, responsavel_id: int, prazo: date, modulo: str,
                  empresa_id: int | None = None, oportunidade_id: int | None = None, titulo_id: int | None = None,
                  objetivo: str | None = None, playbook_versao_id: int | None = None,
                  playbook_aplicacao_id: int | None = None, exige_consulta: bool = False,
                  usuario_id: int | None = None) -> Atividade:
    a = Atividade(assunto=assunto[:200], tipo="tarefa", responsavel_id=responsavel_id, empresa_id=empresa_id,
                  oportunidade_id=oportunidade_id, prazo=prazo, objetivo=objetivo, origem="automacao",
                  status="pendente", modulo=modulo, titulo_id=titulo_id, fluxo_execucao_id=exe.id,
                  playbook_versao_id=playbook_versao_id, playbook_aplicacao_id=playbook_aplicacao_id,
                  exige_consulta=exige_consulta, participantes_ids=[])
    db.add(a)
    db.flush()
    _hist(exe, "tarefa", f"Tarefa atribuída a {nome_usuario(db, responsavel_id)}: {a.assunto}", usuario_id=usuario_id,
          atividade_id=a.id)
    return a


def _anexar_playbook(db: Session, op: Oportunidade, versao: PlaybookVersao | None,
                     entrada: OportunidadeEtapaEntrada | None) -> tuple[int | None, int | None]:
    if versao is None:
        return None, None
    from app.modules.comercial import servico_playbook

    if entrada is None:
        entrada = servico_playbook.entrada_atual(db, op)
    ap = servico_playbook.obter_ou_criar_aplicacao(db, op, entrada, versao)
    return versao.id, ap.id


def _aplicar(db: Session, exe: FluxoExecucao, f_nome: str, modelo: str, ramo: dict, modulo: str, obj: Any,
             plano: Plano, fluxo: Fluxo | None, usuario_id: int | None) -> None:
    """Grava o resultado do plano na execução (nova ou reprocessada)."""
    exe.situacao = plano.situacao
    exe.prazo = plano.prazo
    exe.objeto_revisao = plano.revisao
    exe.motivo = plano.motivo if plano.situacao == "excecao" else exe.motivo
    exe.responsavel_atual_id = plano.responsavel_id if plano.situacao != "excecao" else None
    if plano.situacao == "excecao":
        _hist(exe, "excecao", plano.motivo or "Exceção registrada.", usuario_id=usuario_id)
        return
    quem = nome_usuario(db, plano.responsavel_id)
    if plano.situacao in dom.AGUARDANDO:
        _hist(exe, "aguardando", f"Aguardando decisão de {quem}: {plano.tarefa}", usuario_id=usuario_id,
              assunto=plano.tarefa)
        return
    if modelo == "distribuicao" and modulo == "comercial":
        op: Oportunidade = obj
        op.responsavel_id = plano.responsavel_id
        if op.contato_id:
            c = db.get(Pessoa, op.contato_id)
            if c is not None:
                c.responsavel_id = plano.responsavel_id
        if op.empresa_id:
            e = db.get(Empresa, op.empresa_id)
            if e is not None and e.responsavel_id is None:
                e.responsavel_id = plano.responsavel_id
        forma = "alternância" if ramo.get("forma", "alternada") == "alternada" else "menor carteira"
        _hist(exe, "distribuido", f"Lead atribuído a {quem} por {forma}", usuario_id=usuario_id)
        _criar_tarefa(db, exe, assunto=plano.tarefa or "Primeiro contato", responsavel_id=plano.responsavel_id,
                      prazo=plano.prazo, modulo="comercial", empresa_id=op.empresa_id, oportunidade_id=op.id,
                      objetivo=f"Fluxo: {f_nome}", usuario_id=usuario_id)
    elif modelo == "distribuicao":
        t: Titulo = obj
        cob = Cobranca(assunto=f"Cobrança · {t.descricao}"[:200], titulo_id=t.id, responsavel_id=plano.responsavel_id,
                       canal="ligacao", situacao="em_acompanhamento", proximo_contato=plano.prazo,
                       historico=f"Distribuída automaticamente pelo fluxo {f_nome}.")
        db.add(cob)
        db.flush()
        forma = "alternância" if ramo.get("forma", "alternada") == "alternada" else "menor carteira"
        _hist(exe, "distribuido", f"Cobrança atribuída a {quem} por {forma}", usuario_id=usuario_id,
              cobranca_id=cob.id)
        _criar_tarefa(db, exe, assunto=plano.tarefa or "Cobrança", responsavel_id=plano.responsavel_id,
                      prazo=plano.prazo, modulo="financeiro", empresa_id=t.empresa_id, titulo_id=t.id,
                      objetivo=f"Fluxo: {f_nome}", usuario_id=usuario_id)
    elif modelo == "tarefa" and modulo == "comercial":
        op = obj
        pv_id, ap_id = _anexar_playbook(db, op, plano.playbook_versao, plano.entrada)
        if pv_id:
            _hist(exe, "playbook", f"Roteiro indicado: {plano.playbook_versao.nome} (versão "
                                   f"{plano.playbook_versao.versao})" + (" · consulta obrigatória"
                                                                         if plano.exige_consulta else ""),
                  usuario_id=usuario_id, playbook_versao_id=pv_id, playbook_aplicacao_id=ap_id)
        elif plano.playbook_obs:
            _hist(exe, "playbook", plano.playbook_obs, usuario_id=usuario_id)
        _criar_tarefa(db, exe, assunto=plano.tarefa or "Próximo passo", responsavel_id=plano.responsavel_id,
                      prazo=plano.prazo, modulo="comercial", empresa_id=op.empresa_id, oportunidade_id=op.id,
                      objetivo=f"Fluxo: {f_nome}", playbook_versao_id=pv_id, playbook_aplicacao_id=ap_id,
                      exige_consulta=plano.exige_consulta and pv_id is not None, usuario_id=usuario_id)
        op.proxima_acao, op.proxima_acao_prazo = (plano.tarefa or "")[:300], plano.prazo
    else:  # tarefa financeira
        t = obj
        _criar_tarefa(db, exe, assunto=plano.tarefa or "Acompanhar título", responsavel_id=plano.responsavel_id,
                      prazo=plano.prazo, modulo="financeiro", empresa_id=t.empresa_id, titulo_id=t.id,
                      objetivo=f"Fluxo: {f_nome}", usuario_id=usuario_id)
    if modelo == "distribuicao" and fluxo is not None:
        estado = dict(fluxo.estado or {})
        estado[modulo] = {**(estado.get(modulo) or {}), "ultimo_id": plano.responsavel_id}
        fluxo.estado = estado


def _ramo(versao: FluxoVersao, modulo: str) -> dict:
    return (versao.config or {}).get(modulo) or {}


def _execucao_aberta(db: Session, fluxo_id: int, modulo: str, objeto_tipo: str, objeto_id: int) -> FluxoExecucao | None:
    return db.scalar(select(FluxoExecucao).where(
        FluxoExecucao.fluxo_id == fluxo_id, FluxoExecucao.modulo == modulo, FluxoExecucao.objeto_tipo == objeto_tipo,
        FluxoExecucao.objeto_id == objeto_id, FluxoExecucao.situacao.in_(ABERTAS)).order_by(FluxoExecucao.id.desc())
        .limit(1))


def _processar(db: Session, f: Fluxo, versao: FluxoVersao, *, evento: str, modulo: str, objeto_tipo: str,
               objeto_id: int, ocorrencia: str, dados: dict | None, usuario_id: int | None) -> FluxoExecucao | None:
    ramo = _ramo(versao, modulo)
    obj = carregar(db, objeto_tipo, objeto_id)
    # revisão/aprovação: uma solicitação aberta por objeto (reenvio após ajustes reabre a mesma)
    if f.modelo in ("revisao", "aprovacao"):
        aberta = _execucao_aberta(db, f.id, modulo, objeto_tipo, objeto_id)
        if aberta is not None:
            if aberta.situacao == "em_ajustes":
                ramo_aberta = _ramo(db.get(FluxoVersao, aberta.fluxo_versao_id), modulo)
                plano = avaliar(db, modelo=f.modelo, ramo=ramo_aberta, modulo=modulo, estado=f.estado, objeto_tipo=objeto_tipo, obj=obj, dados=dados,
                                ocorrencia=ocorrencia, dia=hoje())
                if plano.atende and plano.situacao in dom.AGUARDANDO:
                    de = aberta.situacao
                    _aplicar(db, aberta, f.nome, f.modelo, ramo_aberta, modulo, obj, plano, f, usuario_id)
                    _hist(aberta, "reenviar", "Reenviado para nova análise", usuario_id=usuario_id, de=de,
                          para=aberta.situacao)
            return aberta
    plano = avaliar(db, modelo=f.modelo, ramo=ramo, modulo=modulo, estado=f.estado, objeto_tipo=objeto_tipo, obj=obj,
                    dados=dados, ocorrencia=ocorrencia, dia=hoje())
    if not plano.atende:
        return None
    exe = FluxoExecucao(fluxo_id=f.id, fluxo_versao_id=versao.id, modulo=modulo, evento=evento, ocorrencia=ocorrencia,
                        objeto_tipo=objeto_tipo, objeto_id=objeto_id, situacao=plano.situacao or "excecao",
                        historico=[], teste=False)
    db.add(exe)
    db.flush()
    _hist(exe, "entrada", f"Entrada recebida: {rotulo_objeto(db, objeto_tipo, obj)}", usuario_id=usuario_id,
          assunto=plano.tarefa, dados=_dados_json(dados))
    _hist(exe, "regra", f"Regra atendida em {AREA[modulo]}: {plano.regra}", usuario_id=usuario_id)
    _aplicar(db, exe, f.nome, f.modelo, ramo, modulo, obj, plano, f, usuario_id)
    _auditar(db, usuario_id, "fluxo.executar", exe,
             f"{f.nome} (v{versao.versao}) · {rotulo_objeto(db, objeto_tipo, obj)} · "
             f"{dom.ROTULO_SITUACAO.get(exe.situacao, exe.situacao)}",
             depois={"fluxo_id": f.id, "versao": versao.versao, "modulo": modulo, "evento": evento,
                     "ocorrencia": ocorrencia, "situacao": exe.situacao, "responsavel_id": exe.responsavel_atual_id})
    return exe


def _dados_json(dados: dict | None) -> dict:
    """Dados do evento guardados no histórico (reprocessar uma exceção usa os mesmos dados da entrada)."""
    return {k: (v if isinstance(v, (str, int, float, bool)) or v is None else str(v)) for k, v in (dados or {}).items()}


def dados_da_entrada(exe: FluxoExecucao) -> dict:
    for h in exe.historico or []:
        if h.get("acao") == "entrada":
            return h.get("dados") or {}
    return {}


def _existente(db: Session, fluxo_id: int, modulo: str, ocorrencia: str) -> FluxoExecucao | None:
    return db.scalar(select(FluxoExecucao).where(FluxoExecucao.fluxo_id == fluxo_id, FluxoExecucao.modulo == modulo,
                                                 FluxoExecucao.ocorrencia == ocorrencia))


def disparar(db: Session, *, evento: str, modulo: str, objeto_tipo: str, objeto_id: int, ocorrencia: str,
             dados: dict[str, Any] | None = None, usuario_id: int | None = None) -> list:
    """Avalia os fluxos ATIVOS do evento no módulo e devolve as execuções (idempotente pela ocorrência)."""
    if modulo not in dom.MODULOS or not ocorrencia:
        return []
    modelos = [m for m in dom.MODELOS if dom.EVENTOS.get((m, modulo)) == evento]
    if not modelos:
        return []
    fluxos = list(db.scalars(select(Fluxo).where(Fluxo.situacao == "ativo", Fluxo.modelo.in_(modelos),
                                                 Fluxo.aplicacao.in_((modulo, "geral"))).order_by(Fluxo.id)))
    out: list[FluxoExecucao] = []
    for f in fluxos:
        existente = _existente(db, f.id, modulo, ocorrencia)
        if existente is not None:  # reentrega da mesma ocorrência: devolve a execução já criada (AC13)
            out.append(existente)
            continue
        versao = versao_vigente(db, f)
        if versao is None:
            continue
        try:
            with db.begin_nested():
                exe = _processar(db, f, versao, evento=evento, modulo=modulo, objeto_tipo=objeto_tipo,
                                 objeto_id=objeto_id, ocorrencia=ocorrencia, dados=dados, usuario_id=usuario_id)
            if exe is not None:
                out.append(exe)
        except IntegrityError:  # outra transação tratou a mesma ocorrência ao mesmo tempo
            existente = _existente(db, f.id, modulo, ocorrencia)
            if existente is not None:
                out.append(existente)
        except Exception as e:  # noqa: BLE001 — um fluxo com problema não derruba a gravação de quem disparou
            log.exception("Fluxo %s falhou na ocorrência %s", f.id, ocorrencia)
            motivo = e.mensagem if isinstance(e, RegraViolada) else "Falha ao processar a entrada. Tente novamente."
            try:
                with db.begin_nested():
                    exe = FluxoExecucao(fluxo_id=f.id, fluxo_versao_id=versao.id, modulo=modulo, evento=evento,
                                        ocorrencia=ocorrencia, objeto_tipo=objeto_tipo, objeto_id=objeto_id,
                                        situacao="excecao", motivo=motivo, historico=[], teste=False)
                    db.add(exe)
                    db.flush()
                    _hist(exe, "entrada", "Entrada recebida", usuario_id=usuario_id, dados=_dados_json(dados))
                    _hist(exe, "excecao", motivo, usuario_id=usuario_id)
                    _auditar(db, usuario_id, "fluxo.executar", exe, f"{f.nome}: exceção — {motivo}",
                             depois={"situacao": "excecao", "ocorrencia": ocorrencia})
                out.append(exe)
            except Exception:  # noqa: BLE001
                log.exception("Não foi possível registrar a exceção do fluxo %s", f.id)
    return out


# ================================================================================================ decisões
def _revisao_atual(db: Session, exe: FluxoExecucao) -> str | None:
    return revisao_objeto(db, exe.objeto_tipo, carregar(db, exe.objeto_tipo, exe.objeto_id))


def _resp_correcao(db: Session, exe: FluxoExecucao, obj: Any) -> int | None:
    """Quem corrige depois de "Solicitar ajustes": o responsável do cadastro/proposta/título."""
    return getattr(obj, "responsavel_id", None) or exe.responsavel_atual_id


def _tarefa_pos_aprovacao(db: Session, exe: FluxoExecucao, f_nome: str, ramo: dict, obj: Any,
                          usuario_id: int | None) -> Atividade | None:
    dia = hoje()
    prazo = dom.somar_dias_uteis(dia, int(ramo.get("prazo_dias") or 0))
    if exe.objeto_tipo == "proposta":
        op = db.get(Oportunidade, obj.oportunidade_id)
        emp = db.get(Empresa, obj.empresa_id)
        versao, obs = _playbook_para(db, ramo, op, None)
        pv_id, ap_id = _anexar_playbook(db, op, versao, None) if op is not None else (None, None)
        if obs:
            _hist(exe, "playbook", obs, usuario_id=usuario_id)
        exige = bool(ramo.get("exigir_consulta")) and pv_id is not None
        return _criar_tarefa(db, exe, assunto=f"Enviar proposta aprovada para {emp.nome if emp else 'o cliente'}",
                             responsavel_id=obj.responsavel_id, prazo=prazo, modulo="comercial",
                             empresa_id=obj.empresa_id, oportunidade_id=obj.oportunidade_id,
                             objetivo=f"Fluxo: {f_nome} · proposta versão {obj.versao}", playbook_versao_id=pv_id,
                             playbook_aplicacao_id=ap_id, exige_consulta=exige, usuario_id=usuario_id)
    if exe.objeto_tipo == "titulo":
        emp = db.get(Empresa, obj.empresa_id)
        return _criar_tarefa(db, exe, assunto=f"Programar pagamento · {obj.descricao} · {emp.nome if emp else ''}"
                             .strip(" ·"), responsavel_id=obj.responsavel_id, prazo=prazo, modulo="financeiro",
                             empresa_id=obj.empresa_id, titulo_id=obj.id, objetivo=f"Fluxo: {f_nome}",
                             usuario_id=usuario_id)
    return None


def pode_decidir(usuario: Usuario, exe: FluxoExecucao) -> bool:
    if usuario.administrador:
        return True
    if exe.situacao == "excecao":
        return usuario.pode("orquestracao.fluxos.editar")
    return exe.responsavel_atual_id == usuario.id


def decidir(db: Session, exe: FluxoExecucao, usuario: Usuario, *, acao: str, motivo: str | None,
            revisao: str | None, email_financeiro: str | None = None, responsavel_id: int | None = None
            ) -> FluxoExecucao:
    """Decisão humana na execução. Valida a ação na situação, o motivo e a revisão do objeto (dados alterados →
    registra no histórico, atualiza o carimbo e levanta `DadosAlterados`). Não faz commit."""
    f = db.get(Fluxo, exe.fluxo_id)
    versao = db.get(FluxoVersao, exe.fluxo_versao_id)
    ramo = _ramo(versao, exe.modulo)
    motivo = dom.validar_decisao(exe.situacao, f.modelo, acao, motivo)
    obj = carregar(db, exe.objeto_tipo, exe.objeto_id)
    if obj is None:
        raise RegraViolada("O registro de origem não está mais disponível.")
    de = exe.situacao

    if acao in ("reprocessar", "atribuir"):
        if acao == "atribuir" and not responsavel_id:
            raise RegraViolada("Escolha a pessoa que assume esta entrada.")
        plano = avaliar(db, modelo=f.modelo, ramo=ramo, modulo=exe.modulo, estado=f.estado,
                        objeto_tipo=exe.objeto_tipo, obj=obj, dados=dados_da_entrada(exe), ocorrencia=exe.ocorrencia,
                        dia=hoje(),
                        responsavel_forcado=responsavel_id if acao == "atribuir" else None)
        if not plano.atende:
            raise RegraViolada(f"A entrada não atende mais à regra: {plano.motivo}")
        if plano.situacao == "excecao":
            raise RegraViolada(plano.motivo or "Ainda não há como tratar esta entrada.")
        _hist(exe, acao, "Exceção tratada: " + ("responsável atribuído manualmente" if acao == "atribuir"
                                                 else "entrada processada novamente"),
              usuario_id=usuario.id, de=de, para=plano.situacao)
        exe.motivo = None
        _aplicar(db, exe, f.nome, f.modelo, ramo, exe.modulo, obj, plano, f, usuario.id)
        _auditar(db, usuario.id, f"fluxo.{acao}", exe, f"{f.nome}: exceção tratada", antes={"situacao": de},
                 depois={"situacao": exe.situacao, "responsavel_id": exe.responsavel_atual_id})
        return exe

    # conteúdo analisado ainda é o atual? (AC16)
    atual = revisao_objeto(db, exe.objeto_tipo, obj)
    if acao != "reenviar" and (revisao != atual or exe.objeto_revisao != atual):
        exe.objeto_revisao = atual
        _hist(exe, "dados_alterados", "Decisão interrompida: os dados do registro mudaram. A versão atual foi "
                                      "encaminhada para nova análise.", usuario_id=usuario.id)
        _auditar(db, usuario.id, "fluxo.dados_alterados", exe, f"{f.nome}: decisão interrompida (dados alterados)")
        raise DadosAlterados("O registro mudou desde a análise. Confira a versão atual antes de decidir.", atual or "")

    nova = dom.proxima_situacao(acao, f.modelo)
    if f.modelo == "revisao":
        e: Empresa = obj
        if email_financeiro is not None and email_financeiro.strip():
            novo = normalizar_email(email_financeiro)
            if novo != (e.email_financeiro or ""):
                antes_e = {"email_financeiro": e.email_financeiro}
                e.email_financeiro = novo
                audit.registrar(db, usuario=usuario, acao="empresa.alterar", entidade="empresa", entidade_id=e.id,
                                descricao=f"{e.nome}: e-mail financeiro preenchido no fluxo {f.nome}",
                                antes=antes_e, depois={"email_financeiro": novo})
        if acao == "concluir" and not (e.email_financeiro or "").strip():
            raise RegraViolada("Preencha um e-mail financeiro válido antes de concluir a revisão.")
        if acao == "reenviar" and not (e.email_financeiro or "").strip():
            raise RegraViolada("Informe o e-mail financeiro para reenviar o cadastro à revisão.")
    elif f.modelo == "aprovacao" and exe.objeto_tipo == "proposta":
        p: Proposta = obj
        if acao in ("aprovar", "ajustes", "reprovar") and p.status != "em_aprovacao":
            raise RegraViolada("A proposta não está mais em aprovação. Abra a proposta para conferir a situação.")
        if acao == "reenviar" and p.status not in ("rascunho", "em_aprovacao"):
            raise RegraViolada("Só uma proposta em rascunho pode voltar para aprovação.")
        p.status = {"aprovar": "aprovada_internamente", "ajustes": "rascunho", "reprovar": "rascunho",
                    "reenviar": "em_aprovacao"}[acao]
    elif f.modelo == "aprovacao" and exe.objeto_tipo == "titulo":
        t: Titulo = obj
        if acao == "aprovar":
            if not usuario.pode(APROVAR_PAGAMENTO):
                raise RegraViolada("Seu perfil não tem alçada para aprovar pagamentos.")
            t.aprovacao = dom_titulos.validar_aprovacao(t.direcao, t.status, t.aprovacao)
            t.aprovado_por_id, t.aprovado_em = usuario.id, agora()

    rotulo = {"concluir": "Revisão concluída", "aprovar": "Aprovado", "ajustes": "Ajustes solicitados",
              "reprovar": "Reprovado", "reenviar": "Corrigido e reenviado para análise"}[acao]
    _hist(exe, acao, rotulo + (f": {motivo}" if motivo else ""), usuario_id=usuario.id, de=de, para=nova,
          motivo=motivo, revisao=atual)
    exe.situacao = nova
    if acao in ("concluir", "aprovar", "reprovar", "ajustes"):
        exe.decidido_por_id, exe.decidido_em = usuario.id, agora()
        exe.motivo = motivo
    if acao == "ajustes":
        exe.responsavel_atual_id = _resp_correcao(db, exe, obj)
    elif acao == "reenviar":
        exe.responsavel_atual_id = ramo.get("responsavel_id") or exe.responsavel_atual_id
        exe.prazo = dom.somar_dias_uteis(hoje(), int(ramo.get("prazo_dias") or 0))
        exe.objeto_revisao = revisao_objeto(db, exe.objeto_tipo, obj)
        exe.motivo = None
    if nova in ("aprovado", "reprovado", "revisado"):
        exe.concluida_em = agora()
    if acao == "aprovar":
        _tarefa_pos_aprovacao(db, exe, f.nome, ramo, obj, usuario.id)
    _auditar(db, usuario.id, f"fluxo.{acao}", exe, f"{f.nome}: {rotulo}" + (f" — {motivo}" if motivo else ""),
             antes={"situacao": de}, depois={"situacao": nova, "motivo": motivo})
    return exe


# ================================================================================================ ganchos
def tarefa_concluida(db: Session, atividade: Atividade, usuario_id: int | None = None) -> None:
    """Chame ao concluir uma atividade: fecha a execução "tarefa_criada"/"distribuido" quando todas as tarefas
    dela estão concluídas. Não faz commit."""
    if not atividade.fluxo_execucao_id:
        return
    exe = db.get(FluxoExecucao, atividade.fluxo_execucao_id)
    if exe is None:
        return
    _hist(exe, "tarefa_concluida", f"Tarefa concluída: {atividade.assunto}", usuario_id=usuario_id,
          atividade_id=atividade.id)
    pendentes = db.scalar(select(func.count(Atividade.id)).where(Atividade.fluxo_execucao_id == exe.id,
                                                                 Atividade.status != "concluida",
                                                                 Atividade.id != atividade.id)) or 0
    if pendentes == 0 and exe.situacao in ("tarefa_criada", "distribuido"):
        de = exe.situacao
        exe.situacao, exe.concluida_em = "concluido", agora()
        _hist(exe, "concluir", "Execução concluída", usuario_id=usuario_id, de=de, para="concluido")


def aprovado_em_aprovacoes(db: Session, titulo: Titulo, usuario: Usuario) -> list[FluxoExecucao]:
    """Pagamento aprovado pela tela Aprovações: fecha as execuções pendentes do título como "aprovado" e cria a
    tarefa de programação (o saldo não muda). Não faz commit."""
    abertas = list(db.scalars(select(FluxoExecucao).where(
        FluxoExecucao.objeto_tipo == "titulo", FluxoExecucao.objeto_id == titulo.id, FluxoExecucao.modulo == "financeiro",
        FluxoExecucao.evento == "pagamento_aprovacao", FluxoExecucao.situacao.in_(ABERTAS))))
    for exe in abertas:
        f = db.get(Fluxo, exe.fluxo_id)
        ramo = _ramo(db.get(FluxoVersao, exe.fluxo_versao_id), "financeiro")
        de = exe.situacao
        exe.situacao, exe.decidido_por_id, exe.decidido_em, exe.concluida_em = "aprovado", usuario.id, agora(), agora()
        exe.objeto_revisao = revisao_objeto(db, "titulo", titulo)
        _hist(exe, "aprovar", "Aprovado (decidido em Aprovações)", usuario_id=usuario.id, de=de, para="aprovado")
        _tarefa_pos_aprovacao(db, exe, f.nome, ramo, titulo, usuario.id)
        _auditar(db, usuario.id, "fluxo.aprovar", exe, f"{f.nome}: aprovado em Aprovações", antes={"situacao": de},
                 depois={"situacao": "aprovado"})
    return abertas


def disparar_pagamento(db: Session, titulo: Titulo, usuario_id: int | None) -> list:
    """Título a pagar encaminhado para aprovação (pendente, fora de rascunho/cancelado)."""
    if titulo.direcao != "pagar" or titulo.aprovacao != "pendente" or titulo.status in ("rascunho", "cancelado"):
        return []
    rev = revisao_objeto(db, "titulo", titulo)
    return disparar(db, evento="pagamento_aprovacao", modulo="financeiro", objeto_tipo="titulo", objeto_id=titulo.id,
                    ocorrencia=f"pagamento:{titulo.id}:{rev}", usuario_id=usuario_id)


def disparar_cadastro(db: Session, empresa: Empresa, origem_modulo: str, usuario_id: int | None) -> list:
    """Empresa salva (Núcleo/Comercial/Financeiro). Só interessa a revisão quando falta o e-mail financeiro."""
    if (empresa.email_financeiro or "").strip() or origem_modulo not in dom.MODULOS:
        return []
    rev = revisao_objeto(db, "empresa", empresa)
    return disparar(db, evento="cadastro_salvo", modulo=origem_modulo, objeto_tipo="empresa", objeto_id=empresa.id,
                    ocorrencia=f"cadastro:empresa:{empresa.id}:{rev}", dados={"origem_modulo": origem_modulo},
                    usuario_id=usuario_id)


# ================================================================================================ simulação
def simular(db: Session, f: Fluxo, modulo: str, objeto_id: int) -> dict[str, Any]:
    """Entrada de teste: o que aconteceria com o registro, SEM gravar nada (nem execução, nem tarefa, nem roteiro)."""
    if modulo not in dom.ramos(f.aplicacao):
        raise RegraViolada(f"Este fluxo não atende o {AREA.get(modulo, modulo)}.")
    config = dom.normalizar_config(f.modelo, f.aplicacao, f.config, completo=False)
    ramo = config.get(modulo) or {}
    objeto_tipo = dom.OBJETOS[(f.modelo, modulo)]
    obj = carregar(db, objeto_tipo, objeto_id)
    if obj is None:
        raise LookupError("Registro não encontrado.")
    try:
        plano = avaliar(db, modelo=f.modelo, ramo=ramo, modulo=modulo, estado=f.estado, objeto_tipo=objeto_tipo,
                        obj=obj, dados=None, ocorrencia=None, dia=hoje())
    except (KeyError, TypeError, ValueError):
        raise RegraViolada("Complete a regra e os responsáveis do fluxo antes de testar.") from None
    pv = plano.playbook_versao
    return {
        "simulacao": True, "gravado": False,
        "fluxo_id": f.id, "modulo": modulo, "evento": dom.EVENTOS[(f.modelo, modulo)],
        "evento_rotulo": dom.ROTULO_EVENTO[dom.EVENTOS[(f.modelo, modulo)]],
        "objeto_tipo": objeto_tipo, "objeto_id": objeto_id, "objeto_rotulo": rotulo_objeto(db, objeto_tipo, obj),
        "regra": plano.regra, "atende": plano.atende, "motivo": plano.motivo,
        "situacao": plano.situacao if plano.atende else None,
        "situacao_rotulo": dom.ROTULO_SITUACAO.get(plano.situacao or "", None) if plano.atende else None,
        "responsavel_id": plano.responsavel_id if plano.atende else None,
        "responsavel_nome": nome_usuario(db, plano.responsavel_id) if plano.atende else None,
        "tarefa": plano.tarefa if plano.atende else None,
        "prazo": plano.prazo.isoformat() if plano.atende and plano.prazo else None,
        "playbook": ({"playbook_id": pv.playbook_id, "versao_id": pv.id, "nome": pv.nome, "versao": pv.versao}
                     if pv is not None else None),
        "playbook_observacao": plano.playbook_obs,
        "exige_consulta": plano.exige_consulta,
        "calendario": dom.CALENDARIO,
        "observacao": "Simulação: nada foi gravado. O recebimento real de leads e os eventos financeiros seguem "
                      "separados.",
    }



def execucoes_do_objeto(db: Session, objeto_tipo: str, objeto_id: int) -> list[FluxoExecucao]:
    return list(db.scalars(select(FluxoExecucao).where(FluxoExecucao.objeto_tipo == objeto_tipo,
                                                       FluxoExecucao.objeto_id == objeto_id)
                           .order_by(FluxoExecucao.id)))
