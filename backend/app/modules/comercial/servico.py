"""Serviços do Comercial: carregar com escopo, empresa nascendo na oportunidade, histórico, serialização e cálculos.

Outros módulos podem chamar `registrar_evento` e `oportunidades_abertas_resumo` (assinaturas estáveis).
"""

from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import hoje as hoje_de_negocio
from app.core.deps import Contexto
from app.core.models import Usuario
from app.domain import RegraViolada
from app.domain import condicoes as dom_condicoes
from app.domain import variaveis_modelo as dom_variaveis
from app.domain.atividade import atrasada
from app.domain.cadastro import chave_de_nome, validar_nome
from app.domain.dinheiro import ZERO
from app.domain.funil import alem_do_limite, dias_na_etapa
from app.domain.modelos_comunicacao import CONTEXTOS
from app.domain.oportunidade import interesse_de, rotulo_interesse
from app.modules.comercial import regras
from app.modules.comercial.models import (
    Atividade,
    Comunicacao,
    Etapa,
    Funil,
    ModeloComunicacao,
    ModeloProposta,
    Oportunidade,
    OportunidadeContato,
    OportunidadeEvento,
    OportunidadeItem,
    Proposta,
)
from app.modules.comercial.schemas import AtividadeOut, OportunidadeOut, ParticipanteOut
from app.modules.nucleo.models import CampoCustom, Empresa, Pessoa, Produto

NAO_ENCONTRADA = "Oportunidade não encontrada."


def hoje() -> date:
    return hoje_de_negocio()


# ------------------------------------------------------------------------------------------------ carregar com escopo
def obter(ctx: Contexto, modelo, id_: int, mensagem: str, *, responsavel: str | None = "responsavel_id",
          visao: str = "registros"):
    """Carrega ou 404. Com escopo restrito (`visao`: registros|atividades), registro de outro responsável também é 404
    (não revela)."""
    obj = ctx.db.get(modelo, id_)
    if obj is None:
        raise HTTPException(404, mensagem)
    if responsavel and not ctx.pode_acessar(getattr(obj, responsavel), visao):
        raise HTTPException(404, mensagem)
    return obj


def obter_oportunidade(ctx: Contexto, id_: int) -> Oportunidade:
    return obter(ctx, Oportunidade, id_, NAO_ENCONTRADA)


def comunicacao_visivel(ctx: Contexto, com: Comunicacao) -> bool:
    """Regra ÚNICA de acesso a uma comunicação (tela Comercial e IA): com "só meus registros", a conversa herda o
    responsável da oportunidade vinculada — sem oportunidade, ou de oportunidade de outro, não é visível."""
    if not ctx.somente_meus_registros():
        return True
    op = ctx.db.get(Oportunidade, com.oportunidade_id) if com.oportunidade_id else None
    return op is not None and op.responsavel_id == ctx.usuario.id


def responsavel_efetivo(ctx: Contexto, responsavel_id: int | None) -> int:
    """Quem tem escopo "só meus registros" só cria registros para si (senão deixaria de enxergá-los)."""
    if ctx.somente_meus_registros():
        return ctx.usuario.id
    if responsavel_id is None:
        return ctx.usuario.id
    u = ctx.db.get(Usuario, responsavel_id)
    if u is None or not u.ativo:
        raise RegraViolada("Responsável não encontrado ou inativo.")
    return responsavel_id


def conferir_empresa(db: Session, empresa_id: int | None) -> None:
    if empresa_id is not None and db.get(Empresa, empresa_id) is None:
        raise RegraViolada("Empresa não encontrada.")


def conferir_oportunidade_vinculo(ctx: Contexto, oportunidade_id: int | None) -> Oportunidade | None:
    if oportunidade_id is None:
        return None
    op = ctx.db.get(Oportunidade, oportunidade_id)
    if op is None or not ctx.pode_acessar(op.responsavel_id):
        raise RegraViolada("Oportunidade não encontrada.")
    return op


