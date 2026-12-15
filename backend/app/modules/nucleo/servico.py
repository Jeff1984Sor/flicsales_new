"""Serviços do Núcleo que OUTROS módulos chamam. Assinaturas estáveis — mudar exige combinar com o coordenador.

- `obter_ou_criar_empresa(db, nome, ...)`  empresa nascendo dentro da oportunidade (nome basta; sem duplicar).
- `cadastro_salvo(db, empresa, origem_modulo=, usuario_id=)`  avisa os fluxos de trabalho que a empresa foi salva.
- `validar_campos_custom(db, objeto, enviados, atuais=None)`  valida o JSON `campos_custom` de empresa/pessoa/
  oportunidade contra o catálogo `campo_custom` e devolve o dicionário final (levanta `RegraViolada` → 400).
- `vinculos_da_empresa(db, empresa_id)` / `mesclar_empresas(db, destino=, origem=)`  qualidade dos dados (antigo).
- `unir_cadastros(db, tipo, principal, absorvido, completar=)`  união genérica de empresa/pessoa (parte 4, §1.6).
- `dependencias_do_campo(db, campo)`  onde um campo personalizado é usado (dashboards, automações, etapas).
- `propagar_endereco_empresa(db, empresa)`  endereço da empresa mudou → pessoas com `usa_endereco_da_empresa`
  recebem o novo (devolve o que mudou para o chamador auditar como `pessoa.endereco_da_empresa`).
- `campos_padrao(db, objeto)` / `validar_campos_padrao(db, objeto, valores, criando=)`  campos fixos com a
  obrigatoriedade/visibilidade configurada em Campos de dados; a validação levanta `RegraViolada` (→ 400). Usada nos
  POST/PATCH de empresa, pessoa, produto e oportunidade (Comercial).
- `opcoes_da_lista(db, tipo)` / `garantir_listas_padrao(db)`  listas da Governança (segmento, porte, origem, motivo de perda).

Nenhuma função faz commit: a rota (ou o módulo chamador) audita e confirma.
"""

import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import Column, Table, select, update
from sqlalchemy.orm import Session

from app.core.db import Base
from app.domain import RegraViolada
from app.domain import campos_padrao as cp
from app.domain import listas as dom_listas
from app.domain import qualidade as dom_q
from app.domain.cadastro import (
    PAPEIS_EMPRESA,
    PessoaEndereco,
    chave_de_nome,
    endereco_de,
    endereco_vazio,
    propagar_endereco,
    validar_nome,
    validar_papeis,
)
from app.domain.contatos import principal_de
from app.modules.nucleo.models import Anexo, CampoCustom, CampoPadraoConfig, Empresa, OpcaoLista, Pessoa, Produto
from app.modules.nucleo.regras import DefCampo
from app.modules.nucleo.regras import validar_campos_custom as _validar

# ------------------------------------------------------------------------------------------------- empresa


def empresa_com_nome(db: Session, nome: str, *, exceto_id: int | None = None) -> Empresa | None:
    """Empresa (ativa ou não) cujo nome normalizado colide com `nome`."""
    q = select(Empresa).where(Empresa.nome_chave == chave_de_nome(nome))
    if exceto_id is not None:
        q = q.where(Empresa.id != exceto_id)
    return db.scalar(q)


def garantir_nome_livre(db: Session, nome: str, *, exceto_id: int | None = None) -> str:
    """Limpa o nome e recusa duplicidade ("Já existe empresa com este nome")."""
    limpo = validar_nome(nome, o_que="o nome da empresa")
    if empresa_com_nome(db, limpo, exceto_id=exceto_id) is not None:
        raise RegraViolada("Já existe empresa com este nome")
    return limpo


