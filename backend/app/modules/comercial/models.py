"""Comercial: funis e etapas, oportunidades (com histórico compartilhado), atividades, comunicações, propostas, metas,
playbooks, modelos de comunicação e indicadores configuráveis.

Regras (app/domain): funil.py (etapas, forecast, dias na etapa, ganho/perda), proposta.py, atividade.py,
indicadores.py, fechamento.py (ganho → recebíveis em rascunho).
"""

from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamped, UtcDateTime, agora
from app.modules.base import Dinheiro


class Funil(Base, Timestamped):
    __tablename__ = "funil"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120), unique=True)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class Etapa(Base, Timestamped):
    """Etapa do funil. "Ganha" e "Perdida" NÃO são etapas: são o `resultado` da oportunidade."""

    __tablename__ = "etapa"
    __table_args__ = (
        UniqueConstraint("funil_id", "nome", name="uq_etapa_funil_nome"),
        CheckConstraint("probabilidade >= 0 AND probabilidade <= 100", name="probabilidade"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    funil_id: Mapped[int] = mapped_column(ForeignKey("funil.id"), index=True)
    nome: Mapped[str] = mapped_column(String(80))
    ordem: Mapped[int] = mapped_column(Integer, default=0)
    probabilidade: Mapped[int] = mapped_column(Integer, default=0)  # 0–100, parâmetro (não previsão de IA)
    limite_dias: Mapped[int | None] = mapped_column(Integer)
    criterios: Mapped[str | None] = mapped_column(Text)
    # 0009: objetivo (até 200) e descrição (até 1500, aparece no detalhe da oportunidade)
    objetivo: Mapped[str | None] = mapped_column(String(200))
    descricao: Mapped[str | None] = mapped_column(Text)


class Oportunidade(Base, Timestamped):
    __tablename__ = "oportunidade"
    __table_args__ = (
        CheckConstraint("resultado IN ('aberta', 'ganha', 'perdida')", name="resultado"),
        Index("ix_oportunidade_funil_resultado", "funil_id", "resultado"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str] = mapped_column(String(200))
    funil_id: Mapped[int] = mapped_column(ForeignKey("funil.id"))
    etapa_id: Mapped[int | None] = mapped_column(ForeignKey("etapa.id"), index=True)
    resultado: Mapped[str] = mapped_column(String(10), default="aberta", server_default="aberta")
    empresa_id: Mapped[int | None] = mapped_column(ForeignKey("empresa.id"), index=True)
    contato_id: Mapped[int | None] = mapped_column(ForeignKey("pessoa.id"))
    responsavel_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)
    valor_unico: Mapped[Decimal] = mapped_column(Dinheiro, default=Decimal("0.00"))
    valor_recorrente_mensal: Mapped[Decimal] = mapped_column(Dinheiro, default=Decimal("0.00"))
    # 0010: as condições comerciais (oportunidade_item) preenchem valor_unico, valor_recorrente, frequencia,
    # valor_contrato (e o equivalente mensal); sem itens, são digitados. valor_recorrente = por período da frequência.
    valor_recorrente: Mapped[Decimal] = mapped_column(Dinheiro, default=Decimal("0.00"), server_default="0")
    frequencia: Mapped[str | None] = mapped_column(String(10))  # diaria|semanal|mensal|semestral|anual (como produto)
    vigencia_meses: Mapped[int] = mapped_column(Integer, default=12, server_default="12")
    valor_contrato: Mapped[Decimal] = mapped_column(Dinheiro, default=Decimal("0.00"), server_default="0")
    interesse: Mapped[str | None] = mapped_column(String(10))  # 0010: baixo | medio | alto
    previsao_fechamento: Mapped[date | None] = mapped_column(Date)
    proxima_acao: Mapped[str | None] = mapped_column(String(300))
    proxima_acao_prazo: Mapped[date | None] = mapped_column(Date)
    origem: Mapped[str | None] = mapped_column(String(100))
    necessidade: Mapped[str | None] = mapped_column(Text)
    decisor: Mapped[str | None] = mapped_column(String(200))
    orcamento_concorrencia: Mapped[str | None] = mapped_column(Text)
    criterio_sucesso: Mapped[str | None] = mapped_column(Text)
    motivo_perda: Mapped[str | None] = mapped_column(Text)
    perda_observacao: Mapped[str | None] = mapped_column(Text)  # 0010: anotação livre ao marcar como perdida
    concorrente: Mapped[str | None] = mapped_column(String(200))
    data_retomada: Mapped[date | None] = mapped_column(Date)
    ganha_em: Mapped[date | None] = mapped_column(Date)
    perdida_em: Mapped[date | None] = mapped_column(Date)
    entrou_etapa_em: Mapped[date | None] = mapped_column(Date)  # base de "dias na etapa" vs limite
    campos_custom: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # ex.: {"interesse": "Alto"}


class OportunidadeItem(Base, Timestamped):
    """Condições comerciais da oportunidade (0010): produtos e serviços com valores. total = qtd × unitário × (1 − desc).
    Desconto > 0 exige justificativa. Recorrente usa a `frequencia` do item (padrão: a do produto)."""

    __tablename__ = "oportunidade_item"
    __table_args__ = (
        CheckConstraint("quantidade > 0", name="quantidade"),
        CheckConstraint("desconto_pct >= 0 AND desconto_pct <= 100", name="desconto"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    oportunidade_id: Mapped[int] = mapped_column(ForeignKey("oportunidade.id"), index=True)
    produto_id: Mapped[int | None] = mapped_column(ForeignKey("produto.id"))
    descricao: Mapped[str] = mapped_column(String(200))
    quantidade: Mapped[Decimal] = mapped_column(Numeric(15, 3))
    preco_unitario: Mapped[Decimal] = mapped_column(Dinheiro)
    desconto_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"), server_default="0")
    justificativa_desconto: Mapped[str | None] = mapped_column(Text)
    recorrente: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    frequencia: Mapped[str | None] = mapped_column(String(10))
    total: Mapped[Decimal] = mapped_column(Dinheiro)
    ordem: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class OportunidadeEvento(Base):
    """Histórico compartilhado da oportunidade (etapa, reunião vinculada, proposta, nota, ganho, perda…)."""

    __tablename__ = "oportunidade_evento"

    id: Mapped[int] = mapped_column(primary_key=True)
    oportunidade_id: Mapped[int] = mapped_column(ForeignKey("oportunidade.id"), index=True)
    quando: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora)
    tipo: Mapped[str] = mapped_column(String(30))
    texto: Mapped[str] = mapped_column(Text)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))


class Atividade(Base, Timestamped):
    """Criar atividade ≠ enviar mensagem: envio só com conector autorizado (Integrações)."""

    __tablename__ = "atividade"
    __table_args__ = (
        CheckConstraint("tipo IN ('tarefa', 'email', 'ligacao', 'whatsapp', 'reuniao')", name="tipo"),
        CheckConstraint("status IN ('pendente', 'concluida')", name="status"),
        CheckConstraint("modulo IN ('comercial', 'financeiro')", name="modulo"),
        Index("ix_atividade_responsavel_prazo", "responsavel_id", "prazo"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    assunto: Mapped[str] = mapped_column(String(200))
    tipo: Mapped[str] = mapped_column(String(10))
    responsavel_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    empresa_id: Mapped[int | None] = mapped_column(ForeignKey("empresa.id"), index=True)
    oportunidade_id: Mapped[int | None] = mapped_column(ForeignKey("oportunidade.id"), index=True)
    prazo: Mapped[date] = mapped_column(Date)
    hora_inicio: Mapped[time | None] = mapped_column(Time)
    hora_fim: Mapped[time | None] = mapped_column(Time)
    fuso: Mapped[str] = mapped_column(String(40), default="America/Sao_Paulo")
    participantes: Mapped[str | None] = mapped_column(Text)
    # 0009: pessoas (contatos) participantes escolhidas da lista da oportunidade
    participantes_ids: Mapped[list[int]] = mapped_column(JSON, default=list, server_default="[]")
    canal: Mapped[str | None] = mapped_column(String(300))  # link, telefone ou endereço
    objetivo: Mapped[str | None] = mapped_column(Text)
    resultado: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="pendente", server_default="pendente")
    concluida_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    origem: Mapped[str] = mapped_column(String(10), default="manual", server_default="manual")  # manual|automacao|ia
    # 0011 (workflows e playbooks): tarefa do Financeiro (ligada a um título) ou do Comercial
    modulo: Mapped[str] = mapped_column(String(12), default="comercial", server_default="comercial")
    titulo_id: Mapped[int | None] = mapped_column(ForeignKey("titulo.id"), index=True)
    fluxo_execucao_id: Mapped[int | None] = mapped_column(ForeignKey("fluxo_execucao.id"), index=True)
    # roteiro ATRIBUÍDO (fica mesmo se o playbook ganhar versão nova ou for pausado)
    playbook_versao_id: Mapped[int | None] = mapped_column(ForeignKey("playbook_versao.id"))
    playbook_aplicacao_id: Mapped[int | None] = mapped_column(ForeignKey("playbook_aplicacao.id"), index=True)
    exige_consulta: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    concluida_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))