def conferir_modelo(db: Session, modelo_id: int | None, contexto: str) -> ModeloComunicacao | None:
    """Modelo usado num envio: precisa existir e ser da área (`contexto` comercial|financeiro → a sua + geral)."""
    if modelo_id is None:
        return None
    m = db.get(ModeloComunicacao, modelo_id)
    if m is None or m.classificacao not in CONTEXTOS[contexto]:
        raise RegraViolada("Modelo de comunicação não encontrado. Escolha outro modelo ou escreva a mensagem.")
    return m


def conferir_modelo_comercial(db: Session, modelo_id: int | None) -> ModeloComunicacao | None:
    return conferir_modelo(db, modelo_id, "comercial")


def resolver_empresa(ctx: Contexto, *, empresa_id: int | None, empresa_nome: str | None,
                     responsavel_id: int) -> Empresa | None:
    """Empresa pelo id, ou pelo NOME (nasce dentro da oportunidade como prospect se ainda não existe).
    Mesmo nome normalizado = mesma empresa (cadastro único)."""
    if empresa_id is not None:
        e = ctx.db.get(Empresa, empresa_id)
        if e is None:
            raise RegraViolada("Empresa não encontrada.")
        return e
    if empresa_nome is None or not empresa_nome.strip():
        return None
    nome = validar_nome(empresa_nome, o_que="o nome da empresa")
    e = ctx.db.scalar(select(Empresa).where(Empresa.nome_chave == chave_de_nome(nome)))
    if e is not None:
        return e
    e = Empresa(nome=nome, responsavel_id=responsavel_id, papel_prospect=True, campos_custom={},
                origem="Oportunidade")
    ctx.db.add(e)
    ctx.db.flush()
    ctx.auditar("empresa.criar", "empresa", e.id, descricao=f"Empresa criada na oportunidade: {nome}",
                depois={"nome": nome, "papeis": ["prospect"]})
    from app.modules.nucleo.servico import cadastro_salvo

    cadastro_salvo(ctx.db, e, origem_modulo="comercial", usuario_id=ctx.usuario.id)  # revisão de cadastro (workflows)
    return e


def registrar_evento(db: Session, oportunidade_id: int, tipo: str, texto: str,
                     usuario_id: int | None) -> OportunidadeEvento:
    """Histórico compartilhado (o motor de automações lê esta tabela). `tipo` ∈ regras.TIPOS_EVENTO."""
    ev = OportunidadeEvento(oportunidade_id=oportunidade_id, tipo=regras.validar_tipo_evento(tipo),
                            texto=texto[:5000], usuario_id=usuario_id)
    db.add(ev)
    return ev


def etapas_do_funil(db: Session, funil_id: int) -> list[Etapa]:
    return list(db.scalars(select(Etapa).where(Etapa.funil_id == funil_id).order_by(Etapa.ordem, Etapa.id)))


def primeira_etapa(db: Session, funil_id: int) -> Etapa:
    etapas = etapas_do_funil(db, funil_id)
    if not etapas:
        raise RegraViolada("O funil não tem etapas. Configure as etapas antes de criar oportunidades.")
    return etapas[0]


def conferir_campos_exigidos(db: Session, op: Oportunidade, etapa: Etapa) -> None:
    """Campo personalizado exigido na etapa precisa estar preenchido antes de entrar nela."""
    exigidos = db.scalars(select(CampoCustom).where(
        CampoCustom.objeto == "oportunidade", CampoCustom.exigido_na_etapa_id == etapa.id,
        CampoCustom.arquivado.is_(False)))
    for c in exigidos:
        if (op.campos_custom or {}).get(c.slug) in (None, ""):
            raise RegraViolada(f"Preencha {c.nome} antes de mover para {etapa.nome}.")


# ------------------------------------------------------------------------------------------------ nomes em lote
def _nomes(db: Session, modelo, ids: Iterable[int | None], campo: str = "nome") -> dict[int, str]:
    ids = {i for i in ids if i is not None}
    if not ids:
        return {}
    col = getattr(modelo, campo)
    return dict(db.execute(select(modelo.id, col).where(modelo.id.in_(ids))).all())