def obter_ou_criar_empresa(db: Session, nome: str, *, responsavel_id: int | None = None,
                           papeis: list[str] | None = None) -> tuple[Empresa, bool]:
    """Devolve (empresa, criada). Se já existe empresa com o mesmo nome normalizado, devolve ELA (sem duplicar) e
    acrescenta os `papeis` pedidos. Só faz flush."""
    limpo = validar_nome(nome, o_que="o nome da empresa")
    existente = empresa_com_nome(db, limpo)
    if existente is not None:
        if papeis:
            existente.papeis = sorted(set(existente.papeis) | set(validar_papeis(papeis)), key=PAPEIS_EMPRESA.index)
            db.flush()
        return existente, False
    e = Empresa(nome=limpo, responsavel_id=responsavel_id, campos_custom={})
    e.papeis = validar_papeis(papeis or ["prospect"])
    db.add(e)
    db.flush()
    return e, True


def modulo_do_cadastro(empresa: Empresa, origem: str | None = None) -> str:
    """Módulo de origem de um cadastro salvo (para os fluxos de trabalho): o informado pela tela; senão Financeiro
    quando a empresa é só fornecedor, Comercial nos demais casos."""
    if origem in ("comercial", "financeiro"):
        return origem
    papeis = set(empresa.papeis)
    return "financeiro" if papeis == {"fornecedor"} else "comercial"


def cadastro_salvo(db: Session, empresa: Empresa, *, origem_modulo: str | None, usuario_id: int | None) -> list:
    """Empresa criada/alterada: dispara o evento "cadastro_salvo" dos fluxos de trabalho (revisão de cadastro sem
    e-mail financeiro). Use em TODO caminho que salva empresa (Núcleo, Financeiro e a empresa que nasce na
    oportunidade). Não faz commit."""
    from app.modules.orquestracao import fluxos_servico

    db.flush()
    return fluxos_servico.disparar_cadastro(db, empresa, modulo_do_cadastro(empresa, origem_modulo), usuario_id)


def propagar_endereco_empresa(db: Session, empresa: Empresa) -> list[tuple[Pessoa, dict, dict]]:
    """Copia o endereço da empresa para as pessoas vinculadas com a marca ligada (regra em
    app.domain.cadastro.propagar_endereco). Devolve [(pessoa, antes, depois)] de quem mudou. Só flush; quem chama
    audita (`pessoa.endereco_da_empresa`) e confirma."""
    pessoas = {p.id: p for p in db.scalars(select(Pessoa).where(Pessoa.empresa_id == empresa.id))}
    mudancas = propagar_endereco(endereco_de(empresa), [
        PessoaEndereco(p.id, p.usa_endereco_da_empresa, endereco_de(p)) for p in pessoas.values()])
    out = []
    for pid, novo in mudancas:
        p = pessoas[pid]
        antes = endereco_de(p)
        for k, v in novo.items():
            setattr(p, k, v)
        out.append((p, {k: v for k, v in antes.items() if novo[k] != v}, {k: v for k, v in novo.items() if antes[k] != v}))
    db.flush()
    return out


# ------------------------------------------------------------------------------------------------- campos padrões


def campos_padrao(db: Session, objeto: str) -> list[cp.CampoEfetivo]:
    """Catálogo do objeto com a configuração gravada (sem linha = padrão do catálogo)."""
    configs = {c.campo: cp.Config(c.obrigatorio, c.visivel, c.ordem)
               for c in db.scalars(select(CampoPadraoConfig).where(CampoPadraoConfig.objeto == objeto))}
    return cp.efetivos(objeto, configs)


def validar_campos_padrao(db: Session, objeto: str, valores: dict[str, Any], *, criando: bool) -> None:
    """Exige os campos padrões obrigatórios (criar: todos; alterar: só os enviados). Levanta RegraViolada."""
    cp.validar_obrigatorios(objeto, campos_padrao(db, objeto), valores, criando=criando)


# ------------------------------------------------------------------------------------------------- listas


