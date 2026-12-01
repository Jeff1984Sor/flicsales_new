"""Configurações: identidade, usuários, perfis de acesso, e-mail (SMTP) e IA. Permissões vêm de core/permissoes.py."""

from datetime import timedelta

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core import audit, ia, perfis, segredos, storage
from app.core import auth_service as svc
from app.core import email as mail
from app.core.db import agora
from app.core.deps import Ctx
from app.core.models import ConfigEmail, ConfigIA, Equipe, EquipeUsuario, Identidade, PerfilAcesso, Usuario
from app.core.permissoes import CATALOGO, ROTULO_ACAO, normalizar
from app.core.routes.auth import foto_url
from app.core.routes.public import NOME_PADRAO, logo_url
from app.core.schemas import (
    ConfigEmailIn,
    ConfigEmailOut,
    ConfigIAIn,
    ConfigIAOut,
    DefinirSenhaIn,
    EquipeIn,
    EquipeOpcao,
    EquipeOut,
    EquipePatch,
    IdentidadeIn,
    IdentidadeOut,
    MembroEquipe,
    Mensagem,
    PerfilAcessoIn,
    PerfilAcessoOut,
    UsuarioIn,
    UsuarioOpcao,
    UsuarioOut,
    UsuarioPatch,
)
from app.core.security import hash_senha, validar_politica_senha
from app.domain import RegraViolada
from app.domain import equipe as dom_equipe
from app.domain.cadastro import chave_de_nome

router = APIRouter(prefix="/config", tags=["configurações"])


# ---------------------------------------------------------------- identidade
def _ident(ctx) -> Identidade:
    ident = ctx.db.scalar(select(Identidade).order_by(Identidade.id))
    if not ident:
        ident = Identidade(id=1, nome_exibicao=NOME_PADRAO)
        ctx.db.add(ident)
        ctx.db.flush()
    return ident


def assinatura_imagem_url(i: Identidade) -> str | None:
    if not storage.existe(i.assinatura_imagem):
        return None
    return f"/config/identidade/assinatura-imagem?v={storage.versao(i.assinatura_imagem)}"


def _ident_out(i: Identidade) -> IdentidadeOut:
    return IdentidadeOut(nome_exibicao=i.nome_exibicao, logo_url=logo_url(i), cor_destaque=i.cor_destaque,
                         assinatura_email=i.assinatura_email, assinatura_imagem_url=assinatura_imagem_url(i))


@router.get("/identidade", response_model=IdentidadeOut)
def ler_identidade(ctx: Ctx):
    return _ident_out(_ident(ctx))


@router.put("/identidade", response_model=IdentidadeOut)
def salvar_identidade(dados: IdentidadeIn, ctx: Ctx):
    i = _ident(ctx)
    antes = audit.snapshot(i)
    for k, v in dados.model_dump().items():
        setattr(i, k, v)
    ctx.db.flush()
    a, d = audit.diff(antes, audit.snapshot(i))
    ctx.auditar("identidade.alterar", "identidade", i.id, antes=a, depois=d)
    ctx.db.commit()
    return _ident_out(i)


@router.post("/identidade/logo", response_model=IdentidadeOut)
async def enviar_logo(ctx: Ctx, arquivo: UploadFile = File(...)):
    conteudo = await arquivo.read(3 * 1024 * 1024 + 1)
    i = _ident(ctx)
    try:
        i.logo_path = storage.salvar("identidade", arquivo.filename or "", conteudo, nome_base="logo", substituir=True)
    except storage.ArquivoInvalido as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e
    ctx.auditar("identidade.logo", "identidade", i.id, descricao=f"Novo logo ({arquivo.filename})")
    ctx.db.commit()
    return _ident_out(i)