def serializar_oportunidades(db: Session, ops: list[Oportunidade], ref: date | None = None) -> list[OportunidadeOut]:
    ref = ref or hoje()
    empresas = _nomes(db, Empresa, (o.empresa_id for o in ops))
    pessoas = _nomes(db, Pessoa, (o.contato_id for o in ops))
    usuarios = _nomes(db, Usuario, (o.responsavel_id for o in ops))
    funis = _nomes(db, Funil, (o.funil_id for o in ops))
    etapa_ids = {o.etapa_id for o in ops if o.etapa_id}
    etapas = {e.id: e for e in db.scalars(select(Etapa).where(Etapa.id.in_(etapa_ids)))} if etapa_ids else {}
    qtd_itens = itens_por_oportunidade(db, [o.id for o in ops])
    out = []
    for o in ops:
        e = etapas.get(o.etapa_id)
        aberta = o.resultado == "aberta"
        legado = (o.campos_custom or {}).get("interesse")
        out.append(OportunidadeOut.model_validate(o).model_copy(update={
            "funil_nome": funis.get(o.funil_id),
            "etapa_nome": e.nome if e else None,
            "etapa_probabilidade": e.probabilidade if e else None,
            "etapa_objetivo": e.objetivo if e else None,
            "etapa_descricao": e.descricao if e else None,
            "empresa_nome": empresas.get(o.empresa_id),
            "contato_nome": pessoas.get(o.contato_id),
            "responsavel_nome": usuarios.get(o.responsavel_id),
            "dias_na_etapa": dias_na_etapa(o.entrou_etapa_em, ref) if aberta else 0,
            "alem_do_limite": aberta and e is not None and alem_do_limite(o.entrou_etapa_em, e.limite_dias, ref),
            "interesse": o.interesse or interesse_de(legado),
            "interesse_rotulo": rotulo_interesse(o.interesse or interesse_de(legado),
                                                 None if legado is None else str(legado)),
            "valor_contrato": valor_contrato_de(o),
            "valor_recorrente": o.valor_recorrente if o.valor_recorrente is not None else ZERO,
            "vigencia_meses": o.vigencia_meses or dom_condicoes.VIGENCIA_PADRAO,
            "tem_itens": qtd_itens.get(o.id, 0) > 0,
            "itens_qtd": qtd_itens.get(o.id, 0),
            "campos_custom": o.campos_custom or {},
        }))
    return out


def valor_contrato_de(o: Oportunidade) -> Decimal:
    """Valor do contrato efetivo (o gravado; zerado nas antigas = valor único + mensal × vigência)."""
    return dom_condicoes.contrato_efetivo(valor_contrato=o.valor_contrato, valor_unico=o.valor_unico,
                                          valor_recorrente_mensal=o.valor_recorrente_mensal,
                                          vigencia_meses=o.vigencia_meses)


def itens_por_oportunidade(db: Session, op_ids: list[int]) -> dict[int, int]:
    if not op_ids:
        return {}
    return dict(db.execute(select(OportunidadeItem.oportunidade_id, func.count()).where(
        OportunidadeItem.oportunidade_id.in_(op_ids)).group_by(OportunidadeItem.oportunidade_id)).all())


def ids_com_itens(db: Session, op_ids: list[int]) -> set[int]:
    return set(itens_por_oportunidade(db, op_ids))


def itens_da_oportunidade(db: Session, op_id: int) -> list[OportunidadeItem]:
    return list(db.scalars(select(OportunidadeItem).where(OportunidadeItem.oportunidade_id == op_id)
                           .order_by(OportunidadeItem.ordem, OportunidadeItem.id)))


def recalcular_condicoes(db: Session, op: Oportunidade) -> dom_condicoes.Resumo:
    """Recalcula (app.domain.condicoes) e grava os valores da oportunidade a partir dos itens. Só `flush` implícito:
    quem chama faz o commit. Sem itens, zera os valores calculados."""
    itens = itens_da_oportunidade(db, op.id)
    r = dom_condicoes.calcular([dom_condicoes.Item(
        quantidade=i.quantidade, preco_unitario=i.preco_unitario, desconto_pct=i.desconto_pct,
        recorrente=i.recorrente, frequencia=i.frequencia, justificativa_desconto=i.justificativa_desconto)
        for i in itens], op.vigencia_meses or dom_condicoes.VIGENCIA_PADRAO)
    op.valor_unico, op.valor_recorrente, op.frequencia = r.valor_unico, r.valor_recorrente, r.frequencia
    op.valor_recorrente_mensal, op.valor_contrato = r.valor_recorrente_mensal, r.valor_contrato
    op.vigencia_meses = r.vigencia_meses
    return r


