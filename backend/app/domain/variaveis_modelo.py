"""Variáveis dos modelos de e-mail (contrato parte 4, §2.9). Funções puras: catálogo organizado para o painel
"Variáveis" e formatação dos valores usados pelo renderizador (`app.modules.comercial.regras.renderizar_modelo`).

Chaves:
    Geral        {{usuario.nome}} {{responsavel.nome}} {{usuario.assinatura}} {{responsavel.assinatura}}
                 {{assinatura.padrao}} (assinatura da organização — Identidade; sem ela, a do usuário)
    Oportunidade {{oportunidade.<campo padrão>}} · {{oportunidade.custom.<slug>}}
    Empresa      {{empresa.<campo padrão>}}      · {{empresa.custom.<slug>}}
    Pessoas      {{contato.<campo padrão>}}      · {{contato.custom.<slug>}}   (contato principal da oportunidade)
    Produtos     {{produto.<campo padrão>}}      · {{produto.custom.<slug>}}   (PRIMEIRO item das condições comerciais;
                 também {{produto.quantidade}}, {{produto.preco_unitario}}, {{produto.desconto}}, {{produto.total}})
Vínculos do catálogo (`empresa_id`, `contato_id`, `funil_id`) viram o NOME (`{{oportunidade.empresa}}`…).
As chaves antigas continuam valendo: {{empresa.nome}}, {{contato.nome}}, {{oportunidade.titulo}}, {{titulo.valor}},
{{titulo.vencimento}} e {{oportunidade.<slug>}} (campo personalizado sem o ".custom").
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.domain.campos_padrao import CATALOGO
from app.domain.dinheiro import formatar_brl

# objeto do catálogo → (prefixo da chave, nome do grupo)
GRUPOS = (("oportunidade", "oportunidade", "Oportunidade"), ("empresa", "empresa", "Empresa"),
          ("pessoa", "contato", "Pessoas (contatos)"), ("produto", "produto", "Produtos e serviços"))

GERAL = (
    ("usuario.nome", "Nome do usuário (quem envia)"),
    ("responsavel.nome", "Responsável da oportunidade"),
    ("usuario.assinatura", "Assinatura do usuário"),
    ("responsavel.assinatura", "Assinatura do responsável"),
    ("assinatura.padrao", "Assinatura padrão da organização (sem ela, a do usuário)"),
)

# campos da oportunidade que não estão no catálogo de Campos de dados, mas existem no formulário (parte 4)
EXTRAS = {
    "oportunidade": (("etapa", "Etapa"), ("responsavel", "Responsável"), ("interesse", "Interesse"),
                     ("valor_unico", "Valor único"), ("valor_recorrente", "Valor recorrente"),
                     ("frequencia", "Frequência"), ("valor_contrato", "Valor do contrato"),
                     ("vigencia_meses", "Vigência (meses)")),
    "produto": (("quantidade", "Quantidade (condições comerciais)"),
                ("preco_unitario", "Preço unitário (condições comerciais)"),
                ("desconto", "Desconto (condições comerciais)"), ("total", "Total do item (condições comerciais)")),
}

MOEDA = {"valor_unico", "valor_recorrente", "valor_contrato", "valor_recorrente_mensal", "preco_referencia",
         "preco_unitario", "total"}


@dataclass(frozen=True)
class CampoCustomInfo:
    objeto: str  # oportunidade | empresa | pessoa | produto
    slug: str
    nome: str


def chave_padrao(campo: str) -> str:
    """`empresa_id` → `empresa` (o valor é o nome do vínculo)."""
    return campo[:-3] if campo.endswith("_id") else campo


def catalogo(customs: list[CampoCustomInfo]) -> dict[str, Any]:
    """`{grupos: [{nome, secoes: [{nome, variaveis: [{chave, rotulo}]}]}]}` para o painel Variáveis."""
    grupos: list[dict[str, Any]] = [{"nome": "Geral", "secoes": [
        {"nome": "Usuário e assinaturas", "variaveis": [{"chave": k, "rotulo": r} for k, r in GERAL]}]}]
    for objeto, prefixo, nome in GRUPOS:
        padroes = [{"chave": f"{prefixo}.{chave_padrao(c.campo)}", "rotulo": c.nome} for c in CATALOGO[objeto]]
        padroes += [{"chave": f"{prefixo}.{k}", "rotulo": r} for k, r in EXTRAS.get(objeto, ())]
        vistos: set[str] = set()
        padroes = [v for v in padroes if not (v["chave"] in vistos or vistos.add(v["chave"]))]
        personalizados = [{"chave": f"{prefixo}.custom.{c.slug}", "rotulo": c.nome}
                          for c in customs if c.objeto == objeto]
        grupos.append({"nome": nome, "secoes": [{"nome": "Campos padrões", "variaveis": padroes},
                                                {"nome": "Campos personalizados", "variaveis": personalizados}]})
    return {"grupos": grupos}


def formatar(valor: Any, campo: str = "") -> str | None:
    """Valor pronto para o texto: dinheiro em R$, data dd/mm/aaaa, lista separada por vírgula, sim/não."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    if isinstance(valor, bool):
        return "Sim" if valor else "Não"
    if isinstance(valor, datetime):
        return valor.strftime("%d/%m/%Y")
    if isinstance(valor, date):
        return valor.strftime("%d/%m/%Y")
    if isinstance(valor, Decimal) and campo in MOEDA:
        return formatar_brl(valor)
    if isinstance(valor, Decimal):
        return f"{valor.normalize():f}".replace(".", ",")
    if isinstance(valor, list | tuple):
        itens = [str(v) for v in valor if v not in (None, "")]
        return ", ".join(itens) or None
    if isinstance(valor, dict):
        return None
    return str(valor)


def valores_objeto(prefixo: str, campos: dict[str, Any], custom: dict[str, Any] | None = None, *,
                   legado_custom: bool = False) -> dict[str, str | None]:
    """`{prefixo.campo: texto}` + `{prefixo.custom.slug: texto}` (e `{prefixo.slug}` se `legado_custom`)."""
    out = {f"{prefixo}.{chave_padrao(k)}": formatar(v, k) for k, v in campos.items()}
    for slug, v in (custom or {}).items():
        texto = formatar(v)
        out[f"{prefixo}.custom.{slug}"] = texto
        if legado_custom and f"{prefixo}.{slug}" not in out:
            out[f"{prefixo}.{slug}"] = texto
    return out


def assinatura_padrao(identidade: str | None, usuario: str | None) -> str | None:
    """{{assinatura.padrao}}: a da organização (Identidade); sem ela, a do usuário que envia."""
    return (identidade or "").strip() or (usuario or "").strip() or None
