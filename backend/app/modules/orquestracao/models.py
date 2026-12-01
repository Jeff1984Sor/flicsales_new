"""Orquestração: automações (motor compartilhado, configuração por área) com execuções idempotentes, integrações
(segredo cifrado, somente escrita) e conversas com a IA unificada (pergunta + resposta estruturada).
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamped, UtcDateTime, agora


class Automacao(Base, Timestamped):
    __tablename__ = "automacao"
    __table_args__ = (
        CheckConstraint("area IN ('comercial', 'financeiro')", name="area"),
        CheckConstraint("estado IN ('rascunho', 'ativa', 'pausada')", name="estado"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    area: Mapped[str] = mapped_column(String(12))
    nome: Mapped[str] = mapped_column(String(150))
    gatilho: Mapped[str] = mapped_column(String(40))  # ver docs/ESPECIFICACAO.md (gatilhos comerciais/financeiros)
    funil_id: Mapped[int | None] = mapped_column(ForeignKey("funil.id"))
    etapa_destino_id: Mapped[int | None] = mapped_column(ForeignKey("etapa.id"))
    campo: Mapped[str | None] = mapped_column(String(60))
    operador: Mapped[str | None] = mapped_column(String(12))  # igual | diferente | maior | menor | preenchido
    valor_esperado: Mapped[str | None] = mapped_column(String(200))
    prazo_dias: Mapped[int | None] = mapped_column(Integer)
    acao: Mapped[str] = mapped_column(String(25))  # criar_atividade | enviar_email | enviar_whatsapp | atualizar_campo | notificar
    tipo_atividade: Mapped[str | None] = mapped_column(String(10))
    responsavel_regra: Mapped[str | None] = mapped_column(String(60))  # ex.: "responsavel_do_registro"
    destinatario: Mapped[str | None] = mapped_column(String(200))
    conteudo: Mapped[str] = mapped_column(Text)
    # 0010: modelo de e-mail usado pela ação enviar_email (assunto e corpo renderizados na hora do envio)
    modelo_id: Mapped[int | None] = mapped_column(ForeignKey("modelo_comunicacao.id"))
    revisar_condicoes: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    estado: Mapped[str] = mapped_column(String(10), default="rascunho", server_default="rascunho")
    # 0002: eventos anteriores à (última) ativação não disparam; o motor só olha para frente
    ativada_em: Mapped[datetime | None] = mapped_column(UtcDateTime())


class AutomacaoExecucao(Base):
    """Uma execução (ou simulação). `chave_idempotencia` ÚNICA: a mesma automação no mesmo registro/evento não roda
    duas vezes (ex.: f"{automacao_id}:{gatilho}:oportunidade:{id}:{data}")."""

    __tablename__ = "automacao_execucao"

    id: Mapped[int] = mapped_column(primary_key=True)
    automacao_id: Mapped[int] = mapped_column(ForeignKey("automacao.id"), index=True)
    quando: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora, index=True)
    chave_idempotencia: Mapped[str] = mapped_column(String(200), unique=True)
    registro: Mapped[str | None] = mapped_column(String(80))  # "oportunidade:12", "titulo:7"
    resultado: Mapped[str | None] = mapped_column(String(20))  # executada | ignorada | falhou | simulada
    simulacao: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    erro: Mapped[str | None] = mapped_column(Text)
    tentativas: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # 0002: o que a execução criou ("atividade:42") — base da prevenção de ciclo; e o resumo legível do histórico
    registro_criado: Mapped[str | None] = mapped_column(String(80))
    detalhe: Mapped[str | None] = mapped_column(Text)


class Integracao(Base, Timestamped):
    """Conector (Google Calendar, Outlook, e-mail, WhatsApp). Segredo cifrado (MASTER_KEY), nunca devolvido."""

    __tablename__ = "integracao"
    __table_args__ = (
        CheckConstraint("tipo IN ('google_calendar', 'outlook', 'email', 'whatsapp')", name="tipo"),
        CheckConstraint("estado IN ('desconectado', 'conectado', 'erro')", name="estado"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(20), unique=True)
    estado: Mapped[str] = mapped_column(String(15), default="desconectado", server_default="desconectado")
    escopos: Mapped[list[str]] = mapped_column(JSON, default=list)
    conta: Mapped[str | None] = mapped_column(String(200))
    segredo_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    conectado_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    ultimo_erro: Mapped[str | None] = mapped_column(Text)
    # 0002: "Testar conexão" (WhatsApp/Google/Outlook validam o formato e ficam aguardando o conector oficial)
    testado_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    aguardando_conector: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # 0008: WhatsApp pela Evolution API (provedor "evolution"; a apikey fica em segredo_cifrado)
    provedor: Mapped[str | None] = mapped_column(String(20))
    url: Mapped[str | None] = mapped_column(String(300))
    instancia: Mapped[str | None] = mapped_column(String(100))



class IaConversa(Base, Timestamped):
    __tablename__ = "ia_conversa"
    __table_args__ = (CheckConstraint("escopo IN ('registro', 'modulo', 'tudo')", name="escopo"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)
    escopo: Mapped[str] = mapped_column(String(10))  # Este registro | Este módulo | Toda a FlicSales
    modulo: Mapped[str | None] = mapped_column(String(20))
    tela: Mapped[str | None] = mapped_column(String(60))
    registro_tipo: Mapped[str | None] = mapped_column(String(30))
    registro_id: Mapped[int | None] = mapped_column(Integer)
    titulo: Mapped[str | None] = mapped_column(String(200))


class IaMensagem(Base):
    """Pergunta e resposta estruturada {titulo, analise, proxima_acao, evidencias, limites, acoes_sugeridas}."""

    __tablename__ = "ia_mensagem"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversa_id: Mapped[int] = mapped_column(ForeignKey("ia_conversa.id"), index=True)
    quando: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora)
    pergunta: Mapped[str] = mapped_column(Text)
    resposta: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    ferramentas: Mapped[list[str]] = mapped_column(JSON, default=list)  # fontes consultadas
    origem: Mapped[str] = mapped_column(String(10), default="regras")  # ia | regras (IA desligada)
    provedor: Mapped[str | None] = mapped_column(String(10))
    modelo: Mapped[str | None] = mapped_column(String(100))
    erro: Mapped[str | None] = mapped_column(Text)


class Fluxo(Base, Timestamped):
    """Workflow (0011, Núcleo › Administração › Fluxos de trabalho). `config` = ramos por módulo:
    {"comercial": {...regra, responsáveis, tarefa, prazo_dias, playbook...}, "financeiro": {...}} (ver
    app.domain.fluxos). Mudou a definição → `versao` + 1 e nova `fluxo_versao` (execuções guardam a usada)."""

    __tablename__ = "fluxo"
    __table_args__ = (
        CheckConstraint("modelo IN ('revisao', 'aprovacao', 'distribuicao', 'tarefa')", name="modelo"),
        CheckConstraint("aplicacao IN ('comercial', 'financeiro', 'geral')", name="aplicacao"),
        CheckConstraint("situacao IN ('rascunho', 'ativo', 'pausado')", name="situacao"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(150))
    modelo: Mapped[str] = mapped_column(String(12))
    aplicacao: Mapped[str] = mapped_column(String(12))
    situacao: Mapped[str] = mapped_column(String(10), default="rascunho", server_default="rascunho")
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    versao: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    # distribuição: {"comercial": {"ultimo_id": 3}, "financeiro": {...}} (alternância/desempate)
    estado: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, server_default="{}")
    autor_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    ativado_em: Mapped[datetime | None] = mapped_column(UtcDateTime())


class FluxoVersao(Base):
    """Snapshot imutável da definição usada pelas execuções."""

    __tablename__ = "fluxo_versao"
    __table_args__ = (UniqueConstraint("fluxo_id", "versao", name="uq_fluxo_versao"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    fluxo_id: Mapped[int] = mapped_column(ForeignKey("fluxo.id"), index=True)
    versao: Mapped[int] = mapped_column(Integer)
    nome: Mapped[str] = mapped_column(String(150))
    modelo: Mapped[str] = mapped_column(String(12))
    aplicacao: Mapped[str] = mapped_column(String(12))
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    autor_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    criado_em: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora)


class FluxoExecucao(Base, Timestamped):
    """Execução de um fluxo para UMA ocorrência de evento num módulo. Idempotente por (fluxo, módulo, ocorrência).
    situacao: aguardando_revisao | aguardando_aprovacao | em_ajustes | aprovado | reprovado | revisado | distribuido |
    tarefa_criada | concluido | excecao. `objeto_revisao` = carimbo do objeto analisado (decisão sobre conteúdo
    desatualizado é interrompida). `historico` = [{quando, usuario_id, acao, de, para, motivo}]."""

    __tablename__ = "fluxo_execucao"
    __table_args__ = (
        UniqueConstraint("fluxo_id", "modulo", "ocorrencia", name="uq_fluxo_execucao_ocorrencia"),
        CheckConstraint("modulo IN ('comercial', 'financeiro')", name="modulo"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    fluxo_id: Mapped[int] = mapped_column(ForeignKey("fluxo.id"), index=True)
    fluxo_versao_id: Mapped[int] = mapped_column(ForeignKey("fluxo_versao.id"))
    modulo: Mapped[str] = mapped_column(String(12))
    evento: Mapped[str] = mapped_column(String(40))
    ocorrencia: Mapped[str] = mapped_column(String(120))
    objeto_tipo: Mapped[str] = mapped_column(String(20))  # oportunidade | proposta | titulo | empresa | pessoa
    objeto_id: Mapped[int] = mapped_column(Integer)
    objeto_revisao: Mapped[str | None] = mapped_column(String(64))
    situacao: Mapped[str] = mapped_column(String(25))
    responsavel_atual_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), index=True)
    prazo: Mapped[date | None] = mapped_column(Date)
    motivo: Mapped[str | None] = mapped_column(Text)
    decidido_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    decidido_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    historico: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    teste: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")  # entradas de teste (homologação)
    concluida_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