def atividades_pendentes_por_oportunidade(db: Session, op_ids: list[int]) -> dict[int, int]:
    """{oportunidade_id: quantidade de atividades PENDENTES vinculadas} (parte 4: "próxima ação" = atividade)."""
    if not op_ids:
        return {}
    return dict(db.execute(select(Atividade.oportunidade_id, func.count()).where(
        Atividade.oportunidade_id.in_(op_ids), Atividade.status == "pendente")
        .group_by(Atividade.oportunidade_id)).all())


def serializar_atividades(db: Session, ats: list[Atividade], ref: date | None = None) -> list[AtividadeOut]:
    ref = ref or hoje()
    empresas = _nomes(db, Empresa, (a.empresa_id for a in ats))
    usuarios = _nomes(db, Usuario, (a.responsavel_id for a in ats))
    ops = _nomes(db, Oportunidade, (a.oportunidade_id for a in ats), "titulo")
    pids = {i for a in ats for i in (a.participantes_ids or [])}
    pessoas = {p.id: p for p in db.scalars(select(Pessoa).where(Pessoa.id.in_(pids)))} if pids else {}
    vinculos = _vinculos_roteiro_fluxo(db, ats)
    return [AtividadeOut.model_validate(a).model_copy(update={
        "empresa_nome": empresas.get(a.empresa_id),
        "responsavel_nome": usuarios.get(a.responsavel_id),
        "oportunidade_titulo": ops.get(a.oportunidade_id),
        "atrasada": atrasada(prazo=a.prazo, status=a.status, hoje=ref),
        "participantes_ids": list(a.participantes_ids or []),
        "participantes_detalhe": [ParticipanteOut(id=p.id, nome=p.nome, email=p.email)
                                  for i in (a.participantes_ids or []) if (p := pessoas.get(i)) is not None],
        **vinculos.get(a.id, {}),
    }) for a in ats]


def _vinculos_roteiro_fluxo(db: Session, ats: list[Atividade]) -> dict[int, dict[str, Any]]:
    """Por atividade: roteiro atribuído (playbook, versão, etapa, situação da consulta), execução de workflow (fluxo,
    versão, situação) e quem concluiu. Tudo em lote."""
    from app.domain import playbook as dom_playbook
    from app.modules.comercial.models import Playbook, PlaybookAplicacao, PlaybookVersao

    vids = {a.playbook_versao_id for a in ats if a.playbook_versao_id}
    aids = {a.playbook_aplicacao_id for a in ats if a.playbook_aplicacao_id}
    xids = {a.fluxo_execucao_id for a in ats if a.fluxo_execucao_id}
    concl = {a.concluida_por_id for a in ats if a.concluida_por_id}
    if not (vids or aids or xids or concl):
        return {}
    apls = {x.id: x for x in db.scalars(select(PlaybookAplicacao).where(PlaybookAplicacao.id.in_(aids)))} if aids else {}
    vids |= {x.playbook_versao_id for x in apls.values()}
    versoes = {v.id: v for v in db.scalars(select(PlaybookVersao).where(PlaybookVersao.id.in_(vids)))} if vids else {}
    pbs = {p.id: p for p in db.scalars(select(Playbook).where(
        Playbook.id.in_({v.playbook_id for v in versoes.values()})))} if versoes else {}
    etapas = _nomes(db, Etapa, (v.etapa_id for v in versoes.values()))
    nomes = _nomes(db, Usuario, list(concl) + [x.confirmada_por_id for x in apls.values()])
    execs: dict[int, Any] = {}
    fluxos: dict[int, Any] = {}
    if xids:
        from app.modules.orquestracao.models import FluxoExecucao, FluxoVersao

        execs = {x.id: x for x in db.scalars(select(FluxoExecucao).where(FluxoExecucao.id.in_(xids)))}
        fv_ids = {x.fluxo_versao_id for x in execs.values()}
        fluxos = {f.id: f for f in db.scalars(select(FluxoVersao).where(FluxoVersao.id.in_(fv_ids)))} if fv_ids else {}
    out: dict[int, dict[str, Any]] = {}
    for a in ats:
        d: dict[str, Any] = {"concluida_por_nome": nomes.get(a.concluida_por_id)}
        apl = apls.get(a.playbook_aplicacao_id)
        v = versoes.get(a.playbook_versao_id or (apl.playbook_versao_id if apl else None))
        if v is not None:
            p = pbs.get(v.playbook_id)
            d.update(playbook_id=v.playbook_id, playbook_nome=v.nome, playbook_versao=v.versao,
                     playbook_etapa_nome=etapas.get(v.etapa_id),
                     playbook_original=p is not None and dom_playbook.orientacao_original(
                         versao_atribuida=v.versao, versao_atual=p.versao,
                         playbook_ativo=p.ativo),
                     consulta_situacao=dom_playbook.situacao_consulta(apl is not None and apl.confirmada_em is not None))
            if apl is not None:
                d.update(consulta_confirmada_em=apl.confirmada_em,
                         consulta_confirmada_por_nome=nomes.get(apl.confirmada_por_id))
        x = execs.get(a.fluxo_execucao_id)
        if x is not None:
            fv = fluxos.get(x.fluxo_versao_id)
            d.update(fluxo_id=x.fluxo_id, fluxo_nome=fv.nome if fv else None, fluxo_versao=fv.versao if fv else None,
                     fluxo_situacao=x.situacao)
        out[a.id] = d
    return out