class Comunicacao(Base, Timestamped):
    """Conversa vinculada (texto colado/importado). O conteúdo é DADO, nunca instrução para a IA."""

    __tablename__ = "comunicacao"
    __table_args__ = (CheckConstraint("canal IN ('reuniao', 'email', 'whatsapp', 'notas')", name="canal"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    canal: Mapped[str] = mapped_column(String(10))
    titulo: Mapped[str | None] = mapped_column(String(200))
    conteudo: Mapped[str] = mapped_column(Text)
    data: Mapped[date | None] = mapped_column(Date)
    empresa_id: Mapped[int | None] = mapped_column(ForeignKey("empresa.id"), index=True)
    oportunidade_id: Mapped[int | None] = mapped_column(ForeignKey("oportunidade.id"), index=True)
    analise: Mapped[dict[str, Any] | None] = mapped_column(JSON)  # necessidades, objeções, compromissos, citações
    analisada_em: Mapped[datetime | None] = mapped_column(UtcDateTime())


class Proposta(Base, Timestamped):
    """total = quantidade × preço unitário × (1 − desconto). Desconto > 0 exige justificativa (domain/proposta.py).
    "Aceita" não fecha a oportunidade sozinha."""

    __tablename__ = "proposta"
    __table_args__ = (
        UniqueConstraint("oportunidade_id", "versao", name="uq_proposta_oportunidade_versao"),
        CheckConstraint("quantidade > 0", name="quantidade"),
        CheckConstraint("desconto_pct >= 0 AND desconto_pct <= 100", name="desconto"),
        CheckConstraint("status IN ('rascunho', 'em_aprovacao', 'aprovada_internamente', 'enviada', 'aceita', 'recusada')",
                        name="status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str] = mapped_column(String(200))
    oportunidade_id: Mapped[int] = mapped_column(ForeignKey("oportunidade.id"), index=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresa.id"), index=True)
    versao: Mapped[int] = mapped_column(Integer, default=1)
    escopo: Mapped[str] = mapped_column(Text)
    produto_id: Mapped[int | None] = mapped_column(ForeignKey("produto.id"))
    quantidade: Mapped[Decimal] = mapped_column(Numeric(15, 3))
    preco_unitario: Mapped[Decimal] = mapped_column(Dinheiro)
    desconto_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    mensalidade_adicional: Mapped[Decimal] = mapped_column(Dinheiro, default=Decimal("0.00"))
    validade: Mapped[date] = mapped_column(Date)
    condicao: Mapped[str] = mapped_column(String(40))  # à vista | 2x | 3x | recorrente mensal
    responsavel_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    status: Mapped[str] = mapped_column(String(25), default="rascunho", server_default="rascunho")
    justificativa_desconto: Mapped[str | None] = mapped_column(Text)
    total: Mapped[Decimal] = mapped_column(Dinheiro)
    # 0008: modelo usado para gerar o documento/PDF (null = o modelo padrão)
    modelo_proposta_id: Mapped[int | None] = mapped_column(ForeignKey("modelo_proposta.id"))
    # 0010: proposta gerada das condições comerciais — cópia dos itens [{descricao, quantidade, preco_unitario,
    # desconto_pct, recorrente, frequencia, total}]; com itens, quantidade=1 e preco_unitario=total
    itens: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, server_default="[]")


class ModeloProposta(Base, Timestamped):
    """Modelo do documento da proposta (0008): textos com variáveis ({{empresa.nome}}, {{contato.nome}},
    {{oportunidade.titulo}}, {{proposta.total}}, {{proposta.validade}}…), validade e condição padrão. Um é o padrão."""

    __tablename__ = "modelo_proposta"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(150))
    padrao: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    introducao: Mapped[str | None] = mapped_column(Text)
    termos: Mapped[str | None] = mapped_column(Text)
    rodape: Mapped[str | None] = mapped_column(Text)
    validade_dias: Mapped[int] = mapped_column(Integer, default=15, server_default="15")
    condicao_padrao: Mapped[str | None] = mapped_column(String(40))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class Meta(Base, Timestamped):
    __tablename__ = "meta"
    __table_args__ = (
        CheckConstraint("fim >= inicio", name="periodo"),
        CheckConstraint("responsavel_tipo IN ('pessoa', 'equipe')", name="responsavel_tipo"),
        CheckConstraint("unidade IN ('moeda', 'numero', 'percentual')", name="unidade"),
        CheckConstraint("indicador IN ('receita_unica_ganha', 'mrr_novo', 'vendas_ganhas', 'atividades_concluidas', "
                        "'taxa_conversao')",
                        name="indicador"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(150))
    responsavel_tipo: Mapped[str] = mapped_column(String(10), default="pessoa")  # pessoa | equipe
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))  # quando pessoa
    equipe: Mapped[str | None] = mapped_column(String(120))  # quando equipe (texto legado)
    equipe_id: Mapped[int | None] = mapped_column(ForeignKey("equipe.id"))  # 0009: equipe cadastrada
    inicio: Mapped[date] = mapped_column(Date)
    fim: Mapped[date] = mapped_column(Date)
    indicador: Mapped[str] = mapped_column(String(30))
    alvo: Mapped[Decimal] = mapped_column(Dinheiro)  # moeda ou quantidade, conforme o indicador
    unidade: Mapped[str] = mapped_column(String(10), default="moeda", server_default="moeda")  # 0010
    funil_id: Mapped[int | None] = mapped_column(ForeignKey("funil.id"))


class Playbook(Base, Timestamped):
    __tablename__ = "playbook"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(150))
    funil_id: Mapped[int | None] = mapped_column(ForeignKey("funil.id"))
    etapa_id: Mapped[int | None] = mapped_column(ForeignKey("etapa.id"))
    objetivo: Mapped[str] = mapped_column(Text)
    perguntas_discovery: Mapped[str | None] = mapped_column(Text)
    criterios_avanco: Mapped[str] = mapped_column(Text)
    objecoes: Mapped[str | None] = mapped_column(Text)
    proxima_acao_padrao: Mapped[str | None] = mapped_column(Text)
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")  # Ativo | Pausado
    # 0011: versão atual (cada mudança de conteúdo/vínculo/orientação gera playbook_versao nova e imutável)
    versao: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    versao_atual_id: Mapped[int | None] = mapped_column(ForeignKey("playbook_versao.id", use_alter=True))


class PlaybookVersao(Base):
    """Conteúdo IMUTÁVEL de uma versão do playbook (0011). Tarefas e aplicações apontam para a versão atribuída.
    perguntas/criterios: [{"id": "p1", "texto": "..."}] (id estável entre versões)."""

    __tablename__ = "playbook_versao"
    __table_args__ = (UniqueConstraint("playbook_id", "versao", name="uq_playbook_versao"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    playbook_id: Mapped[int] = mapped_column(ForeignKey("playbook.id"), index=True)
    versao: Mapped[int] = mapped_column(Integer)
    nome: Mapped[str] = mapped_column(String(150))
    funil_id: Mapped[int | None] = mapped_column(ForeignKey("funil.id"))
    etapa_id: Mapped[int | None] = mapped_column(ForeignKey("etapa.id"))
    objetivo: Mapped[str] = mapped_column(Text)
    perguntas: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    criterios: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    objecoes: Mapped[str | None] = mapped_column(Text)
    proxima_acao: Mapped[str | None] = mapped_column(Text)
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    autor_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    criado_em: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora)


class OportunidadeEtapaEntrada(Base):
    """Cada ENTRADA da oportunidade numa etapa (0011). `ocorrencia` identifica o evento (reentrega da mesma ocorrência
    não duplica; sair e voltar = nova entrada = novo contexto de playbook/workflow)."""

    __tablename__ = "oportunidade_etapa_entrada"

    id: Mapped[int] = mapped_column(primary_key=True)
    oportunidade_id: Mapped[int] = mapped_column(ForeignKey("oportunidade.id"), index=True)
    funil_id: Mapped[int] = mapped_column(ForeignKey("funil.id"))
    etapa_id: Mapped[int] = mapped_column(ForeignKey("etapa.id"))
    entrou_em: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora)
    ocorrencia: Mapped[str] = mapped_column(String(80), unique=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))


