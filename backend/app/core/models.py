"""Modelos do core (um banco por organização: nenhuma tabela tem tenant_id).

Nomes de tabela FIXOS (contrato com os módulos de negócio, que criam FKs para elas):
`usuario`, `perfil_acesso`, `identidade`, `auditoria`, `config_email`, `config_ia`.
Tabelas auxiliares do core: `refresh_token`, `recuperacao_senha`, `rate_limit_evento`.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, Timestamped, UtcDateTime, agora


class PerfilAcesso(Base, Timestamped):
    """Grupo de permissões (Configurações › Perfis de acesso). "administrador" pode tudo."""

    __tablename__ = "perfil_acesso"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(80), unique=True)
    descricao: Mapped[str | None] = mapped_column(String(300))
    cor: Mapped[str | None] = mapped_column(String(7))
    administrador: Mapped[bool] = mapped_column(Boolean, default=False)
    sistema: Mapped[bool] = mapped_column(Boolean, default=False)  # o Gestor padrão não pode ser excluído
    # Quem usa o perfil só enxerga os registros de que é RESPONSÁVEL (opção do perfil Comercial). Ver app.core.escopo.
    somente_meus_registros: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # 0010: ver atividades de outros responsáveis (desligado = só as suas e as das equipes que gere)
    ver_atividades_outros: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    # 0010: metas, forecast e desempenho de todas as pessoas/equipes (desligado = só as suas e as das equipes que gere)
    ver_todas_equipes: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    permissoes: Mapped[list[str]] = mapped_column(JSON, default=list)


class Usuario(Base, Timestamped):
    """Quem opera o sistema. `acesso_sistema=False` = pessoa sem login (existe só para ser responsável por registros)."""

    __tablename__ = "usuario"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(150))
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    login: Mapped[str | None] = mapped_column(String(60), unique=True)  # login curto (ex.: "francine"); nunca o e-mail
    telefone: Mapped[str | None] = mapped_column(String(20))
    foto_path: Mapped[str | None] = mapped_column(String(500))  # RELATIVO ao storage (nunca absoluto)
    preferencias: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # assinatura dos e-mails enviados POR este usuário (migração 0005); sem ela vale a da Identidade
    assinatura_email: Mapped[str | None] = mapped_column(Text)
    assinatura_imagem: Mapped[str | None] = mapped_column(String(300))  # RELATIVO ao storage ("assinaturas/...")
    senha_hash: Mapped[str | None] = mapped_column(String(255))  # nulo = sem login
    perfil_acesso_id: Mapped[int | None] = mapped_column(ForeignKey("perfil_acesso.id"))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    acesso_sistema: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    # Sobe a cada troca/redefinição de senha: invalida access e refresh tokens emitidos antes.
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    convite_pendente: Mapped[bool] = mapped_column(Boolean, default=False)
    ultimo_acesso: Mapped[datetime | None] = mapped_column(UtcDateTime())
    ultima_atividade: Mapped[datetime | None] = mapped_column(UtcDateTime())
    tentativas_falhas: Mapped[int] = mapped_column(Integer, default=0)
    bloqueado_ate: Mapped[datetime | None] = mapped_column(UtcDateTime())

    perfil_acesso: Mapped["PerfilAcesso | None"] = relationship()

    @property
    def administrador(self) -> bool:
        return bool(self.perfil_acesso and self.perfil_acesso.administrador)

    @property
    def permissoes(self) -> set[str]:
        from app.core.permissoes import TODAS

        if self.administrador:
            return set(TODAS)
        # sem perfil de acesso: nenhuma permissão (negar por padrão)
        return set(self.perfil_acesso.permissoes or []) if self.perfil_acesso else set()

    def pode(self, permissao: str) -> bool:
        return self.administrador or permissao in self.permissoes


class Identidade(Base, Timestamped):
    """Identidade da organização (nome e logo na tela de login e nos e-mails). Linha única (id=1)."""

    __tablename__ = "identidade"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    nome_exibicao: Mapped[str] = mapped_column(String(200))
    logo_path: Mapped[str | None] = mapped_column(String(500))  # relativo ao storage
    cor_destaque: Mapped[str | None] = mapped_column(String(9))
    assinatura_email: Mapped[str | None] = mapped_column(Text)
    # imagem da assinatura padrão (migração 0006), RELATIVA ao storage ("assinaturas/identidade.png")
    assinatura_imagem: Mapped[str | None] = mapped_column(String(300))


class ConfigEmail(Base, Timestamped):
    """SMTP configurável. A senha fica cifrada (Fernet/MASTER_KEY). Linha única (id=1)."""

    __tablename__ = "config_email"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    remetente_nome: Mapped[str] = mapped_column(String(150), default="FlicSales OS")
    remetente_email: Mapped[str] = mapped_column(String(200), default="nao-responda@localhost")
    smtp_host: Mapped[str | None] = mapped_column(String(200))
    smtp_porta: Mapped[int] = mapped_column(Integer, default=587)
    smtp_usuario: Mapped[str | None] = mapped_column(String(200))
    smtp_senha_cifrada: Mapped[bytes | None] = mapped_column(LargeBinary)
    copia_padrao: Mapped[list[str]] = mapped_column(JSON, default=list)


class ConfigEmailUsuario(Base, Timestamped):
    """SMTP próprio (opcional) de um usuário (migração 0007). Ativo → os e-mails enviados POR ele saem deste servidor,
    com `From` dele; sem ele (ou inativo) saem pelo SMTP da organização com `Reply-To` = e-mail do usuário.
    Senha cifrada (Fernet/MASTER_KEY), nunca devolvida pela API. Ver app.core.email / app.core.envio."""

    __tablename__ = "config_email_usuario"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True)
    remetente_nome: Mapped[str] = mapped_column(String(150))
    remetente_email: Mapped[str] = mapped_column(String(200))
    smtp_host: Mapped[str] = mapped_column(String(200))
    smtp_porta: Mapped[int] = mapped_column(Integer, default=587, server_default="587")
    smtp_usuario: Mapped[str | None] = mapped_column(String(200))
    smtp_senha_cifrada: Mapped[bytes | None] = mapped_column(LargeBinary)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class ConfigIA(Base, Timestamped):
    """IA plugável (OpenAI/Gemini). Chave cifrada com a MASTER_KEY. Linha única (id=1). Ver app.core.ia."""

    __tablename__ = "config_ia"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    ativo: Mapped[bool] = mapped_column(Boolean, default=False)
    provedor: Mapped[str] = mapped_column(String(10), default="openai")  # openai | gemini
    modelo: Mapped[str | None] = mapped_column(String(100))
    chave_cifrada: Mapped[bytes | None] = mapped_column(LargeBinary)


class Auditoria(Base):
    """Registro imutável: só aceita INSERT (ver bloqueios em app.core.audit)."""

    __tablename__ = "auditoria"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    usuario_nome: Mapped[str | None] = mapped_column(String(150))
    acao: Mapped[str] = mapped_column(String(60), index=True)
    entidade: Mapped[str] = mapped_column(String(60))
    entidade_id: Mapped[str | None] = mapped_column(String(60))
    descricao: Mapped[str | None] = mapped_column(String(500))
    antes_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    depois_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    ip: Mapped[str | None] = mapped_column(String(64))
    criado_em: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora, index=True)


class RefreshToken(Base):
    """Refresh tokens emitidos (com rotação). Reuso de um já consumido derruba todas as sessões do usuário."""

    __tablename__ = "refresh_token"

    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    expira_em: Mapped[datetime] = mapped_column(UtcDateTime())
    usado_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    criado_em: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora)


class RecuperacaoSenha(Base):
    """Token de e-mail (link) ou código de WhatsApp para redefinir senha. Uso único; só o digest é guardado."""

    __tablename__ = "recuperacao_senha"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    canal: Mapped[str] = mapped_column(String(10))  # email | whatsapp
    digest: Mapped[str] = mapped_column(String(64), index=True)
    expira_em: Mapped[datetime] = mapped_column(UtcDateTime())
    tentativas: Mapped[int] = mapped_column(Integer, default=0)
    usado_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    criado_em: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora)


class RateLimitEvento(Base):
    """Eventos do rate limit com backend em banco (vários processos). Limpeza pelo worker."""

    __tablename__ = "rate_limit_evento"

    id: Mapped[int] = mapped_column(primary_key=True)
    chave: Mapped[str] = mapped_column(String(200), index=True)
    em: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora, index=True)


class Equipe(Base, Timestamped):
    """Equipe comercial/financeira (0009): agrupa usuários (Administração › Usuários e perfis › Equipes). Não se exclui:
    `ativo=False`. Metas podem ser por equipe (`meta.equipe_id`)."""

    __tablename__ = "equipe"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120), unique=True)
    descricao: Mapped[str | None] = mapped_column(Text)
    lider_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class EquipeUsuario(Base):
    """Vínculo usuário ↔ equipe (um usuário pode estar em mais de uma)."""

    __tablename__ = "equipe_usuario"

    equipe_id: Mapped[int] = mapped_column(ForeignKey("equipe.id"), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True, index=True)
