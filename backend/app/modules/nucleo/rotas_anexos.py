"""Anexos em qualquer registro: GET/POST /nucleo/anexos/<tipo>/{id}, GET …/{anexo_id}/arquivo, DELETE …/{anexo_id}.

Um conjunto de rotas por tipo (laço no fim), para a permissão ser a do próprio registro: quem vê o registro vê e baixa os
anexos; quem edita anexa e arquiva. Além da permissão, cada tipo carrega o registro pelo MESMO caminho da sua tela (escopo
"só meus registros", contas a pagar…): registro que a pessoa não abre responde 404. Empresa e fornecedor continuam em
/nucleo/empresas/{id}/anexos. Nada se apaga: DELETE arquiva.
"""

import mimetypes
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, File, HTTPException, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select

from app.core import storage
from app.core.deps import Ctx
from app.core.models import Usuario
from app.core.permissoes import adicionar_regras
from app.domain import RegraViolada
from app.modules.nucleo.models import Anexo, CentroCusto, ContaFinanceira, Pessoa, Produto
from app.modules.nucleo.models import Categoria as CategoriaFinanceira

CATEGORIA = "anexos"
MAX_MB = 10
# A rota genérica /arquivos não conhece o registro: só a administração lê por ela; as telas usam a rota daqui.
storage.registrar_categoria(CATEGORIA, "nucleo.administracao.editar", storage.DOCUMENTOS, MAX_MB)


# ------------------------------------------------------------------------------------------------ carregar o registro
# Import tardio: comercial e financeiro importam o núcleo.
def _simples(modelo: Any) -> Callable[[Any, int], Any]:
    return lambda ctx, id_: ctx.db.get(modelo, id_)


def _oportunidade(ctx, id_):
    from app.modules.comercial import servico
    return servico.obter_oportunidade(ctx, id_)


def _atividade(ctx, id_):
    from app.modules.comercial import rotas_trabalho
    return rotas_trabalho._obter_atividade(ctx, id_)


def _comunicacao(ctx, id_):
    from app.modules.comercial import rotas_trabalho
    return rotas_trabalho._obter_comunicacao(ctx, id_)


def _proposta(ctx, id_):
    from app.modules.comercial import servico
    from app.modules.comercial.models import Proposta
    return servico.obter(ctx, Proposta, id_, "Proposta não encontrada.")


def _meta(ctx, id_):
    from app.modules.comercial import rotas_gestao
    return rotas_gestao._obter_meta(ctx, id_)


def _playbook(ctx, id_):
    from app.modules.comercial.models import Playbook
    return ctx.db.get(Playbook, id_)


def _modelo(ctx, id_):
    from app.modules.comercial.models import ModeloComunicacao
    return ctx.db.get(ModeloComunicacao, id_)


def _modelo_proposta(ctx, id_):
    from app.modules.comercial.models import ModeloProposta
    return ctx.db.get(ModeloProposta, id_)


def _titulo(ctx, id_):
    from app.modules.financeiro import routes
    return routes._titulo(ctx, id_)


def _cobranca(ctx, id_):
    from app.modules.financeiro import routes
    return routes._cobranca(ctx, id_)


def _recorrencia(ctx, id_):
    from app.modules.financeiro import routes
    return routes._recorrencia(ctx, id_)


def _transferencia(ctx, id_):
    from app.modules.financeiro.models import Transferencia
    return ctx.db.get(Transferencia, id_)


def _tarefa(ctx, id_):
    from app.modules.comercial.models import Atividade
    from app.modules.financeiro import rotas_tarefas
    return ctx.db.scalar(rotas_tarefas._visiveis(ctx, select(Atividade).where(Atividade.id == id_)))


@dataclass(frozen=True)
class Objeto:
    recurso: str  # permissão do registro: "<recurso>.ver" lê, "<recurso>.editar" anexa e arquiva
    carregar: Callable[[Any, int], Any]
    guardar_como: str | None = None  # tipo gravado, quando o registro é o mesmo de outro tipo

    def tipo(self, nome: str) -> str:
        return self.guardar_como or nome


OBJETOS: dict[str, Objeto] = {
    "oportunidade": Objeto("comercial.oportunidades", _oportunidade),
    "atividade": Objeto("comercial.atividades", _atividade),
    "comunicacao": Objeto("comercial.comunicacoes", _comunicacao),
    "proposta": Objeto("comercial.propostas", _proposta),
    "modelo-proposta": Objeto("comercial.propostas", _modelo_proposta),
    "meta": Objeto("comercial.metas", _meta),
    "playbook": Objeto("comercial.recursos", _playbook),
    "modelo": Objeto("comercial.recursos", _modelo),
    "pessoa": Objeto("nucleo.cadastros", _simples(Pessoa)),
    "produto": Objeto("nucleo.cadastros", _simples(Produto)),
    "titulo": Objeto("financeiro.titulos", _titulo),
    "tarefa": Objeto("financeiro.titulos", _tarefa, guardar_como="atividade"),  # tarefa do Financeiro é uma atividade
    "cobranca": Objeto("financeiro.cobrancas", _cobranca),
    "recorrencia": Objeto("financeiro.recorrencias", _recorrencia),
    "transferencia": Objeto("financeiro.caixa", _transferencia),
    "categoria": Objeto("financeiro.cadastros", _simples(CategoriaFinanceira)),
    "centro-custo": Objeto("financeiro.cadastros", _simples(CentroCusto)),
    "conta": Objeto("financeiro.cadastros", _simples(ContaFinanceira)),
}