def opcoes_da_lista(db: Session, tipo: str, *, so_ativas: bool = True) -> list[OpcaoLista]:
    q = select(OpcaoLista).where(OpcaoLista.tipo == dom_listas.validar_tipo(tipo))
    if so_ativas:
        q = q.where(OpcaoLista.ativo.is_(True))
    return list(db.scalars(q.order_by(OpcaoLista.ordem, OpcaoLista.id)))


def garantir_listas_padrao(db: Session) -> int:
    """Semeia as listas vazias com os padrões + valores já usados nos dados (idempotente). Só flush."""
    from app.modules.comercial.models import Oportunidade

    usados = {
        "segmento": list(db.scalars(select(Empresa.segmento).where(Empresa.segmento.is_not(None)).distinct())),
        "porte": [],
        "origem": list(db.scalars(select(Empresa.origem).where(Empresa.origem.is_not(None)).distinct())),
        "motivo_perda": list(db.scalars(select(Oportunidade.motivo_perda)
                                        .where(Oportunidade.motivo_perda.is_not(None)).distinct())),
    }
    n = 0
    for tipo in dom_listas.TIPOS:
        if db.scalar(select(OpcaoLista.id).where(OpcaoLista.tipo == tipo).limit(1)):
            continue
        for ordem, nome in enumerate(dom_listas.iniciais(tipo, usados[tipo]), 1):
            db.add(OpcaoLista(tipo=tipo, nome=nome, ordem=ordem, ativo=True))
            n += 1
    db.flush()
    return n


# ------------------------------------------------------------------------------------------------- campos custom


def definicoes(db: Session, objeto: str) -> list[DefCampo]:
    campos = db.scalars(select(CampoCustom).where(CampoCustom.objeto == objeto).order_by(CampoCustom.ordem,
                                                                                          CampoCustom.id))
    return [DefCampo(slug=c.slug, nome=c.nome, tipo=c.tipo, opcoes=tuple(c.opcoes or ()), obrigatorio=c.obrigatorio,
                     arquivado=c.arquivado) for c in campos]


def validar_campos_custom(db: Session, objeto: str, enviados: dict[str, Any] | None,
                          atuais: dict[str, Any] | None = None, *, exigir_obrigatorios: bool = True) -> dict[str, Any]:
    """Valida `enviados` (parcial: None apaga a chave) sobre `atuais` e devolve o JSON final para gravar."""
    return _validar(definicoes(db, objeto), enviados, atuais, exigir_obrigatorios=exigir_obrigatorios)


def _modelo_do_objeto(objeto: str):
    if objeto == "empresa":
        return Empresa
    if objeto == "pessoa":
        return Pessoa
    if objeto == "produto":
        return Produto
    from app.modules.comercial.models import Oportunidade

    return Oportunidade


def preenchimentos(db: Session, objeto: str) -> Counter:
    """Quantos registros do objeto têm cada slug preenchido (contagem em Python: JSON portátil SQLite/Postgres)."""
    modelo = _modelo_do_objeto(objeto)
    c: Counter = Counter()
    for valores in db.scalars(select(modelo.campos_custom)):
        for k, v in (valores or {}).items():
            if v not in (None, "", []):
                c[k] += 1
    return c


def valores_em_uso(db: Session, objeto: str, slug: str) -> Counter:
    """{opção: quantos registros a usam}. Seleção múltipla (lista) conta cada opção marcada."""
    modelo = _modelo_do_objeto(objeto)
    c: Counter = Counter()
    for valores in db.scalars(select(modelo.campos_custom)):
        v = (valores or {}).get(slug)
        for item in (v if isinstance(v, list) else [v]):
            if item not in (None, ""):
                c[str(item)] += 1
    return c


@dataclass
class Uso:
    tipo: str  # dashboard | automacao | etapa | registros
    id: int | None
    nome: str
    detalhe: str
    ativa: bool


