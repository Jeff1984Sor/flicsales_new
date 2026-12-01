from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

LOGIN_RE = r"^[a-z0-9._-]{3,60}$"


class Schema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Pagina[T](Schema):
    itens: list[T]
    total: int
    pagina: int
    por_pagina: int


class Mensagem(Schema):
    mensagem: str


# ---------- Auth ----------
class LoginIn(BaseModel):
    identificador: str = Field(min_length=1, max_length=200, description="E-mail ou nome de usuário")
    senha: str = Field(min_length=1, max_length=256)


class RefreshIn(BaseModel):
    refresh_token: str


class ForgotIn(BaseModel):
    identificador: str = Field(min_length=1, max_length=200, description="E-mail ou nome de usuário")


class ResetIn(BaseModel):
    token: str
    senha: str = Field(max_length=256)


class ResetCodigoIn(BaseModel):
    identificador: str = Field(min_length=1, max_length=200)
    codigo: str = Field(min_length=4, max_length=10)
    senha: str = Field(max_length=256)


class TrocarSenhaIn(BaseModel):
    senha_atual: str = Field(max_length=256)
    nova_senha: str = Field(max_length=256)


class MePatch(BaseModel):
    nome: str | None = Field(default=None, min_length=2, max_length=150)
    telefone: str | None = Field(default=None, max_length=20)
    # assinatura dos e-mails enviados por mim; vazio/null = usar a assinatura padrão da Identidade
    assinatura_email: str | None = Field(default=None, max_length=4000)


class PrimeiroAcessoIn(BaseModel):
    """Link de boas-vindas de uma organização nova: quem contratou cria o Gestor (login + senha)."""

    token: str
    nome: str = Field(min_length=3, max_length=150)
    email: EmailStr
    login: str = Field(pattern=LOGIN_RE, description="Como a pessoa vai entrar (não é o e-mail)")
    senha: str = Field(max_length=256)


class PrimeiroAcessoInfo(BaseModel):
    organizacao: str  # nome de exibição da organização
    email: str | None = None


class OrganizacaoInfo(BaseModel):
    """Organização do usuário logado (um banco por organização)."""

    slug: str
    nome: str
    status: str


class UsuarioMe(Schema):
    id: int
    nome: str
    email: str
    login: str | None = None
    telefone: str | None = None
    foto_url: str | None = None  # buscar com o token (fetch -> blob)
    preferencias: dict[str, Any] = {}
    perfil_acesso_id: int | None = None
    perfil_acesso_nome: str | None = None
    administrador: bool = False
    somente_meus_registros: bool = False
    # 0010: desligado = só as atividades suas (e as dos membros das equipes que gere)
    ver_atividades_outros: bool = True
    # 0010: desligado = metas, forecast e desempenho só seus (e dos membros das equipes que gere)
    ver_todas_equipes: bool = True
    permissoes: list[str] = []
    organizacao: OrganizacaoInfo | None = None  # None com um banco só
    assinatura_email: str | None = None
    assinatura_imagem_url: str | None = None  # "/auth/me/assinatura-imagem?v=<versão>" (sem /api) ou None


class TokenOut(Schema):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    usuario: UsuarioMe


# ---------- Identidade ----------
class IdentidadePublica(Schema):
    nome_exibicao: str
    logo_url: str | None = None
    cor_destaque: str | None = None


class IdentidadeOut(Schema):
    nome_exibicao: str
    logo_url: str | None = None
    cor_destaque: str | None = None
    assinatura_email: str | None = None
    assinatura_imagem_url: str | None = None  # GET (logado) devolve a imagem; POST/DELETE em configuracoes.editar


class IdentidadeIn(BaseModel):
    nome_exibicao: str = Field(min_length=2, max_length=200)
    cor_destaque: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    assinatura_email: str | None = None


# ---------- Usuários ----------
class EquipeOpcao(Schema):
    """Equipe curta (id, nome): opções de metas/chat/filtros e as equipes de cada usuário."""

    id: int
    nome: str