class AnexoRegistroSaida(BaseModel):
    id: int
    nome: str
    mime: str | None
    tamanho: int
    enviado_por_nome: str | None
    criado_em: datetime
    ativo: bool
    url: str  # caminho da API (sem /api)


# ------------------------------------------------------------------------------------------------ rotas
router = APIRouter(prefix="/anexos")


def _registrar(nome: str, obj: Objeto) -> None:
    tipo = obj.tipo(nome)

    def exigir_registro(ctx: Any, registro_id: int) -> None:
        if obj.carregar(ctx, registro_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Registro não encontrado.")

    def obter(ctx: Any, registro_id: int, anexo_id: int) -> Anexo:
        exigir_registro(ctx, registro_id)
        a = ctx.db.get(Anexo, anexo_id)
        if a is None or a.objeto_tipo != tipo or a.objeto_id != registro_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Anexo não encontrado.")
        return a

    def saida(ctx: Any, anexos: list[Anexo]) -> list[AnexoRegistroSaida]:
        ids = {a.enviado_por_id for a in anexos if a.enviado_por_id}
        nomes = dict(ctx.db.execute(select(Usuario.id, Usuario.nome).where(Usuario.id.in_(ids))).all()) if ids else {}
        return [AnexoRegistroSaida(
            id=a.id, nome=a.nome, mime=a.mime, tamanho=a.tamanho, enviado_por_nome=nomes.get(a.enviado_por_id),
            criado_em=a.criado_em, ativo=a.ativo, url=f"/nucleo/anexos/{nome}/{a.objeto_id}/{a.id}/arquivo")
            for a in anexos]

    def listar(registro_id: int, ctx: Ctx):
        exigir_registro(ctx, registro_id)
        return saida(ctx, list(ctx.db.scalars(select(Anexo).where(
            Anexo.objeto_tipo == tipo, Anexo.objeto_id == registro_id, Anexo.ativo.is_(True)).order_by(Anexo.id.desc()))))

    def enviar(registro_id: int, ctx: Ctx, arquivo: UploadFile = File(...)):
        """PDF, imagem, .docx ou .xlsx até 10 MB (conteúdo conferido pela assinatura do arquivo)."""
        exigir_registro(ctx, registro_id)
        original = arquivo.filename or "arquivo"
        conteudo = arquivo.file.read(MAX_MB * 1024 * 1024 + 1)
        try:
            caminho = storage.salvar(CATEGORIA, original, conteudo, subpasta=f"{tipo}_{registro_id}")
        except storage.ArquivoInvalido as erro:
            raise RegraViolada(str(erro)) from None
        # o tipo vem da extensão já conferida, não do que o navegador declarou
        a = Anexo(objeto_tipo=tipo, objeto_id=registro_id, nome=original[-200:], tamanho=len(conteudo), caminho=caminho,
                  mime=mimetypes.guess_type(original)[0] or "application/octet-stream", enviado_por_id=ctx.usuario.id)
        ctx.db.add(a)
        ctx.db.flush()
        ctx.auditar("anexo.criar", tipo.replace("-", "_"), registro_id, descricao=f"Anexo “{a.nome}”",
                    depois={"anexo_id": a.id, "nome": a.nome, "tamanho": a.tamanho})
        ctx.db.commit()
        return saida(ctx, [a])[0]

    def baixar(registro_id: int, anexo_id: int, ctx: Ctx):
        a = obter(ctx, registro_id, anexo_id)
        try:
            conteudo = storage.ler(a.caminho)
        except (FileNotFoundError, storage.ArquivoInvalido):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Arquivo do anexo não encontrado no armazenamento.") from None
        return Response(conteudo, media_type=a.mime or "application/octet-stream", headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(a.nome)}", "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox", "Cache-Control": "private, no-store"})

    def arquivar(registro_id: int, anexo_id: int, ctx: Ctx):
        """Nada se apaga: o anexo sai da lista e o arquivo fica guardado."""
        a = obter(ctx, registro_id, anexo_id)
        if a.ativo:
            a.ativo = False
            ctx.auditar("anexo.arquivar", tipo.replace("-", "_"), registro_id, descricao=f"Anexo “{a.nome}” arquivado",
                        antes={"anexo_id": a.id, "ativo": True}, depois={"anexo_id": a.id, "ativo": False})
            ctx.db.commit()
        return saida(ctx, [a])[0]

    base, ident = f"/{nome}/{{registro_id}}", nome.replace("-", "_")
    router.add_api_route(base, listar, methods=["GET"], response_model=list[AnexoRegistroSaida], name=f"listar_anexos_{ident}")
    router.add_api_route(base, enviar, methods=["POST"], response_model=AnexoRegistroSaida, status_code=201,
                         name=f"enviar_anexo_{ident}")
    router.add_api_route(base + "/{anexo_id}/arquivo", baixar, methods=["GET"], name=f"baixar_anexo_{ident}")
    router.add_api_route(base + "/{anexo_id}", arquivar, methods=["DELETE"], response_model=AnexoRegistroSaida,
                         name=f"arquivar_anexo_{ident}")


for _nome, _obj in OBJETOS.items():
    _registrar(_nome, _obj)
adicionar_regras([("*", rf"/nucleo/anexos/{n}/", f"{o.recurso}.*e") for n, o in OBJETOS.items()])