def contatos_ids_da_oportunidade(db: Session, op: Oportunidade) -> set[int]:
    """Pessoas que são contato da oportunidade: o principal + as associadas (`oportunidade_contato`)."""
    ids = set(db.scalars(select(OportunidadeContato.pessoa_id).where(OportunidadeContato.oportunidade_id == op.id)))
    if op.contato_id is not None:
        ids.add(op.contato_id)
    return ids


def nomes_empresas(db: Session, ids: Iterable[int | None]) -> dict[int, str]:
    return _nomes(db, Empresa, ids)


def nomes_usuarios(db: Session, ids: Iterable[int | None]) -> dict[int, str]:
    return _nomes(db, Usuario, ids)


def nomes_oportunidades(db: Session, ids: Iterable[int | None]) -> dict[int, str]:
    return _nomes(db, Oportunidade, ids, "titulo")


def nomes_produtos(db: Session, ids: Iterable[int | None]) -> dict[int, str]:
    return _nomes(db, Produto, ids)


def nomes_funis(db: Session, ids: Iterable[int | None]) -> dict[int, str]:
    return _nomes(db, Funil, ids)


def nomes_etapas(db: Session, ids: Iterable[int | None]) -> dict[int, str]:
    return _nomes(db, Etapa, ids)


# ------------------------------------------------------------------------------------------------ contexto da negociação
def contexto_negociacao(db: Session, op: Oportunidade) -> dict[str, Any]:
    """Contexto determinístico para o drawer: última comunicação vinculada (análise, se houver) + próxima ação.
    Sem probabilidade preditiva."""
    limite = "Leitura dos registros vinculados; hipótese de fechamento, sem probabilidade preditiva."
    proxima = db.scalar(select(Atividade).where(Atividade.oportunidade_id == op.id, Atividade.status == "pendente")
                        .order_by(Atividade.prazo, Atividade.hora_inicio, Atividade.id).limit(1))
    proxima_txt = f"{proxima.assunto} ({proxima.prazo.strftime('%d/%m/%Y')})" if proxima else None
    c = db.scalar(select(Comunicacao).where(Comunicacao.oportunidade_id == op.id)
                  .order_by(Comunicacao.data.desc().nullslast(), Comunicacao.id.desc()).limit(1))
    if c is None:
        texto = (f"Próxima atividade: {proxima_txt}." if proxima_txt
                 else "Sem comunicações vinculadas e sem atividade pendente vinculada.")
        return {"texto": texto, "fonte": None, "limite": limite + " Importe notas ou mensagens para enriquecer."}
    a = c.analise or {}
    partes = []
    if a.get("objecoes"):
        partes.append(f"Objeção: {a['objecoes'][0]}")
    if a.get("compromissos"):
        partes.append(f"Compromisso: {a['compromissos'][0]}")
    if not partes:
        trecho = c.conteudo.strip().replace("\n", " ")
        partes.append(trecho[:280] + ("…" if len(trecho) > 280 else ""))
    if proxima_txt:
        partes.append(f"Próxima atividade: {proxima_txt}")
    canal = {"reuniao": "reunião", "email": "e-mail", "whatsapp": "WhatsApp", "notas": "notas"}.get(c.canal, c.canal)
    data_txt = c.data.strftime("%d/%m/%Y") if c.data else "sem data"
    return {"texto": " · ".join(partes), "fonte": f"{canal} · {c.titulo or 'Comunicação'} · {data_txt}",
            "limite": limite}