@router.post("/identidade/assinatura-imagem", response_model=IdentidadeOut)
async def enviar_assinatura_imagem_identidade(ctx: Ctx, arquivo: UploadFile = File(...)):
    """Imagem da assinatura padrão (PNG ou JPG até 1 MB): vai nos e-mails que caem na assinatura da Identidade."""
    conteudo = await arquivo.read(1024 * 1024 + 1)
    i = _ident(ctx)
    antes = i.assinatura_imagem
    try:
        i.assinatura_imagem = storage.salvar("assinaturas", arquivo.filename or "", conteudo, nome_base="identidade",
                                             substituir=True)
    except storage.ArquivoInvalido as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e
    ctx.auditar("identidade.assinatura_imagem", "identidade", i.id, descricao="Nova imagem da assinatura padrão",
                antes={"assinatura_imagem": antes}, depois={"assinatura_imagem": i.assinatura_imagem})
    ctx.db.commit()
    return _ident_out(i)


@router.delete("/identidade/assinatura-imagem", response_model=IdentidadeOut)
def remover_assinatura_imagem_identidade(ctx: Ctx):
    i = _ident(ctx)
    if not i.assinatura_imagem:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "A identidade não tem imagem de assinatura.")
    antes = i.assinatura_imagem
    storage.remover(i.assinatura_imagem)
    i.assinatura_imagem = None
    ctx.auditar("identidade.assinatura_imagem", "identidade", i.id, descricao="Imagem da assinatura padrão removida",
                antes={"assinatura_imagem": antes}, depois={"assinatura_imagem": None})
    ctx.db.commit()
    return _ident_out(i)


@router.get("/identidade/assinatura-imagem")
def ver_assinatura_imagem_identidade(ctx: Ctx):
    i = ctx.db.get(Identidade, 1)
    if i is None or not storage.existe(i.assinatura_imagem):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sem imagem de assinatura padrão. Envie uma em Identidade.")
    return FileResponse(storage.resolver(i.assinatura_imagem), headers={"Cache-Control": "private, max-age=86400"})


# ---------------------------------------------------------------- usuários
def _equipes_por_usuario(ctx, ids: list[int]) -> dict[int, list[EquipeOpcao]]:
    """Equipes de cada usuário (como estão cadastradas), em lote."""
    if not ids:
        return {}
    linhas = ctx.db.execute(select(EquipeUsuario.usuario_id, Equipe.id, Equipe.nome)
                            .join(Equipe, Equipe.id == EquipeUsuario.equipe_id)
                            .where(EquipeUsuario.usuario_id.in_(ids)).order_by(Equipe.nome)).all()
    out: dict[int, list[EquipeOpcao]] = {}
    for uid, eid, nome in linhas:
        out.setdefault(uid, []).append(EquipeOpcao(id=eid, nome=nome))
    return out


def _usuario_out(u: Usuario, equipes: list[EquipeOpcao] | None = None) -> UsuarioOut:
    now = agora()
    online = bool(u.ultima_atividade and now - u.ultima_atividade < timedelta(minutes=5))
    return UsuarioOut(
        id=u.id, nome=u.nome, email=u.email, login=u.login, telefone=u.telefone, foto_url=foto_url(u), ativo=u.ativo,
        acesso_sistema=u.acesso_sistema, convite_pendente=u.convite_pendente and u.acesso_sistema,
        ultimo_acesso=u.ultimo_acesso, online=online, perfil_acesso_id=u.perfil_acesso_id,
        perfil_acesso_nome=u.perfil_acesso.nome if u.perfil_acesso else None,
        perfil_acesso_cor=u.perfil_acesso.cor if u.perfil_acesso else None, equipes=equipes or [])


def _usuario_completo(ctx, u: Usuario) -> UsuarioOut:
    return _usuario_out(u, _equipes_por_usuario(ctx, [u.id]).get(u.id))


@router.get("/usuarios", response_model=list[UsuarioOut])
def listar_usuarios(ctx: Ctx):
    usuarios = list(ctx.db.scalars(select(Usuario).order_by(Usuario.nome)))
    equipes = _equipes_por_usuario(ctx, [u.id for u in usuarios])
    return [_usuario_out(u, equipes.get(u.id)) for u in usuarios]


@router.get("/usuarios/opcoes", response_model=list[UsuarioOpcao])
def opcoes_usuarios(ctx: Ctx):
    """Usuários ativos (id, nome) para escolher o responsável de um registro. Livre para qualquer logado."""
    q = select(Usuario).where(Usuario.ativo.is_(True)).order_by(Usuario.nome)
    return [UsuarioOpcao.model_validate(u) for u in ctx.db.scalars(q)]