class UsuarioOut(Schema):
    id: int
    nome: str
    email: str
    login: str | None = None
    telefone: str | None = None
    foto_url: str | None = None
    ativo: bool
    acesso_sistema: bool = True
    convite_pendente: bool
    ultimo_acesso: datetime | None
    online: bool = False
    perfil_acesso_id: int | None = None
    perfil_acesso_nome: str | None = None
    perfil_acesso_cor: str | None = None
    equipes: list[EquipeOpcao] = []  # 0009: equipes de que o usuário é membro


class UsuarioIn(BaseModel):
    nome: str = Field(min_length=2, max_length=150)
    email: EmailStr
    login: str | None = Field(default=None, pattern=LOGIN_RE)
    telefone: str | None = Field(default=None, max_length=20)
    perfil_acesso_id: int | None = None
    senha: str | None = Field(default=None, max_length=256)  # opcional: já define a senha (sem e-mail de convite)
    acesso_sistema: bool = True  # False = pessoa sem login (só responsável por registros; não recebe convite)

    @model_validator(mode="after")
    def _login_obrigatorio_com_acesso(self):
        if self.acesso_sistema and not self.login:
            raise ValueError("Informe o login (ninguém entra com e-mail).")
        return self


class UsuarioOpcao(Schema):
    """Para escolher responsável (qualquer usuário logado vê)."""

    id: int
    nome: str
    login: str | None = None


class UsuarioPatch(BaseModel):
    nome: str | None = Field(default=None, min_length=2, max_length=150)
    email: EmailStr | None = None
    login: str | None = Field(default=None, pattern=LOGIN_RE)
    telefone: str | None = Field(default=None, max_length=20)
    ativo: bool | None = None
    acesso_sistema: bool | None = None
    perfil_acesso_id: int | None = None


class DefinirSenhaIn(BaseModel):
    senha: str = Field(max_length=256)


# ---------- Equipes (0009) ----------
class MembroEquipe(Schema):
    id: int
    nome: str
    email: str


class EquipeOut(Schema):
    id: int
    nome: str
    descricao: str | None = None
    lider_id: int | None = None
    lider_nome: str | None = None
    ativo: bool
    membros: list[MembroEquipe] = []
    total_membros: int = 0


class EquipeIn(BaseModel):
    """Criar equipe. Nome único (sem diferenciar maiúsculas/acentos). `lider_id` = Gestor da equipe: vê atividades,
    oportunidades, metas e desempenho dos membros, mesmo com perfil restrito; entra como membro."""

    nome: str = Field(min_length=1, max_length=120)
    descricao: str | None = Field(default=None, max_length=1000)
    lider_id: int | None = None
    ativo: bool = True
    membros_ids: list[int] = Field(default_factory=list, max_length=500)


class EquipePatch(BaseModel):
    """Alterar equipe: grava só o que vier. `membros_ids` substitui a lista inteira."""

    nome: str | None = Field(default=None, min_length=1, max_length=120)
    descricao: str | None = Field(default=None, max_length=1000)
    lider_id: int | None = None
    ativo: bool | None = None
    membros_ids: list[int] | None = Field(default=None, max_length=500)


# ---------- Perfis de acesso ----------
class PerfilAcessoIn(BaseModel):
    nome: str = Field(min_length=2, max_length=80)
    descricao: str | None = Field(default=None, max_length=300)
    cor: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    administrador: bool = False
    somente_meus_registros: bool = False
    ver_atividades_outros: bool = True  # 0010 (administrador ignora)
    ver_todas_equipes: bool = True  # 0010 (administrador ignora)
    permissoes: list[str] = []


class PerfilAcessoOut(Schema):
    id: int
    nome: str
    descricao: str | None
    cor: str | None
    administrador: bool
    sistema: bool
    somente_meus_registros: bool
    ver_atividades_outros: bool = True
    ver_todas_equipes: bool = True
    permissoes: list[str]
    qtd_usuarios: int = 0