def contagens_oportunidade(db: Session, op_id: int) -> dict[str, int]:
    return {
        "atividades_pendentes": db.scalar(select(func.count()).select_from(Atividade).where(
            Atividade.oportunidade_id == op_id, Atividade.status == "pendente")) or 0,
        "comunicacoes": db.scalar(select(func.count()).select_from(Comunicacao).where(
            Comunicacao.oportunidade_id == op_id)) or 0,
        "propostas": db.scalar(select(func.count()).select_from(Proposta).where(
            Proposta.oportunidade_id == op_id)) or 0,
    }


# ------------------------------------------------------------------------------------------------ cálculos
def soma(valores: Iterable[Decimal | None]) -> Decimal:
    return sum((v or ZERO for v in valores), ZERO)


def no_periodo(d: date | datetime | None, inicio: date, fim: date) -> bool:
    if d is None:
        return False
    if isinstance(d, datetime):
        d = d.date()
    return inicio <= d <= fim


def oportunidades_abertas_resumo(db: Session, funil_id: int | None = None) -> list[Oportunidade]:
    q = select(Oportunidade).where(Oportunidade.resultado == "aberta")
    if funil_id:
        q = q.where(Oportunidade.funil_id == funil_id)
    return list(db.scalars(q))


# ------------------------------------------------------------------------------------------------ proposta: documento
def modelo_proposta_padrao(db: Session) -> ModeloProposta | None:
    return db.scalar(select(ModeloProposta).where(ModeloProposta.padrao.is_(True), ModeloProposta.ativo.is_(True))
                     .order_by(ModeloProposta.id).limit(1))


def garantir_modelo_proposta(db: Session) -> None:
    """Sem nenhum modelo de proposta, cria "Proposta comercial padrão" (só `flush`: quem chama faz o commit)."""
    from app.domain.modelo_proposta import MODELO_INICIAL

    if db.scalar(select(func.count()).select_from(ModeloProposta)):
        return
    db.add(ModeloProposta(**MODELO_INICIAL, ativo=True))
    db.flush()


def modelo_da_proposta(db: Session, proposta: Proposta):
    """Modelo usado no documento: o da proposta; senão o padrão; senão os textos iniciais (sem gravar nada)."""
    from app.domain.modelo_proposta import MODELO_INICIAL

    m = db.get(ModeloProposta, proposta.modelo_proposta_id) if proposta.modelo_proposta_id else None
    return m or modelo_proposta_padrao(db) or ModeloProposta(**MODELO_INICIAL, ativo=True)


def variaveis_da_proposta(db: Session, proposta: Proposta, ref: date | None = None) -> dict[str, str | None]:
    from app.domain.modelo_proposta import valores_variaveis

    op = db.get(Oportunidade, proposta.oportunidade_id)
    emp = db.get(Empresa, proposta.empresa_id)
    contato = db.get(Pessoa, op.contato_id) if op is not None and op.contato_id else None
    resp = db.get(Usuario, proposta.responsavel_id)
    return valores_variaveis(
        empresa_nome=emp.nome if emp else None, empresa_cnpj=emp.documento if emp else None,
        contato_nome=contato.nome if contato else None, oportunidade_titulo=op.titulo if op else None,
        proposta_titulo=proposta.titulo, total=proposta.total, validade=proposta.validade,
        condicao=proposta.condicao, responsavel_nome=resp.nome if resp else None, hoje=ref or hoje())