def _usuario(ctx, uid: int) -> Usuario:
    u = ctx.db.get(Usuario, uid)
    if not u:
        raise HTTPException(404, "Usuário não encontrado.")
    return u


def _perfil(ctx, pid: int | None) -> PerfilAcesso:
    p = ctx.db.get(PerfilAcesso, pid) if pid else None
    if not p:
        raise HTTPException(404, "Perfil de acesso não encontrado.")
    return p


def _checar_unicos(ctx, email: str | None, login: str | None, exceto: int | None = None) -> None:
    if email and ctx.db.scalar(select(Usuario.id).where(Usuario.email == email.lower(), Usuario.id != (exceto or 0))):
        raise HTTPException(409, "Já existe um usuário com este e-mail.")
    if login and ctx.db.scalar(select(Usuario.id).where(Usuario.login == login.lower(), Usuario.id != (exceto or 0))):
        raise HTTPException(409, "Este login já está em uso.")


def _outros_admins(ctx, u: Usuario) -> bool:
    q = (select(Usuario.id).join(PerfilAcesso, Usuario.perfil_acesso_id == PerfilAcesso.id)
         .where(Usuario.id != u.id, Usuario.ativo, Usuario.acesso_sistema, PerfilAcesso.administrador))
    return bool(ctx.db.scalar(q))


@router.post("/usuarios", response_model=UsuarioOut, status_code=201)
def criar_usuario(dados: UsuarioIn, ctx: Ctx):
    """Cadastra o usuário. Com acesso ao sistema, recebe convite por e-mail (ou já sai com senha)."""
    _checar_unicos(ctx, dados.email, dados.login)
    perfil = _perfil(ctx, dados.perfil_acesso_id)
    acesso = dados.acesso_sistema
    if acesso and dados.senha and (erro := validar_politica_senha(dados.senha)):
        raise HTTPException(400, erro)
    u = Usuario(nome=dados.nome, email=dados.email.lower(), login=dados.login.lower() if dados.login else None,
                telefone=dados.telefone, perfil_acesso_id=perfil.id, acesso_sistema=acesso,
                senha_hash=hash_senha(dados.senha) if dados.senha and acesso else None,
                convite_pendente=acesso and not dados.senha)
    ctx.db.add(u)
    ctx.db.flush()
    if acesso and not dados.senha:
        svc.enviar_link_email(ctx.db, u, convite=True)
    ctx.auditar("usuario.criar", "usuario", u.id, descricao=f"{u.nome} ({perfil.nome})", depois=audit.snapshot(u))
    ctx.db.commit()
    return _usuario_completo(ctx, u)


@router.patch("/usuarios/{uid}", response_model=UsuarioOut)
def alterar_usuario(uid: int, dados: UsuarioPatch, ctx: Ctx):
    u = _usuario(ctx, uid)
    m = dados.model_dump(exclude_unset=True)
    _checar_unicos(ctx, m.get("email"), m.get("login"), exceto=u.id)
    for k in ("email", "login"):
        if m.get(k):
            m[k] = m[k].lower()
    if "perfil_acesso_id" in m:
        novo = _perfil(ctx, m["perfil_acesso_id"])
        if u.administrador and not novo.administrador and not _outros_admins(ctx, u):
            raise HTTPException(400, "É preciso manter pelo menos um Gestor ativo com acesso.")
    sai_do_ar = m.get("ativo") is False or m.get("acesso_sistema") is False
    if sai_do_ar and u.id == ctx.usuario.id:
        raise HTTPException(400, "Você não pode tirar o seu próprio acesso.")
    if sai_do_ar and u.administrador and not _outros_admins(ctx, u):
        raise HTTPException(400, "É preciso manter pelo menos um Gestor ativo com acesso.")
    antes = audit.snapshot(u)
    for k, v in m.items():
        setattr(u, k, v)
    if sai_do_ar or "perfil_acesso_id" in m:
        svc.invalidar_sessoes(ctx.db, u)  # permissões/ativação mudaram: sessões em curso saem
    ctx.db.flush()
    ctx.db.refresh(u)
    a, d = audit.diff(antes, audit.snapshot(u))
    ctx.auditar("usuario.alterar", "usuario", u.id, descricao=u.nome, antes=a, depois=d)
    ctx.db.commit()
    return _usuario_completo(ctx, u)