# ---------- E-mail ----------
class ConfigEmailOut(Schema):
    remetente_nome: str
    remetente_email: str
    smtp_host: str | None
    smtp_porta: int
    smtp_usuario: str | None
    smtp_senha_definida: bool = False
    copia_padrao: list[str] = []


class ConfigEmailIn(BaseModel):
    remetente_nome: str = Field(min_length=1, max_length=150)
    remetente_email: EmailStr
    smtp_host: str | None = None
    smtp_porta: int = Field(default=587, ge=1, le=65535)
    smtp_usuario: str | None = None
    smtp_senha: str | None = None  # só altera se enviado
    copia_padrao: list[EmailStr] = []


# ---------- E-mail de envio do usuário (Minha conta; contrato de envio 11/2026) ----------
class EmailUsuarioOut(BaseModel):
    configurado: bool
    ativo: bool = False
    remetente_nome: str | None = None
    remetente_email: str | None = None
    smtp_host: str | None = None
    smtp_porta: int = 587
    smtp_usuario: str | None = None
    senha_final: str | None = None  # "••••abcd"; a senha nunca volta


class EmailUsuarioIn(BaseModel):
    remetente_nome: str = Field(min_length=1, max_length=150)
    remetente_email: EmailStr
    smtp_host: str = Field(min_length=1, max_length=200)
    smtp_porta: int = Field(default=587, ge=1, le=65535)
    smtp_usuario: str | None = Field(default=None, max_length=200)
    smtp_senha: str | None = Field(default=None, max_length=500)  # ausente/vazia = mantém a salva
    ativo: bool = True


class TesteEmailOut(BaseModel):
    ok: bool
    mensagem: str


class EnvioEmailIn(BaseModel):
    """Corpo comum dos "✉ Enviar e-mail" (comunicações, propostas, cobranças). Validação fina em app.domain.envio."""

    para: list[str] = Field(default_factory=list, max_length=50)
    cc: list[str] = Field(default_factory=list, max_length=50)
    assunto: str = Field(default="", max_length=500)
    corpo: str = Field(default="", max_length=50_000)
    modelo_id: int | None = None


class EnvioEmailOut(BaseModel):
    ok: bool = True
    enviado_para: list[str]
    registro: str


class EnvioWhatsAppIn(BaseModel):
    """Corpo comum dos "WhatsApp" (comunicações, propostas, cobranças). Validação fina em app.domain.envio
    (telefones com DDI 55, máx. 10; texto até 4000)."""

    para: list[str] = Field(default_factory=list, max_length=50)
    texto: str = Field(default="", max_length=10_000)
    modelo_id: int | None = None


class EnvioWhatsAppOut(BaseModel):
    ok: bool = True
    enviado_para: list[str]  # só dígitos com DDI (5511999990000)
    registro: str


class WhatsAppMeOut(BaseModel):
    pode_enviar: bool = False
    numero: str | None = None  # número conectado (dígitos com DDI)


class EnvioMeOut(BaseModel):
    pode_enviar: bool
    via: str | None  # usuario | organizacao | outbox | None
    remetente: str | None
    whatsapp: WhatsAppMeOut = Field(default_factory=WhatsAppMeOut)


# ---------- IA ----------
class ConfigIAOut(BaseModel):
    ativo: bool
    provedor: str
    modelo: str | None
    chave_definida: bool
    chave_final: str | None  # só os 4 últimos caracteres, para conferência
    provedores: dict[str, str]


class ConfigIAIn(BaseModel):
    ativo: bool
    provedor: str = Field(pattern="^(openai|gemini)$")
    modelo: str | None = None
    chave: str | None = None  # só altera se vier


# ---------- Auditoria ----------
class AuditoriaOut(Schema):
    id: int
    usuario_nome: str | None
    acao: str
    entidade: str
    entidade_id: str | None
    descricao: str | None
    antes_json: dict[str, Any] | None
    depois_json: dict[str, Any] | None
    ip: str | None
    criado_em: datetime