def _endereco_texto(e: Empresa) -> str | None:
    linha1 = ", ".join(x for x in (e.logradouro, e.numero, e.complemento) if x)
    linha2 = " - ".join(x for x in (e.bairro, e.cidade, e.uf) if x)
    partes = [x for x in (linha1, linha2, f"CEP {e.cep}" if e.cep else None) if x]
    return " · ".join(partes) if partes else (e.endereco or None)


def gerar_pdf_proposta(db: Session, proposta: Proposta) -> bytes:
    """PDF da proposta (bytes). Não grava nada no banco. Assinatura estável: a frente WhatsApp anexa este PDF."""
    from app.core import storage
    from app.core.models import Identidade
    from app.domain.modelo_proposta import linha_item, mostra_faixa_rascunho
    from app.modules.comercial.pdf_proposta import DocumentoProposta, desenhar

    ref = hoje()
    ident = db.get(Identidade, 1) or db.scalar(select(Identidade).order_by(Identidade.id).limit(1))
    logo = None
    if ident is not None and storage.existe(ident.logo_path):
        try:
            logo = storage.ler(ident.logo_path)
        except (OSError, storage.ArquivoInvalido):
            logo = None
    modelo = modelo_da_proposta(db, proposta)
    valores = variaveis_da_proposta(db, proposta, ref)
    op = db.get(Oportunidade, proposta.oportunidade_id)
    emp = db.get(Empresa, proposta.empresa_id)
    contato = db.get(Pessoa, op.contato_id) if op is not None and op.contato_id else None
    resp = db.get(Usuario, proposta.responsavel_id)
    produto = db.get(Produto, proposta.produto_id) if proposta.produto_id else None
    item = linha_item(quantidade=proposta.quantidade, preco_unitario=proposta.preco_unitario,
                      desconto_pct=proposta.desconto_pct)
    itens = [{"descricao": str(i.get("descricao") or "-"), "quantidade": Decimal(str(i.get("quantidade") or 0)),
              "preco_unitario": Decimal(str(i.get("preco_unitario") or 0)),
              "desconto_pct": Decimal(str(i.get("desconto_pct") or 0)), "total": Decimal(str(i.get("total") or 0)),
              "recorrente": bool(i.get("recorrente")), "frequencia": i.get("frequencia")}
             for i in (proposta.itens or []) if isinstance(i, dict)]
    doc = DocumentoProposta(
        organizacao=(ident.nome_exibicao if ident else None) or "FlicSales OS",
        cor=ident.cor_destaque if ident else None, logo=logo,
        titulo=proposta.titulo, versao=proposta.versao, emissao=ref, validade=proposta.validade,
        status=proposta.status, rascunho=mostra_faixa_rascunho(proposta.status, proposta.desconto_pct),
        empresa_nome=emp.nome if emp else "-", empresa_cnpj=emp.documento if emp else None,
        empresa_endereco=_endereco_texto(emp) if emp else None,
        contato_nome=contato.nome if contato else None, contato_email=contato.email if contato else None,
        introducao=regras.renderizar_modelo(modelo.introducao, valores)[0],
        escopo=proposta.escopo,
        item_nome=produto.nome if produto else proposta.titulo,
        quantidade=item["quantidade"], preco_unitario=item["preco_unitario"], desconto_pct=item["desconto_pct"],
        total=proposta.total, mensalidade_adicional=proposta.mensalidade_adicional or ZERO,
        condicao=proposta.condicao, termos=regras.renderizar_modelo(modelo.termos, valores)[0],
        responsavel_nome=resp.nome if resp else None, responsavel_email=resp.email if resp else None,
        rodape=regras.renderizar_modelo(modelo.rodape, valores)[0],
        itens=itens,
    )
    return desenhar(doc)


# ------------------------------------------------------------------------------------------------ variáveis de modelo
def _campos_do_catalogo(objeto: str, obj: Any, extras: dict[str, Any] | None = None) -> dict[str, Any]:
    from app.domain.campos_padrao import CATALOGO

    out = {c.campo: getattr(obj, c.campo, None) for c in CATALOGO[objeto]}
    out.update(extras or {})
    return out