@router.delete("/usuarios/{uid}", response_model=Mensagem)
def desativar_usuario(uid: int, ctx: Ctx):
    u = _usuario(ctx, uid)
    if u.id == ctx.usuario.id:
        raise HTTPException(400, "Você não pode desativar a si mesmo.")
    if u.administrador and not _outros_admins(ctx, u):
        raise HTTPException(400, "É preciso manter pelo menos um Gestor ativo com acesso.")
    u.ativo = False
    svc.invalidar_sessoes(ctx.db, u)
    ctx.auditar("usuario.desativar", "usuario", u.id, descricao=u.nome)
    ctx.db.commit()
    return Mensagem(mensagem=f"{u.nome} foi desativado(a).")


@router.post("/usuarios/{uid}/redefinir-senha", response_model=Mensagem)
def redefinir_senha(uid: int, ctx: Ctx):
    u = _usuario(ctx, uid)
    if not (u.ativo and u.acesso_sistema):
        raise HTTPException(400, "Este usuário não tem acesso ao sistema.")
    if not svc.enviar_link_email(ctx.db, u, convite=u.convite_pendente):
        ctx.db.rollback()
        raise HTTPException(502, "Não foi possível enviar o e-mail. Confira a configuração de e-mail.")
    ctx.auditar("usuario.redefinir_senha", "usuario", u.id, descricao=u.nome)
    ctx.db.commit()
    return Mensagem(mensagem=f"Enviamos um link para {u.email}.")


@router.post("/usuarios/{uid}/definir-senha", response_model=Mensagem)
def definir_senha(uid: int, dados: DefinirSenhaIn, ctx: Ctx):
    u = _usuario(ctx, uid)
    if not u.acesso_sistema:
        raise HTTPException(400, "Este usuário não tem acesso ao sistema.")
    svc.definir_senha(ctx.db, u, dados.senha, acao="usuario.definir_senha", ip=ctx.ip, usuario_ator=ctx.usuario,
                      descricao=f"Senha de {u.nome} definida por {ctx.usuario.nome}")
    ctx.db.commit()
    return Mensagem(mensagem=f"Senha de {u.nome} definida.")


# ---------------------------------------------------------------- equipes (0009)
def _membros_ids(ctx, equipe_id: int) -> list[int]:
    return list(ctx.db.scalars(select(EquipeUsuario.usuario_id).where(EquipeUsuario.equipe_id == equipe_id)
                               .order_by(EquipeUsuario.usuario_id)))


def _equipes_out(ctx, equipes: list[Equipe]) -> list[EquipeOut]:
    ids = [e.id for e in equipes]
    vinculos = ctx.db.execute(select(EquipeUsuario.equipe_id, Usuario.id, Usuario.nome, Usuario.email)
                              .join(Usuario, Usuario.id == EquipeUsuario.usuario_id)
                              .where(EquipeUsuario.equipe_id.in_(ids)).order_by(Usuario.nome)).all() if ids else []
    membros: dict[int, list[MembroEquipe]] = {}
    for eid, uid, nome, email in vinculos:
        membros.setdefault(eid, []).append(MembroEquipe(id=uid, nome=nome, email=email))
    lideres = {e.lider_id for e in equipes if e.lider_id}
    nomes = dict(ctx.db.execute(select(Usuario.id, Usuario.nome).where(Usuario.id.in_(lideres))).all()) if lideres else {}
    return [EquipeOut(id=e.id, nome=e.nome, descricao=e.descricao, lider_id=e.lider_id, lider_nome=nomes.get(e.lider_id),
                      ativo=e.ativo, membros=membros.get(e.id, []), total_membros=len(membros.get(e.id, [])))
            for e in equipes]


def _equipe(ctx, eid: int) -> Equipe:
    e = ctx.db.get(Equipe, eid)
    if not e:
        raise HTTPException(404, "Equipe não encontrada.")
    return e