def _automacao_usa(a: Any, campo: CampoCustom) -> bool:
    alvo = (a.campo or "").strip().lower()
    nomes = {campo.slug, f"{campo.objeto}.{campo.slug}", f"campos_custom.{campo.slug}",
             f"{campo.objeto}.campos_custom.{campo.slug}", str(campo.id), f"campo:{campo.id}"}
    if alvo and alvo in nomes:
        return True
    variavel = re.compile(r"\{\{\s*" + re.escape(f"{campo.objeto}.{campo.slug}") + r"\s*\}\}")
    return bool(variavel.search(a.conteudo or ""))


def dependencias_do_campo(db: Session, campo: CampoCustom, *, preenchidos: int | None = None) -> list[Uso]:
    """Onde o campo é usado. Só leitura nos modelos dos outros módulos. `ativa=True` bloqueia o arquivamento sem
    confirmação (indicador ativo, automação ativa, etapa que exige o campo)."""
    from app.modules.comercial.models import Etapa, Funil, IndicadorConfig
    from app.modules.orquestracao.models import Automacao

    usos: list[Uso] = []
    for ind in db.scalars(select(IndicadorConfig).where(IndicadorConfig.filtro_campo_id == campo.id)):
        filtro = f" = {ind.filtro_valor}" if ind.filtro_valor else ""
        usos.append(Uso("dashboard", ind.id, ind.nome, f"Indicador filtra por {campo.nome}{filtro}", ind.ativo))
    for a in db.scalars(select(Automacao).order_by(Automacao.id)):
        if _automacao_usa(a, campo):
            usos.append(Uso("automacao", a.id, a.nome, f"Automação {a.area} · estado {a.estado}", a.estado == "ativa"))
    if campo.exigido_na_etapa_id:
        etapa = db.get(Etapa, campo.exigido_na_etapa_id)
        if etapa is not None:
            funil = db.get(Funil, etapa.funil_id)
            usos.append(Uso("etapa", etapa.id, f"{funil.nome if funil else 'Funil'} · {etapa.nome}",
                            "A etapa exige este campo para avançar", True))
    n = preenchidos if preenchidos is not None else preenchimentos(db, campo.objeto).get(campo.slug, 0)
    if n:
        usos.append(Uso("registros", None, f"{n} registro(s) preenchido(s)",
                        "Os valores ficam guardados; arquivar só tira o campo dos formulários.", False))
    return usos


# ------------------------------------------------------------------------------------------------- qualidade dos dados


def referencias_a_empresa() -> list[tuple[Table, Column]]:
    """Todas as colunas (de qualquer módulo) com FK para `empresa.id` — lidas do metadata, então tabela nova de outro
    módulo entra sozinha na mesclagem."""
    refs = []
    for tabela in Base.metadata.sorted_tables:
        for fk in tabela.foreign_keys:
            if fk.column.table.name == "empresa" and fk.column.name == "id" and not (
                    tabela.name == "empresa" and fk.parent.name in dom_q.IGNORAR_NA_UNIAO):
                refs.append((tabela, fk.parent))
    return refs


def vinculos_da_empresa(db: Session, empresa_id: int) -> dict[str, int]:
    """{"tabela.coluna": quantidade} de registros que apontam para a empresa."""
    from sqlalchemy import func

    out = {}
    for tabela, coluna in referencias_a_empresa():
        n = db.scalar(select(func.count()).select_from(tabela).where(coluna == empresa_id)) or 0
        if n:
            out[f"{tabela.name}.{coluna.name}"] = n
    return out


_COPIAVEIS = ("documento", "nome_fantasia", "segmento", "porte", "site", "email_financeiro", "telefone", "endereco",
              "responsavel_id", "origem", "categoria_padrao_id", "condicao_habitual")