class PlaybookAplicacao(Base, Timestamped):
    """Aplicação do roteiro numa oportunidade (0011): oportunidade + entrada na etapa + versão atribuída. Oportunidade e
    tarefa do mesmo contexto compartilham a MESMA aplicação. `revisao` = controle de concorrência (otimista)."""

    __tablename__ = "playbook_aplicacao"
    __table_args__ = (UniqueConstraint("entrada_id", "playbook_versao_id", name="uq_playbook_aplicacao_contexto"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    oportunidade_id: Mapped[int] = mapped_column(ForeignKey("oportunidade.id"), index=True)
    entrada_id: Mapped[int | None] = mapped_column(ForeignKey("oportunidade_etapa_entrada.id"))
    playbook_versao_id: Mapped[int] = mapped_column(ForeignKey("playbook_versao.id"))
    respostas: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # {pergunta_id: texto}
    criterios_marcados: Mapped[list[str]] = mapped_column(JSON, default=list)  # [criterio_id]
    observacoes: Mapped[str | None] = mapped_column(Text)
    confirmada_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    confirmada_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    confirmacao_origem: Mapped[str | None] = mapped_column(String(20))  # oportunidade | tarefa | fluxo
    revisao: Mapped[int] = mapped_column(Integer, default=1, server_default="1")


class ModeloComunicacao(Base, Timestamped):
    """Modelo com variáveis ({{empresa.nome}}, {{contato.nome}}, {{oportunidade.titulo}}, {{titulo.valor}}…)."""

    __tablename__ = "modelo_comunicacao"
    __table_args__ = (
        CheckConstraint("canal IN ('email', 'whatsapp', 'ligacao', 'reuniao')", name="canal"),
        CheckConstraint("status IN ('rascunho', 'revisado')", name="status"),
        CheckConstraint("classificacao IN ('comercial', 'financeiro', 'geral')", name="classificacao"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(150))
    canal: Mapped[str] = mapped_column(String(10))
    # migração 0006 (app.domain.modelos_comunicacao): quem usa o modelo. Comercial lista comercial+geral; Financeiro
    # (cobranças) lista financeiro+geral; automações listam todos.
    classificacao: Mapped[str] = mapped_column(String(12), default="comercial", server_default="comercial")
    finalidade: Mapped[str] = mapped_column(String(20))  # prospeccao | follow_up | proposta | cobranca | renovacao
    assunto: Mapped[str | None] = mapped_column(String(200))
    conteudo: Mapped[str] = mapped_column(Text)
    # 0010: a tela não mostra mais status; todos ficam "revisado" (usáveis em automação e envio)
    status: Mapped[str] = mapped_column(String(10), default="revisado", server_default="revisado")
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class IndicadorConfig(Base, Timestamped):
    """Indicador configurável dos dashboards: objeto, métrica e filtro por campo personalizado."""

    __tablename__ = "indicador_config"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(150))
    objeto: Mapped[str] = mapped_column(String(15), default="oportunidade")
    metrica: Mapped[str] = mapped_column(String(20))  # soma_valor_unico | quantidade
    filtro_campo_id: Mapped[int | None] = mapped_column(ForeignKey("campo_custom.id"))
    filtro_valor: Mapped[str | None] = mapped_column(String(200))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class OportunidadeContato(Base):
    """Contatos (pessoas) associados à oportunidade (0009), além do contato principal (`oportunidade.contato_id`)."""

    __tablename__ = "oportunidade_contato"

    oportunidade_id: Mapped[int] = mapped_column(ForeignKey("oportunidade.id"), primary_key=True)
    pessoa_id: Mapped[int] = mapped_column(ForeignKey("pessoa.id"), primary_key=True, index=True)
    papel: Mapped[str | None] = mapped_column(String(80))
    criado_em: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora)


class ChatConversa(Base, Timestamped):
    """Chat interno (0009): conversa direta (2 usuários) ou em grupo (nome; pode ser de uma equipe)."""

    __tablename__ = "chat_conversa"
    __table_args__ = (CheckConstraint("tipo IN ('direta', 'grupo')", name="tipo"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(10))
    nome: Mapped[str | None] = mapped_column(String(120))
    equipe_id: Mapped[int | None] = mapped_column(ForeignKey("equipe.id"))
    criado_por_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    ultima_mensagem_em: Mapped[datetime | None] = mapped_column(UtcDateTime(), index=True)


class ChatParticipante(Base):
    __tablename__ = "chat_participante"

    conversa_id: Mapped[int] = mapped_column(ForeignKey("chat_conversa.id"), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True, index=True)
    lida_ate_id: Mapped[int | None] = mapped_column(Integer)  # última mensagem lida (para "não lidas")
    entrou_em: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora)


class ChatMensagem(Base):
    """Mensagem do chat interno. Não se exclui; pode vincular um registro (oportunidade, empresa, proposta…)."""

    __tablename__ = "chat_mensagem"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversa_id: Mapped[int] = mapped_column(ForeignKey("chat_conversa.id"), index=True)
    autor_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    texto: Mapped[str] = mapped_column(Text)
    registro_tipo: Mapped[str | None] = mapped_column(String(30))
    registro_id: Mapped[int | None] = mapped_column(Integer)
    criado_em: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora, index=True)