def _foto_equipe(ctx, e: Equipe) -> dict:
    """Snapshot para a auditoria, com os membros."""
    return {**audit.snapshot(e), "membros_ids": _membros_ids(ctx, e.id)}


def _salvar_equipe(ctx, e: Equipe, dados: dict) -> None:
    """Aplica só o que veio (nome, descricao, lider_id, ativo, membros_ids). O líder entra como membro."""
    if "nome" in dados:
        outras = {chave_de_nome(n) for n in ctx.db.scalars(select(Equipe.nome).where(Equipe.id != (e.id or 0)))}
        e.nome = dom_equipe.validar_nome_equipe(dados["nome"], outras)
    if "descricao" in dados:
        e.descricao = dom_equipe.validar_descricao_equipe(dados["descricao"])
    if dados.get("ativo") is not None:
        e.ativo = dados["ativo"]
    if "lider_id" in dados:
        e.lider_id = dados["lider_id"]
    if dados.get("membros_ids") is not None or "lider_id" in dados:
        atuais = _membros_ids(ctx, e.id) if e.id else []
        enviados = dados["membros_ids"] if dados.get("membros_ids") is not None else atuais
        candidatos = set(enviados) | ({e.lider_id} if e.lider_id else set())
        ativos = set(ctx.db.scalars(select(Usuario.id).where(Usuario.id.in_(candidatos), Usuario.ativo.is_(True)))
                     ) if candidatos else set()
        # membros que já estavam e foram desativados depois não travam a edição da equipe
        ativos |= set(atuais) & set(enviados) - ({e.lider_id} if e.lider_id else set())
        membros = dom_equipe.montar_membros(membros_ids=enviados, lider_id=e.lider_id, usuarios_ativos=ativos)
        if e.id is None:
            ctx.db.add(e)
        ctx.db.flush()
        for uid in set(atuais) - set(membros):
            ctx.db.delete(ctx.db.get(EquipeUsuario, (e.id, uid)))
        for uid in membros:
            if uid not in atuais:
                ctx.db.add(EquipeUsuario(equipe_id=e.id, usuario_id=uid))
    if e.id is None:
        ctx.db.add(e)
    ctx.db.flush()


@router.get("/equipes", response_model=list[EquipeOut])
def listar_equipes(ctx: Ctx, incluir_inativas: bool = False):
    q = select(Equipe).order_by(Equipe.nome)
    if not incluir_inativas:
        q = q.where(Equipe.ativo.is_(True))
    return _equipes_out(ctx, list(ctx.db.scalars(q)))


@router.get("/equipes/opcoes", response_model=list[EquipeOpcao])
def opcoes_equipes(ctx: Ctx):
    """Equipes ativas (id, nome) para metas, chat e filtros. Livre para qualquer logado."""
    return [EquipeOpcao(id=i, nome=n) for i, n in ctx.db.execute(
        select(Equipe.id, Equipe.nome).where(Equipe.ativo.is_(True)).order_by(Equipe.nome))]


@router.get("/equipes/{eid}", response_model=EquipeOut)
def ver_equipe(eid: int, ctx: Ctx):
    return _equipes_out(ctx, [_equipe(ctx, eid)])[0]


@router.post("/equipes", response_model=EquipeOut, status_code=201)
def criar_equipe(dados: EquipeIn, ctx: Ctx):
    """Cria a equipe (nome único; líder ativo e membro). Não se exclui: inative com `ativo=false`."""
    e = Equipe(ativo=dados.ativo)
    _salvar_equipe(ctx, e, dados.model_dump())
    ctx.auditar("equipe.criar", "equipe", e.id, descricao=e.nome, depois=_foto_equipe(ctx, e))
    ctx.db.commit()
    return _equipes_out(ctx, [e])[0]