def variaveis_modelo(db: Session, *, usuario: Usuario | None, op: Oportunidade | None,
                     incluir_titulos: bool = False) -> dict[str, str | None]:
    """Valores de TODAS as variáveis de modelo de e-mail (app.domain.variaveis_modelo) para uma oportunidade.
    Assinatura estável: a automação (Orquestração) pode chamar com `usuario=None` (sem usuário/assinatura do usuário).
    `incluir_titulos`: {{titulo.valor}}/{{titulo.vencimento}} do primeiro recebível (só quem vê o Financeiro)."""
    from app.core.models import Identidade
    from app.domain.dinheiro import formatar_brl

    ident = db.get(Identidade, 1) or db.scalar(select(Identidade).order_by(Identidade.id).limit(1))
    v: dict[str, str | None] = {}
    v["usuario.nome"] = usuario.nome if usuario else None
    v["usuario.assinatura"] = (usuario.assinatura_email or None) if usuario else None
    v["assinatura.padrao"] = dom_variaveis.assinatura_padrao(ident.assinatura_email if ident else None,
                                                             usuario.assinatura_email if usuario else None)
    if op is None:
        return v
    resp = db.get(Usuario, op.responsavel_id) if op.responsavel_id else None
    v["responsavel.nome"] = resp.nome if resp else None
    v["responsavel.assinatura"] = (resp.assinatura_email or None) if resp else None
    emp = db.get(Empresa, op.empresa_id) if op.empresa_id else None
    contato = db.get(Pessoa, op.contato_id) if op.contato_id else None
    funil = db.get(Funil, op.funil_id) if op.funil_id else None
    etapa = db.get(Etapa, op.etapa_id) if op.etapa_id else None
    legado = (op.campos_custom or {}).get("interesse")
    v.update(dom_variaveis.valores_objeto("oportunidade", _campos_do_catalogo("oportunidade", op, {
        "empresa_id": emp.nome if emp else None, "contato_id": contato.nome if contato else None,
        "funil_id": funil.nome if funil else None, "etapa": etapa.nome if etapa else None,
        "responsavel": resp.nome if resp else None,
        "interesse": rotulo_interesse(op.interesse, None if legado is None else str(legado)),
        "valor_unico": op.valor_unico, "valor_recorrente": op.valor_recorrente,
        "frequencia": dom_condicoes.ROTULO_FREQUENCIA.get(op.frequencia or "") or None,
        "valor_contrato": valor_contrato_de(op), "vigencia_meses": op.vigencia_meses}),
        op.campos_custom, legado_custom=True))
    if emp is not None:
        v.update(dom_variaveis.valores_objeto("empresa", _campos_do_catalogo("empresa", emp), emp.campos_custom))
    if contato is not None:
        empresa_contato = db.get(Empresa, contato.empresa_id) if contato.empresa_id else None
        v.update(dom_variaveis.valores_objeto("contato", _campos_do_catalogo("pessoa", contato, {
            "empresa_id": empresa_contato.nome if empresa_contato else None}), contato.campos_custom))
    itens = itens_da_oportunidade(db, op.id)
    if itens:
        item = itens[0]
        prod = db.get(Produto, item.produto_id) if item.produto_id else None
        campos = _campos_do_catalogo("produto", prod) if prod is not None else {"nome": item.descricao}
        if prod is not None:
            campos["tipo"] = {"servico": "Serviço", "produto": "Produto"}.get(prod.tipo, prod.tipo)
        campos.update({"quantidade": item.quantidade, "preco_unitario": item.preco_unitario,
                       "desconto": f"{Decimal(item.desconto_pct).normalize():f}".replace(".", ",") + "%",
                       "total": item.total})
        v.update(dom_variaveis.valores_objeto("produto", campos, prod.campos_custom if prod else None))
    if incluir_titulos:
        from app.modules.financeiro.servico import recebiveis_da_oportunidade

        titulos = recebiveis_da_oportunidade(db, op.id)
        if titulos:
            v["titulo.valor"] = formatar_brl(titulos[0].valor_original or ZERO)
            v["titulo.vencimento"] = titulos[0].vencimento.strftime("%d/%m/%Y")
    return v
