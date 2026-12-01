"""Qualidade de dados (contrato parte 4, §1.6): duplicidades, dados incompletos, vínculos a revisar e a UNIÃO de
cadastros (empresa ou pessoa). Funções puras: recebem dados simples e devolvem decisões; a rota carrega, chama, grava
e audita.

Regras:
- Duplicidade de EMPRESA: mesmo CNPJ/CPF (só dígitos), mesmo nome comparável (sem acento, sem pontuação, sem Ltda/ME/
  S.A./EIRELI…) ou nome muito parecido. De PESSOA: mesmo e-mail (sem diferenciar maiúsculas) ou mesmo telefone (só
  dígitos, sem o 55 do país). Pares marcados "Manter separados" não ligam o grupo.
- União: todos os vínculos do absorvido passam para o principal (toda coluna com FK para a tabela, descoberta no
  metadata — `referencias`), exceto `unida_em_id`. Linha que colidiria numa chave única (ex.: a pessoa já está na
  mesma oportunidade) é descartada: a do principal fica. Campos vazios do principal podem ser completados pelo outro.
  O absorvido fica inativo com `unida_em_id = principal`. Valores financeiros e histórico ficam como estão (só a FK
  muda). Unir não se desfaz pela tela.
"""

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

from app.domain import RegraViolada

TIPOS = ("empresa", "pessoa")
IGNORAR_NA_UNIAO = ("unida_em_id",)

# ================================================================================================= normalização
_SUFIXOS = re.compile(r"\b(ltda|me|epp|eireli|s a|sa|s s|ss|cia|companhia|mei|limitada|eirelli)\b")


def _sem_acento(texto: str | None) -> str:
    return unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()


def so_digitos(texto: str | None) -> str:
    return re.sub(r"\D", "", str(texto or ""))


def nome_comparavel(nome: str | None) -> str:
    """"Aurora Consultoria Ltda." → "aurora consultoria" (sem acento, pontuação e sufixos societários)."""
    s = _sem_acento(nome).replace("&", " ")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = _SUFIXOS.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def email_comparavel(email: str | None) -> str | None:
    e = (email or "").strip().lower()
    return e if "@" in e else None


def telefone_comparavel(telefone: str | None) -> str | None:
    """Só dígitos, sem o 55 do país e sem o 0 de longa distância. Menos de 10 dígitos (sem DDD) não compara."""
    d = so_digitos(telefone)
    if len(d) >= 12 and d.startswith("55"):
        d = d[2:]
    d = d.lstrip("0")
    return d if len(d) >= 10 else None


# ================================================================================================= duplicidades
@dataclass(frozen=True)
class EmpresaQ:
    id: int
    nome: str
    documento: str | None = None


@dataclass(frozen=True)
class PessoaQ:
    id: int
    nome: str
    emails: tuple[str, ...] = ()
    telefones: tuple[str, ...] = ()


@dataclass(frozen=True)
class Par:
    a: int
    b: int
    motivo: str
    forca: float  # 1.0 = certeza (mesmo documento/e-mail); menos = semelhança de nome


@dataclass(frozen=True)
class Grupo:
    tipo: str
    ids: tuple[int, ...]
    motivo: str
    forca: float