@router.patch("/equipes/{eid}", response_model=EquipeOut)
def alterar_equipe(eid: int, dados: EquipePatch, ctx: Ctx):
    """Grava só o que veio; `membros_ids` substitui a lista. Auditoria com antes → depois (inclui membros)."""
    e = _equipe(ctx, eid)
    antes = _foto_equipe(ctx, e)
    m = dados.model_dump(exclude_unset=True)
    if "nome" in m and m["nome"] is None:
        raise RegraViolada("Informe o nome da equipe.")
    _salvar_equipe(ctx, e, m)
    a, d = audit.diff(antes, _foto_equipe(ctx, e))
    if a or d:
        ctx.auditar("equipe.alterar", "equipe", e.id, descricao=e.nome, antes=a, depois=d)
    ctx.db.commit()
    return _equipes_out(ctx, [e])[0]


# ---------------------------------------------------------------- perfis de acesso
def _perfil_out(ctx, p: PerfilAcesso) -> PerfilAcessoOut:
    qtd = ctx.db.scalar(select(func.count()).select_from(Usuario).where(Usuario.perfil_acesso_id == p.id, Usuario.ativo)) or 0
    return PerfilAcessoOut.model_validate(p).model_copy(update={"qtd_usuarios": qtd})


@router.get("/perfis/catalogo")
def catalogo_permissoes(ctx: Ctx):
    return {"grupos": CATALOGO, "acoes": ROTULO_ACAO}


@router.get("/perfis", response_model=list[PerfilAcessoOut])
def listar_perfis(ctx: Ctx):
    perfis.garantir_padrao(ctx.db)
    ctx.db.commit()
    lista = ctx.db.scalars(select(PerfilAcesso).order_by(PerfilAcesso.administrador.desc(), PerfilAcesso.nome))
    return [_perfil_out(ctx, p) for p in lista]


def _foto_perfil(p: PerfilAcesso) -> dict:
    """O que a auditoria guarda do perfil (antes → depois)."""
    return {"nome": p.nome, "descricao": p.descricao, "cor": p.cor, "administrador": p.administrador,
            "somente_meus_registros": p.somente_meus_registros, "ver_atividades_outros": p.ver_atividades_outros,
            "ver_todas_equipes": p.ver_todas_equipes, "permissoes": list(p.permissoes or [])}


def _salvar_perfil(ctx, p: PerfilAcesso, dados: PerfilAcessoIn) -> None:
    if ctx.db.scalar(select(PerfilAcesso.id).where(PerfilAcesso.id != (p.id or 0),
                                                   func.lower(PerfilAcesso.nome) == dados.nome.strip().lower())):
        raise HTTPException(409, "Já existe um perfil com este nome.")
    if p.sistema and not dados.administrador:
        raise HTTPException(400, "O perfil Gestor padrão continua com acesso total (duplique para criar outro).")
    p.nome, p.descricao, p.cor = dados.nome.strip(), dados.descricao, dados.cor
    p.administrador = dados.administrador
    p.somente_meus_registros = dados.somente_meus_registros and not dados.administrador
    # administrador ignora as duas opções (vê tudo): grava o padrão para não confundir a tela
    p.ver_atividades_outros = dados.ver_atividades_outros or dados.administrador
    p.ver_todas_equipes = dados.ver_todas_equipes or dados.administrador
    p.permissoes = [] if dados.administrador else normalizar(dados.permissoes)
    ctx.db.flush()
    # permissões mudaram: quem usa o perfil precisa de um novo token
    for u in ctx.db.scalars(select(Usuario).where(Usuario.perfil_acesso_id == p.id)):
        svc.invalidar_sessoes(ctx.db, u)


@router.post("/perfis", response_model=PerfilAcessoOut, status_code=201)
def criar_perfil(dados: PerfilAcessoIn, ctx: Ctx):
    p = PerfilAcesso(nome=dados.nome)
    ctx.db.add(p)
    _salvar_perfil(ctx, p, dados)
    ctx.auditar("perfil_acesso.criar", "perfil_acesso", p.id, descricao=p.nome, depois=_foto_perfil(p))
    ctx.db.commit()
    return _perfil_out(ctx, p)