def mesclar_empresas(db: Session, *, destino: Empresa, origem: Empresa, hoje: date) -> dict[str, int]:
    """Move TODOS os vínculos de `origem` para `destino` (UPDATE em cada FK para empresa), completa os campos vazios do
    destino com os da origem, une papéis e campos personalizados (o destino prevalece) e inativa a origem.
    Devolve {"tabela.coluna": movidos}. Só flush."""
    if destino.id == origem.id:
        raise RegraViolada("Escolha duas empresas diferentes para mesclar.")
    if not destino.ativo:
        raise RegraViolada("A empresa que fica precisa estar ativa.")
    movidos: dict[str, int] = {}
    for tabela, coluna in referencias_a_empresa():
        r = db.execute(update(tabela).where(coluna == origem.id).values({coluna.name: destino.id}))
        if r.rowcount:
            movidos[f"{tabela.name}.{coluna.name}"] = r.rowcount
    for campo in _COPIAVEIS:
        if getattr(destino, campo) in (None, "") and getattr(origem, campo) not in (None, ""):
            setattr(destino, campo, getattr(origem, campo))
    if endereco_vazio(endereco_de(destino)) and not endereco_vazio(endereco_de(origem)):  # endereço vem inteiro
        for k, v in endereco_de(origem).items():
            setattr(destino, k, v)
    destino.papeis = [p for p in PAPEIS_EMPRESA if p in set(destino.papeis) | set(origem.papeis)]
    destino.campos_custom = {**(origem.campos_custom or {}), **(destino.campos_custom or {})}
    if origem.observacoes:
        destino.observacoes = "\n".join(x for x in (destino.observacoes, f"[{origem.nome}] {origem.observacoes}") if x)
    origem.ativo = False
    origem.unida_em_id = destino.id  # 0010: absorvida (some das listas e mostra "unida em")
    nota = f"Mesclada em “{destino.nome}” em {hoje.strftime('%d/%m/%Y')}."
    origem.observacoes = "\n".join(x for x in (origem.observacoes, nota) if x)
    db.flush()
    # o UPDATE em massa não atualiza objetos já carregados na sessão: recarregue-os (as FKs mudaram no banco)
    for obj in list(db.identity_map.values()):
        if obj is not destino and obj is not origem:
            db.expire(obj)
    return movidos


# ------------------------------------------------------------------------------------------------- união (parte 4)
# Referências por id guardadas em JSON (não são FK; o metadata não as enxerga): (tabela, coluna com lista de ids)
REFERENCIAS_JSON: dict[str, tuple[tuple[str, str], ...]] = {"pessoa": (("atividade", "participantes_ids"),)}


def _modelo_uniao(tipo: str):
    return Empresa if tipo == "empresa" else Pessoa


@dataclass
class ResultadoUniao:
    movidos: dict[str, int]
    descartados: dict[str, int]
    completados: dict[str, Any]