def _par(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a < b else (b, a)


def pares_empresas(empresas: Iterable[EmpresaQ], *, limiar: float = 0.88) -> list[Par]:
    """Pares (a < b) de empresas prováveis duplicadas. Semelhança de nome só é medida entre nomes que começam pela
    mesma palavra (evita comparar todas com todas)."""
    lista = sorted(empresas, key=lambda e: e.id)
    pares: dict[tuple[int, int], Par] = {}

    def guardar(a: int, b: int, motivo: str, forca: float) -> None:
        k = _par(a, b)
        if k not in pares or pares[k].forca < forca:
            pares[k] = Par(k[0], k[1], motivo, forca)

    por_doc: dict[str, list[int]] = {}
    por_nome: dict[str, list[int]] = {}
    por_palavra: dict[str, list[tuple[int, str]]] = {}
    for e in lista:
        d = so_digitos(e.documento)
        if len(d) >= 11:
            por_doc.setdefault(d, []).append(e.id)
        n = nome_comparavel(e.nome)
        if n:
            por_nome.setdefault(n, []).append(e.id)
            por_palavra.setdefault(n.split(" ")[0], []).append((e.id, n))
    for doc, ids in por_doc.items():
        motivo = "Mesmo CNPJ" if len(doc) == 14 else "Mesmo CPF"
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                guardar(a, b, motivo, 1.0)
    for ids in por_nome.values():
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                guardar(a, b, "Mesmo nome", 0.99)
    for itens in por_palavra.values():
        for i, (a, na) in enumerate(itens):
            for b, nb in itens[i + 1:]:
                if na == nb:
                    continue
                m = SequenceMatcher(None, na, nb)
                if m.real_quick_ratio() < limiar or m.quick_ratio() < limiar:
                    continue
                r = m.ratio()
                if r >= limiar:
                    guardar(a, b, "Nome parecido", round(r, 2))
    return sorted(pares.values(), key=lambda p: (-p.forca, p.a, p.b))


def pares_pessoas(pessoas: Iterable[PessoaQ]) -> list[Par]:
    """Pares (a < b) de pessoas com o mesmo e-mail ou o mesmo telefone."""
    pares: dict[tuple[int, int], Par] = {}
    por_email: dict[str, list[int]] = {}
    por_tel: dict[str, list[int]] = {}
    for p in sorted(pessoas, key=lambda x: x.id):
        for e in {email_comparavel(x) for x in p.emails} - {None}:
            por_email.setdefault(e, []).append(p.id)
        for t in {telefone_comparavel(x) for x in p.telefones} - {None}:
            por_tel.setdefault(t, []).append(p.id)
    for indice, motivo, forca in ((por_email, "Mesmo e-mail", 1.0), (por_tel, "Mesmo telefone", 0.98)):
        for ids in indice.values():
            for i, a in enumerate(ids):
                for b in ids[i + 1:]:
                    k = _par(a, b)
                    if k not in pares or pares[k].forca < forca:
                        pares[k] = Par(k[0], k[1], motivo, forca)
    return sorted(pares.values(), key=lambda p: (-p.forca, p.a, p.b))


def agrupar(tipo: str, pares: Iterable[Par], ignorados: Iterable[tuple[int, int]] = ()) -> list[Grupo]:
    """Grupos (componentes ligados pelos pares não ignorados). O motivo do grupo é o do par mais forte. Um grupo cujos
    pares foram TODOS marcados "Manter separados" some."""
    fora = {_par(a, b) for a, b in ignorados}
    validos = [p for p in pares if (p.a, p.b) not in fora]
    pai: dict[int, int] = {}

    def raiz(x: int) -> int:
        pai.setdefault(x, x)
        while pai[x] != x:
            pai[x] = pai[pai[x]]
            x = pai[x]
        return x

    for p in validos:
        ra, rb = raiz(p.a), raiz(p.b)
        if ra != rb:
            pai[max(ra, rb)] = min(ra, rb)
    grupos: dict[int, list[Par]] = {}
    for p in validos:
        grupos.setdefault(raiz(p.a), []).append(p)
    out = []
    for ps in grupos.values():
        ids = tuple(sorted({i for p in ps for i in (p.a, p.b)}))
        melhor = max(ps, key=lambda p: (p.forca, -p.a))
        out.append(Grupo(tipo, ids, melhor.motivo, melhor.forca))
    return sorted(out, key=lambda g: (-g.forca, g.ids))


def texto_contagens(contagens: Iterable[tuple[int, str, str]]) -> str:
    """[(2, "oportunidade", "oportunidades"), (1, "contato", "contatos")] → "2 oportunidades · 1 contato"."""
    return " · ".join(f"{n} {um if n == 1 else varios}" for n, um, varios in contagens)


# ================================================================================================= união
@dataclass(frozen=True)
class Referencia:
    """Coluna de uma tabela que aponta (FK) para o cadastro. `unicas`: para cada chave única (ou PK) que contém a
    coluna, as OUTRAS colunas da chave (tupla vazia = a coluna sozinha é única)."""

    tabela: str
    coluna: str
    unicas: tuple[tuple[str, ...], ...] = ()

    @property
    def chave(self) -> str:
        return f"{self.tabela}.{self.coluna}"


def referencias(metadata: Any, alvo: str, *, ignorar: Iterable[str] = IGNORAR_NA_UNIAO) -> list[Referencia]:
    """Todas as colunas com FK para `<alvo>.id` no `MetaData` do SQLAlchemy (tabela nova de qualquer módulo entra
    sozinha), menos as colunas em `ignorar` da própria tabela-alvo (ex.: `unida_em_id`). Só lê o metadata."""
    from sqlalchemy import PrimaryKeyConstraint, UniqueConstraint

    ignorar = set(ignorar)
    out: list[Referencia] = []
    for tabela in metadata.sorted_tables:
        for fk in sorted(tabela.foreign_keys, key=lambda f: f.parent.name):
            if fk.column.table.name != alvo or fk.column.name != "id":
                continue
            col = fk.parent
            if tabela.name == alvo and col.name in ignorar:
                continue
            unicas: list[tuple[str, ...]] = []
            for c in tabela.constraints:
                if isinstance(c, PrimaryKeyConstraint | UniqueConstraint) and col.name in c.columns.keys():
                    unicas.append(tuple(sorted(n for n in c.columns.keys() if n != col.name)))
            for ix in tabela.indexes:
                if ix.unique and col.name in ix.columns.keys():
                    unicas.append(tuple(sorted(n for n in ix.columns.keys() if n != col.name)))
            out.append(Referencia(tabela.name, col.name, tuple(sorted(set(unicas)))))
    return out


@dataclass(frozen=True)
class CadastroRef:
    id: int
    nome: str
    ativo: bool = True
    unida_em_id: int | None = None


def validar_uniao(tipo: str, principal: CadastroRef, absorvido: CadastroRef) -> None:
    if tipo not in TIPOS:
        raise RegraViolada("Tipo inválido. Use empresa ou pessoa.")
    if principal.id == absorvido.id:
        raise RegraViolada("Escolha dois cadastros diferentes para unir.")
    if principal.unida_em_id is not None:
        raise RegraViolada(f"“{principal.nome}” já foi unido a outro cadastro. Escolha como principal o cadastro "
                           "que ficou.")
    if absorvido.unida_em_id is not None:
        raise RegraViolada(f"“{absorvido.nome}” já foi unido a outro cadastro. Atualize a tela.")
    if not principal.ativo:
        raise RegraViolada(f"O cadastro principal (“{principal.nome}”) está inativo. Reative-o ou escolha o outro "
                           "como principal.")


def colide(linha: Mapping[str, Any], unicas: tuple[tuple[str, ...], ...],
           existentes_do_principal: Iterable[Mapping[str, Any]]) -> bool:
    """A linha do absorvido, depois de apontar para o principal, repetiria uma chave única que o principal já tem?"""
    existentes = list(existentes_do_principal)
    for outras in unicas:
        if not outras:
            if existentes:
                return True
            continue
        alvo = tuple(linha.get(c) for c in outras)
        if any(None not in alvo and tuple(e.get(c) for c in outras) == alvo for e in existentes):
            return True
    return False


# campos que a comparação mostra (e que podem ser completados no principal quando estão vazios)
CAMPOS_COMPARACAO: dict[str, tuple[tuple[str, str], ...]] = {
    "empresa": (
        ("nome", "Nome"), ("documento", "CNPJ/CPF"), ("nome_fantasia", "Nome fantasia"), ("segmento", "Segmento"),
        ("porte", "Porte"), ("tamanho", "Tamanho"), ("origem", "Origem"), ("site", "Site"),
        ("email_financeiro", "E-mail financeiro"), ("telefone", "Telefone"), ("responsavel_id", "Responsável"),
        ("categoria_padrao_id", "Categoria padrão"), ("condicao_habitual", "Condição habitual"), ("cep", "CEP"),
        ("logradouro", "Logradouro"), ("numero", "Número"), ("complemento", "Complemento"), ("bairro", "Bairro"),
        ("cidade", "Cidade"), ("uf", "UF"), ("observacoes", "Observações"),
    ),
    "pessoa": (
        ("nome", "Nome"), ("empresa_id", "Empresa"), ("cargo", "Cargo"), ("email", "E-mail"),
        ("telefone", "Telefone"), ("whatsapp_nome", "Nome no WhatsApp"), ("canal_preferido", "Canal preferido"),
        ("base_legal", "Base legal (LGPD)"), ("responsavel_id", "Responsável"), ("cep", "CEP"),
        ("logradouro", "Logradouro"), ("numero", "Número"), ("complemento", "Complemento"), ("bairro", "Bairro"),
        ("cidade", "Cidade"), ("uf", "UF"), ("observacoes", "Observações"),
    ),
}
_NAO_COMPLETA = {"nome"}  # o nome do principal é o que fica (o do absorvido vai para o histórico da união)
ENDERECO = ("cep", "logradouro", "numero", "complemento", "bairro", "cidade", "uf")


def _vazio(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip()) or (isinstance(v, list | tuple | dict) and not v)


def campos_completaveis(tipo: str, principal: Mapping[str, Any], absorvido: Mapping[str, Any]) -> list[str]:
    """Campos vazios no principal e preenchidos no absorvido (o que a união pode completar)."""
    return [c for c, _ in CAMPOS_COMPARACAO[tipo]
            if c not in _NAO_COMPLETA and _vazio(principal.get(c)) and not _vazio(absorvido.get(c))]


def completar(tipo: str, principal: Mapping[str, Any], absorvido: Mapping[str, Any],
              escolhidos: Iterable[str] | None = None) -> dict[str, Any]:
    """Valores a gravar no principal. `escolhidos=None` completa todos os vazios; lista = só esses (campo que não é
    completável → RegraViolada). Endereço vai inteiro: se algum campo de endereço é escolhido e o endereço do principal
    está todo vazio, copia o endereço completo do absorvido."""
    possiveis = campos_completaveis(tipo, principal, absorvido)
    if escolhidos is None:
        alvo = possiveis
    else:
        alvo = list(dict.fromkeys(escolhidos))
        invalidos = [c for c in alvo if c not in possiveis]
        if invalidos:
            raise RegraViolada(f"Só dá para completar campos vazios do principal: {', '.join(invalidos)} não pode. "
                               "Atualize a comparação e escolha de novo.")
    valores = {c: absorvido[c] for c in alvo if c not in ENDERECO}
    if any(c in ENDERECO for c in alvo) and all(_vazio(principal.get(c)) for c in ENDERECO):
        valores.update({c: absorvido.get(c) for c in ENDERECO})
    return valores


def unir_contatos(principal: list[dict] | None, absorvido: list[dict] | None, chave: str) -> list[dict]:
    """Junta as listas de e-mails/telefones: os do principal primeiro (o principal continua principal) e os do
    absorvido que faltam, como adicionais."""
    out = [dict(x) for x in principal or []]
    vistos = {re.sub(r"\D", "", str(x.get(chave))) if chave == "numero" else str(x.get(chave) or "").lower()
              for x in out}
    for x in absorvido or []:
        v = x.get(chave)
        k = re.sub(r"\D", "", str(v)) if chave == "numero" else str(v or "").lower()
        if v and k not in vistos:
            vistos.add(k)
            out.append({**x, "principal": False if out else bool(x.get("principal", True))})
    return out


def trocar_id_na_lista(ids: list[int] | None, de: int, para: int) -> list[int]:
    """Lista de ids em JSON (ex.: participantes da atividade): troca `de` por `para` sem repetir."""
    out: list[int] = []
    for i in ids or []:
        novo = para if i == de else i
        if novo not in out:
            out.append(novo)
    return out


def resumo_uniao(movidos: Mapping[str, int], descartados: Mapping[str, int]) -> str:
    """Texto curto para a auditoria/histórico: "oportunidade.empresa_id: 2, titulo.empresa_id: 1"."""
    partes = [f"{k}: {v}" for k, v in sorted(movidos.items()) if v]
    partes += [f"{k}: {v} já no principal" for k, v in sorted(descartados.items()) if v]
    return ", ".join(partes) or "nenhum vínculo"


# ================================================================================================= dados incompletos
@dataclass(frozen=True)
class EmpresaInc:
    id: int
    nome: str
    cliente: bool = False
    documento: str | None = None
    tem_email_financeiro: bool = False  # e-mail financeiro na empresa ou contato com e-mail do tipo financeiro
    recebivel_aberto: bool = False
    obrigatorios_vazios: tuple[str, ...] = ()  # rótulos dos campos obrigatórios (Campos de dados) vazios


@dataclass(frozen=True)
class PessoaInc:
    id: int
    nome: str
    canal_preferido: str | None = None
    tem_email: bool = False
    tem_telefone: bool = False
    obrigatorios_vazios: tuple[str, ...] = ()


@dataclass(frozen=True)
class Pendencia:
    tipo: str  # empresa | pessoa
    id: int
    nome: str
    falta: str
    impacto: str
    campo: str | None = None  # campo a completar (a tela pode focar nele)


def pendencias_empresa(e: EmpresaInc) -> list[Pendencia]:
    out = []
    if e.recebivel_aberto and not e.tem_email_financeiro:
        out.append(Pendencia("empresa", e.id, e.nome, "Contato financeiro ausente",
                             "Preencher antes de preparar uma cobrança por e-mail.", "email_financeiro"))
    if e.cliente and not so_digitos(e.documento):
        out.append(Pendencia("empresa", e.id, e.nome, "CNPJ/CPF ausente",
                             "Cliente sem documento: necessário para emitir cobrança e encontrar duplicidades.",
                             "documento"))
    if e.obrigatorios_vazios:
        out.append(Pendencia("empresa", e.id, e.nome,
                             f"Campo obrigatório vazio: {', '.join(e.obrigatorios_vazios)}",
                             "Configurado como obrigatório em Campos de dados."))
    return out


def pendencias_pessoa(p: PessoaInc) -> list[Pendencia]:
    out = []
    if p.canal_preferido == "email" and not p.tem_email:
        out.append(Pendencia("pessoa", p.id, p.nome, "E-mail do contato ausente",
                             "O canal preferido é e-mail, mas o endereço não foi informado.", "email"))
    if p.canal_preferido in ("whatsapp", "ligacao") and not p.tem_telefone:
        canal = "WhatsApp" if p.canal_preferido == "whatsapp" else "ligação"
        out.append(Pendencia("pessoa", p.id, p.nome, "Telefone do contato ausente",
                             f"O canal preferido é {canal}, mas o número não foi informado.", "telefone"))
    if p.obrigatorios_vazios:
        out.append(Pendencia("pessoa", p.id, p.nome, f"Campo obrigatório vazio: {', '.join(p.obrigatorios_vazios)}",
                             "Configurado como obrigatório em Campos de dados."))
    return out


def obrigatorios_vazios(obrigatorios: Iterable[tuple[str, str, tuple[str, ...]]], valores: Mapping[str, Any]
                        ) -> tuple[str, ...]:
    """[(campo, rótulo, alternativos)] obrigatórios → rótulos dos que estão vazios (alternativo preenchido conta)."""
    return tuple(rotulo for campo, rotulo, alt in obrigatorios
                 if _vazio(valores.get(campo)) and all(_vazio(valores.get(a)) for a in alt))


# ================================================================================================= vínculos a revisar
ROTULO_REGISTRO = {"comunicacao": "A comunicação", "atividade": "A atividade"}


@dataclass(frozen=True)
class VinculoQ:
    """Registro (comunicação, atividade ou pessoa da oportunidade) e a oportunidade a que está ligado."""

    tipo: str  # comunicacao | atividade | contato_oportunidade
    id: int
    rotulo: str
    empresa_id: int | None
    empresa_nome: str | None
    oportunidade_id: int
    oportunidade_titulo: str
    oportunidade_empresa_id: int | None
    oportunidade_empresa_nome: str | None


@dataclass(frozen=True)
class Divergencia:
    tipo: str
    id: int
    titulo: str
    texto: str
    dica: str
    empresa_nome: str
    oportunidade_id: int
    oportunidade_titulo: str
    oportunidade_empresa_nome: str


def divergencias(itens: Iterable[VinculoQ]) -> list[Divergencia]:
    """Registros cuja empresa é diferente da empresa da oportunidade vinculada (os dois lados preenchidos)."""
    out = []
    vistos: set[tuple[str, int, int]] = set()
    for v in itens:
        if v.empresa_id is None or v.oportunidade_empresa_id is None or v.empresa_id == v.oportunidade_empresa_id:
            continue
        if (v.tipo, v.id, v.oportunidade_id) in vistos:
            continue
        vistos.add((v.tipo, v.id, v.oportunidade_id))
        emp, emp_opp = v.empresa_nome or "outra empresa", v.oportunidade_empresa_nome or "outra empresa"
        if v.tipo == "contato_oportunidade":
            texto = (f"{v.rotulo} é contato de **{emp}**, mas está na oportunidade “{v.oportunidade_titulo}”, "
                     f"de **{emp_opp}**.")
            dica = "Corrigir o vínculo mantém os contatos certos na negociação e no contexto da IA."
        else:
            texto = (f"{ROTULO_REGISTRO.get(v.tipo, 'O registro')} é de **{emp}**, mas está vinculada ao negócio "
                     f"de **{emp_opp}**.")
            dica = "Corrigir o vínculo organiza o histórico da empresa e o contexto da IA."
        out.append(Divergencia(v.tipo, v.id, v.rotulo, texto, dica, emp, v.oportunidade_id, v.oportunidade_titulo,
                               emp_opp))
    return out


def contar_cadastros(pendencias: Iterable[Pendencia]) -> int:
    """KPI "Dados incompletos": cadastros distintos com ao menos uma pendência."""
    return len({(p.tipo, p.id) for p in pendencias})