@router.put("/perfis/{pid}", response_model=PerfilAcessoOut)
def alterar_perfil(pid: int, dados: PerfilAcessoIn, ctx: Ctx):
    p = _perfil(ctx, pid)
    antes = _foto_perfil(p)
    if p.administrador and not dados.administrador and ctx.usuario.perfil_acesso_id == p.id:
        raise HTTPException(400, "Você usa este perfil: tirar o acesso total dele tiraria o seu também.")
    _salvar_perfil(ctx, p, dados)
    a, d = audit.diff(antes, _foto_perfil(p))
    ctx.auditar("perfil_acesso.alterar", "perfil_acesso", p.id, descricao=p.nome, antes=a, depois=d)
    ctx.db.commit()
    return _perfil_out(ctx, p)


@router.post("/perfis/{pid}/duplicar", response_model=PerfilAcessoOut, status_code=201)
def duplicar_perfil(pid: int, ctx: Ctx):
    from app.core.permissoes import TODAS

    base = _perfil(ctx, pid)
    nome, n = f"{base.nome} (cópia)", 2
    while ctx.db.scalar(select(PerfilAcesso.id).where(PerfilAcesso.nome == nome)):
        nome, n = f"{base.nome} (cópia {n})", n + 1
    p = PerfilAcesso(nome=nome, descricao=base.descricao, cor=base.cor, administrador=False,
                     somente_meus_registros=base.somente_meus_registros,
                     ver_atividades_outros=base.ver_atividades_outros, ver_todas_equipes=base.ver_todas_equipes,
                     permissoes=sorted(TODAS) if base.administrador else list(base.permissoes or []))
    ctx.db.add(p)
    ctx.db.flush()
    ctx.auditar("perfil_acesso.criar", "perfil_acesso", p.id, descricao=f"{p.nome} (duplicado de {base.nome})")
    ctx.db.commit()
    return _perfil_out(ctx, p)


@router.delete("/perfis/{pid}", response_model=Mensagem)
def excluir_perfil(pid: int, ctx: Ctx):
    p = _perfil(ctx, pid)
    if p.sistema:
        raise HTTPException(400, "O perfil Gestor padrão não pode ser excluído.")
    qtd = ctx.db.scalar(select(func.count()).select_from(Usuario).where(Usuario.perfil_acesso_id == p.id)) or 0
    if qtd:
        raise HTTPException(400, f"{qtd} usuário(s) usam este perfil: troque o perfil deles antes de excluir.")
    ctx.auditar("perfil_acesso.excluir", "perfil_acesso", p.id, descricao=p.nome)
    ctx.db.delete(p)
    ctx.db.commit()
    return Mensagem(mensagem="Perfil excluído.")


# ---------------------------------------------------------------- e-mail (SMTP)
def _cfg_email(ctx) -> ConfigEmail:
    c = ctx.db.get(ConfigEmail, 1)
    if not c:
        c = ConfigEmail(id=1, copia_padrao=[])
        ctx.db.add(c)
        ctx.db.flush()
    return c


def _email_out(c: ConfigEmail) -> ConfigEmailOut:
    return ConfigEmailOut(remetente_nome=c.remetente_nome, remetente_email=c.remetente_email, smtp_host=c.smtp_host,
                          smtp_porta=c.smtp_porta, smtp_usuario=c.smtp_usuario, smtp_senha_definida=bool(c.smtp_senha_cifrada),
                          copia_padrao=c.copia_padrao or [])


@router.get("/email", response_model=ConfigEmailOut)
def ler_email(ctx: Ctx):
    return _email_out(_cfg_email(ctx))


@router.put("/email", response_model=ConfigEmailOut)
def salvar_email(dados: ConfigEmailIn, ctx: Ctx):
    c = _cfg_email(ctx)
    antes = audit.snapshot(c)
    valores = dados.model_dump()
    senha = valores.pop("smtp_senha")
    for k, v in valores.items():
        setattr(c, k, v)
    if senha:
        c.smtp_senha_cifrada = segredos.cifrar_texto(senha)
    ctx.db.flush()
    a, d = audit.diff(antes, audit.snapshot(c))
    ctx.auditar("email.alterar", "config_email", c.id, antes=a, depois=d,
                descricao="Senha SMTP alterada" if senha else None)
    ctx.db.commit()
    return _email_out(c)