def _mover_vinculos(db: Session, tipo: str, de: int, para: int) -> tuple[dict[str, int], dict[str, int]]:
    """UPDATE de cada FK para `<tipo>.id` (descobertas no metadata). Linha que repetiria uma chave única do principal
    é descartada (a do principal fica). Devolve ({tabela.coluna: movidos}, {tabela.coluna: descartados})."""
    from sqlalchemy import and_, delete

    movidos: dict[str, int] = {}
    descartados: dict[str, int] = {}
    for ref in dom_q.referencias(Base.metadata, tipo):
        tabela = Base.metadata.tables[ref.tabela]
        col = tabela.c[ref.coluna]
        if ref.unicas:
            outras = sorted({c for u in ref.unicas for c in u})
            existentes = [dict(r._mapping) for r in db.execute(
                select(*[tabela.c[c] for c in outras]).where(col == para))] if outras else                 [{} for _ in db.execute(select(col).where(col == para))]
            pk = list(tabela.primary_key.columns)
            for linha in db.execute(select(tabela).where(col == de)).mappings().all():
                if dom_q.colide(linha, ref.unicas, existentes):
                    db.execute(delete(tabela).where(and_(*[c == linha[c.name] for c in pk])))
                    descartados[ref.chave] = descartados.get(ref.chave, 0) + 1
                else:
                    existentes.append({c: linha[c] for c in outras})
        r = db.execute(update(tabela).where(col == de).values({col.name: para}))
        if r.rowcount:
            movidos[ref.chave] = r.rowcount
    for nome_tabela, coluna in REFERENCIAS_JSON.get(tipo, ()):
        tabela = Base.metadata.tables[nome_tabela]
        pk = list(tabela.primary_key.columns)
        n = 0
        for linha in db.execute(select(*pk, tabela.c[coluna])).all():
            ids = linha[-1] or []
            if de in ids:
                db.execute(update(tabela).where(*[c == v for c, v in zip(pk, linha[:-1], strict=True)])
                           .values({coluna: dom_q.trocar_id_na_lista(ids, de, para)}))
                n += 1
        if n:
            movidos[f"{nome_tabela}.{coluna}"] = n
    # anexos apontam por tipo + id (sem FK): acompanham o cadastro
    anexos = db.execute(update(Anexo).where(Anexo.objeto_tipo == tipo, Anexo.objeto_id == de).values(objeto_id=para))
    if anexos.rowcount:
        movidos["anexo.objeto_id"] = anexos.rowcount
    # quem já tinha sido unido ao absorvido passa a apontar para o principal (não é vínculo de negócio)
    modelo = _modelo_uniao(tipo)
    db.execute(update(modelo).where(modelo.unida_em_id == de).values(unida_em_id=para))
    return movidos, descartados


def unir_cadastros(db: Session, tipo: str, principal: Any, absorvido: Any, *,
                   completar: list[str] | None = None) -> ResultadoUniao:
    """União de dois cadastros (empresa ou pessoa) — regras em app.domain.qualidade. Move todos os vínculos do
    absorvido para o principal, completa os campos vazios escolhidos (None = todos), junta papéis, campos
    personalizados (o principal prevalece) e contatos, e deixa o absorvido inativo com `unida_em_id`. Só flush: a rota
    grava `uniao_cadastro`, audita e confirma."""
    dom_q.validar_uniao(tipo, dom_q.CadastroRef(principal.id, principal.nome, principal.ativo, principal.unida_em_id),
                        dom_q.CadastroRef(absorvido.id, absorvido.nome, absorvido.ativo, absorvido.unida_em_id))
    campos = [c for c, _ in dom_q.CAMPOS_COMPARACAO[tipo]]
    valores = dom_q.completar(tipo, {c: getattr(principal, c) for c in campos},
                              {c: getattr(absorvido, c) for c in campos}, completar)
    db.flush()
    movidos, descartados = _mover_vinculos(db, tipo, absorvido.id, principal.id)
    for k, v in valores.items():
        setattr(principal, k, v)
    principal.campos_custom = {**(absorvido.campos_custom or {}), **(principal.campos_custom or {})}
    if tipo == "empresa":
        principal.papeis = [p for p in PAPEIS_EMPRESA if p in set(principal.papeis) | set(absorvido.papeis)]
    else:
        principal.telefones = dom_q.unir_contatos(principal.telefones, absorvido.telefones, "numero")
        principal.emails = dom_q.unir_contatos(principal.emails, absorvido.emails, "email")
        # os campos simples espelham o principal da lista
        principal.telefone = principal.telefone or principal_de(principal.telefones, "numero")
        principal.email = principal.email or principal_de(principal.emails, "email")
    absorvido.ativo = False
    absorvido.unida_em_id = principal.id
    db.flush()
    # o UPDATE em massa não atualiza objetos já carregados na sessão: recarregue-os (as FKs mudaram no banco)
    for obj in list(db.identity_map.values()):
        if obj is not principal and obj is not absorvido:
            db.expire(obj)
    return ResultadoUniao(movidos, descartados, valores)