@router.post("/email/testar", response_model=Mensagem)
def testar_email(ctx: Ctx):
    """Envia um e-mail de teste ao próprio usuário logado."""
    ok = mail.enviar([ctx.usuario.email], "Teste de e-mail", "Se você recebeu esta mensagem, o e-mail está configurado.", db=ctx.db)
    if not ok:
        raise HTTPException(502, "Não foi possível enviar. Confira servidor, porta, usuário e senha.")
    return Mensagem(mensagem=f"E-mail de teste enviado para {ctx.usuario.email}.")


# ---------------------------------------------------------------- IA
def _ia_out(cfg: ConfigIA) -> ConfigIAOut:
    final = segredos.decifrar_texto(cfg.chave_cifrada)[-4:] if cfg.chave_cifrada else None
    return ConfigIAOut(ativo=cfg.ativo, provedor=cfg.provedor, modelo=cfg.modelo, chave_definida=bool(cfg.chave_cifrada),
                       chave_final=final, provedores=ia.PROVEDORES)


@router.get("/ia", response_model=ConfigIAOut)
def ler_ia(ctx: Ctx):
    return _ia_out(ia.config(ctx.db))


@router.get("/ia/modelos", response_model=list[str])
def modelos_ia(ctx: Ctx, provedor: str | None = None):
    """Modelos de texto disponíveis para a chave já salva (consulta o próprio provedor)."""
    cfg = ia.config(ctx.db)
    escolhido = provedor or cfg.provedor
    if escolhido not in ia.PROVEDORES:
        raise HTTPException(400, "Provedor desconhecido.")
    if escolhido != cfg.provedor or not cfg.chave_cifrada:
        raise HTTPException(400, "Salve a chave deste provedor primeiro para listar os modelos.")
    try:
        return ia.listar_modelos(escolhido, segredos.decifrar_texto(cfg.chave_cifrada))
    except ia.IAIndisponivel as e:
        raise HTTPException(502, str(e)) from e


class ModelosIAIn(BaseModel):
    provedor: str
    chave: str | None = Field(None, max_length=500)


@router.post("/ia/modelos", response_model=list[str])
def modelos_ia_com_chave(dados: ModelosIAIn, ctx: Ctx):
    """Lista os modelos do provedor escolhido com a chave digitada (ainda não salva) ou, sem ela, com a chave salva
    do mesmo provedor. Nada é gravado: a chave digitada só é usada nesta consulta."""
    if dados.provedor not in ia.PROVEDORES:
        raise HTTPException(400, "Provedor desconhecido.")
    chave = (dados.chave or "").strip()
    if not chave:
        cfg = ia.config(ctx.db)
        if dados.provedor != cfg.provedor or not cfg.chave_cifrada:
            raise HTTPException(400, "Cole a chave deste provedor para listar os modelos.")
        chave = segredos.decifrar_texto(cfg.chave_cifrada)
    try:
        return ia.listar_modelos(dados.provedor, chave)
    except ia.IAIndisponivel as e:
        raise HTTPException(502, str(e)) from e


@router.put("/ia", response_model=ConfigIAOut)
def salvar_ia(dados: ConfigIAIn, ctx: Ctx):
    cfg = ia.config(ctx.db)
    antes = {"ativo": cfg.ativo, "provedor": cfg.provedor, "modelo": cfg.modelo}
    if dados.provedor != cfg.provedor and not dados.chave:
        cfg.chave_cifrada = None  # chave de um provedor não serve no outro
    cfg.provedor, cfg.modelo = dados.provedor, dados.modelo
    if dados.chave:
        cfg.chave_cifrada = segredos.cifrar_texto(dados.chave.strip())
    if dados.ativo and not (cfg.chave_cifrada and cfg.modelo):
        raise HTTPException(400, "Para ativar, informe a chave e escolha o modelo.")
    cfg.ativo = dados.ativo
    ctx.auditar("ia.configurar", "config_ia", cfg.id, antes=antes,
                depois={"ativo": cfg.ativo, "provedor": cfg.provedor, "modelo": cfg.modelo,
                        "chave": "alterada" if dados.chave else "mantida"})
    ctx.db.commit()
    return _ia_out(cfg)
