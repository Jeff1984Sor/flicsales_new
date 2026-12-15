"""Schemas da API do Comercial (/api/comercial). Dinheiro como Decimal (sai como string no JSON); datas-de-dia `date`."""

from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.schemas import EnvioEmailIn, Schema

Texto = str | None


# ------------------------------------------------------------------------------------------------ funis e etapas
class EtapaOut(Schema):
    id: int
    funil_id: int
    nome: str
    ordem: int
    probabilidade: int
    limite_dias: int | None
    criterios: str | None
    objetivo: str | None = None  # até 200 (0009)
    descricao: str | None = None  # até 1500; aparece no detalhe da oportunidade (0009)


class FunilOut(Schema):
    id: int
    nome: str
    ativo: bool
    etapas: list[EtapaOut] = []


# objetivo/descrição: o limite (200/1500) é regra de negócio (400 com mensagem); o max_length aqui só barra abuso
TextoEtapa = str | None


class EtapaNova(BaseModel):
    """Etapa criada junto com o funil (contrato parte 3, 4.2)."""

    nome: str = Field(min_length=1, max_length=80)
    probabilidade: int | None = None  # ausente = padrão crescente até 80%
    limite_dias: int | None = None
    objetivo: TextoEtapa = Field(default=None, max_length=5000)
    descricao: TextoEtapa = Field(default=None, max_length=20000)
    criterios: Texto = None


class FunilCriar(BaseModel):
    nome: str = Field(min_length=1, max_length=120)
    etapas: list[EtapaNova | str]  # nomes (formato antigo) ou etapas completas


class FunilAtualizar(BaseModel):
    nome: str | None = Field(default=None, min_length=1, max_length=120)
    ativo: bool | None = None


class EtapaConfig(BaseModel):
    id: int | None = None
    nome: str = Field(min_length=1, max_length=80)
    probabilidade: int
    limite_dias: int | None = None
    criterios: Texto = None
    # ausentes numa etapa existente = mantêm o valor gravado
    objetivo: TextoEtapa = Field(default=None, max_length=5000)
    descricao: TextoEtapa = Field(default=None, max_length=20000)


class EtapasConfig(BaseModel):
    etapas: list[EtapaConfig]


class EscreverEtapaIn(BaseModel):
    """✧ Escrever com IA: objetivo (até 200) ou descrição (até 1500) da etapa."""

    campo: Literal["objetivo", "descricao"]
    funil_nome: str | None = Field(default=None, max_length=120)
    etapa_nome: str = Field(min_length=1, max_length=80)
    etapas_do_funil: list[str] = Field(default_factory=list, max_length=30)
    texto_atual: str | None = Field(default=None, max_length=20000)


class EscreverEtapaOut(BaseModel):
    texto: str
    origem: Literal["ia"] = "ia"


# ------------------------------------------------------------------------------------------------ oportunidades
class OportunidadeBase(BaseModel):
    contato_id: int | None = None
    valor_unico: Decimal | None = None
    valor_recorrente_mensal: Decimal | None = None
    previsao_fechamento: date | None = None
    proxima_acao: str | None = Field(default=None, max_length=300)
    proxima_acao_prazo: date | None = None
    origem: str | None = Field(default=None, max_length=100)
    necessidade: Texto = None
    decisor: str | None = Field(default=None, max_length=200)
    orcamento_concorrencia: Texto = None
    criterio_sucesso: Texto = None
    interesse: str | None = Field(default=None, max_length=40)  # baixo|medio|alto (aceita "Alto", "Médio"...)
    campos_custom: dict[str, Any] | None = None
    # parte 4: sem condições comerciais estes valores são digitados; com itens, vêm calculados (400 se mudar)
    valor_recorrente: Decimal | None = None  # por período da frequência
    frequencia: str | None = Field(default=None, max_length=10)  # diaria|semanal|mensal|semestral|anual
    valor_contrato: Decimal | None = None  # ausente = mensal equivalente × vigência (ou o valor único, sem recorrência)
    vigencia_meses: int | None = None  # 1–120 (padrão 12)


class OportunidadeCriar(OportunidadeBase):
    titulo: str = Field(min_length=1, max_length=200)
    funil_id: int
    empresa_id: int | None = None
    empresa_nome: str | None = Field(default=None, max_length=200)
    responsavel_id: int | None = None


class OportunidadeAtualizar(OportunidadeBase):
    titulo: str | None = Field(default=None, min_length=1, max_length=200)
    funil_id: int | None = None
    etapa_id: int | None = None
    empresa_id: int | None = None
    empresa_nome: str | None = Field(default=None, max_length=200)
    responsavel_id: int | None = None


class OportunidadeOut(Schema):
    id: int
    titulo: str
    funil_id: int
    funil_nome: str | None = None
    etapa_id: int | None
    etapa_nome: str | None = None
    etapa_probabilidade: int | None = None
    etapa_objetivo: str | None = None  # 0009: objetivo e descrição da etapa atual (detalhe da negociação)
    etapa_descricao: str | None = None
    resultado: str
    empresa_id: int | None
    empresa_nome: str | None = None
    contato_id: int | None
    contato_nome: str | None = None
    responsavel_id: int
    responsavel_nome: str | None = None
    valor_unico: Decimal
    valor_recorrente_mensal: Decimal
    valor_recorrente: Decimal = Decimal("0")  # parte 4: por período da `frequencia`
    frequencia: str | None = None
    vigencia_meses: int = 12
    valor_contrato: Decimal = Decimal("0")  # gravado; zerado nas antigas = calculado (condicoes.contrato_manual)
    tem_itens: bool = False  # True = valores calculados das condições comerciais (somente leitura no formulário)
    itens_qtd: int = 0  # quantidade de itens nas condições comerciais (> 0 = valores calculados)
    previsao_fechamento: date | None
    proxima_acao: str | None
    proxima_acao_prazo: date | None
    origem: str | None
    necessidade: str | None
    decisor: str | None
    orcamento_concorrencia: str | None
    criterio_sucesso: str | None
    motivo_perda: str | None
    perda_observacao: str | None = None
    concorrente: str | None
    data_retomada: date | None
    ganha_em: date | None
    perdida_em: date | None
    entrou_etapa_em: date | None
    dias_na_etapa: int = 0
    alem_do_limite: bool = False
    interesse: str | None = None  # código baixo|medio|alto (antigas: normalizado do campo personalizado)
    interesse_rotulo: str | None = None  # Baixo/Médio/Alto (antigas fora da escala: o texto do campo personalizado)
    campos_custom: dict[str, Any] = {}
    criado_em: datetime


class EventoOut(Schema):
    id: int
    quando: datetime
    tipo: str
    texto: str
    usuario_id: int | None
    usuario_nome: str | None = None


class ContextoNegociacao(BaseModel):
    texto: str
    fonte: str | None = None
    limite: str


class RecebivelOut(Schema):
    id: int
    descricao: str
    valor_original: Decimal
    saldo: Decimal
    vencimento: date
    status: str
    parcela: int | None
    parcelas_total: int | None


class OportunidadeDetalhe(OportunidadeOut):
    contexto: ContextoNegociacao
    recebiveis: list[RecebivelOut] = []  # vazio para quem não tem financeiro.titulos.ver
    recebiveis_preparados: int = 0  # quantidade (sem valores) — visível a quem vê a oportunidade
    atividades_pendentes: int = 0
    comunicacoes: int = 0
    propostas: int = 0


class MoverIn(BaseModel):
    etapa_id: int


# ------------------------------------------------------------------------------------------------ contatos da oportunidade
class ContatoOportunidadeOut(BaseModel):
    pessoa_id: int
    nome: str
    email: str | None = None
    telefone: str | None = None
    cargo: str | None = None
    papel: str | None = None
    principal: bool = False
    opt_out: bool = False


class NovaPessoaContato(BaseModel):
    nome: str = Field(min_length=1, max_length=200)
    email: str | None = Field(default=None, max_length=200)
    telefone: str | None = Field(default=None, max_length=30)
    cargo: str | None = Field(default=None, max_length=120)


class AssociarContatoIn(BaseModel):
    """Associa uma pessoa existente (`pessoa_id`) ou cadastra uma nova (`nova_pessoa`, empresa = da oportunidade)."""

    pessoa_id: int | None = None
    papel: str | None = Field(default=None, max_length=200)
    nova_pessoa: NovaPessoaContato | None = None


class GanharIn(BaseModel):
    empresa_id: int | None = None
    empresa_nome: str | None = Field(default=None, max_length=200)
    valor: Decimal
    condicao: str | int = "Parcela única"
    primeiro_vencimento: date | None = None


class GanhoOut(BaseModel):
    oportunidade: OportunidadeOut
    recebiveis: list[RecebivelOut]
    mensagem: str


class PerderIn(BaseModel):
    """`motivo` = um dos motivos de perda ativos (Governança de ajustes; sem lista cadastrada, texto livre);
    `observacao` = anotação livre (parte 4)."""

    motivo: str | None = Field(default=None, max_length=2000)
    observacao: str | None = Field(default=None, max_length=20000)
    concorrente: str | None = Field(default=None, max_length=200)
    data_retomada: date | None = None


class NotaIn(BaseModel):
    texto: str = Field(min_length=1, max_length=4000)


class AnotacaoIn(BaseModel):
    texto: str = Field(default="", max_length=20000)  # limite de negócio: 5000 (400 com mensagem)


# ------------------------------------------------------------------------------------------------ condições comerciais
class ItemCriar(BaseModel):
    """Produto do catálogo preenche descrição, preço de referência, recorrente e frequência (o que vier no corpo
    prevalece)."""

    produto_id: int | None = None
    descricao: str | None = Field(default=None, max_length=1000)
    quantidade: Decimal = Decimal("1")
    preco_unitario: Decimal | None = None
    desconto_pct: Decimal | None = Decimal("0")
    justificativa_desconto: str | None = Field(default=None, max_length=5000)
    recorrente: bool | None = None
    frequencia: str | None = Field(default=None, max_length=10)
    ordem: int | None = None


class ItemAtualizar(BaseModel):
    produto_id: int | None = None
    descricao: str | None = Field(default=None, max_length=1000)
    quantidade: Decimal | None = None
    preco_unitario: Decimal | None = None
    desconto_pct: Decimal | None = None
    justificativa_desconto: str | None = Field(default=None, max_length=5000)
    recorrente: bool | None = None
    frequencia: str | None = Field(default=None, max_length=10)
    ordem: int | None = None


class ItemOut(Schema):
    id: int
    oportunidade_id: int
    produto_id: int | None
    produto_nome: str | None = None
    descricao: str
    quantidade: Decimal
    preco_unitario: Decimal
    desconto_pct: Decimal
    justificativa_desconto: str | None
    recorrente: bool
    frequencia: str | None
    total: Decimal
    ordem: int


class CondicoesOut(BaseModel):
    oportunidade_id: int
    itens: list[ItemOut]
    valor_unico: Decimal
    valor_recorrente: Decimal
    frequencia: str | None
    valor_recorrente_mensal: Decimal
    valor_contrato: Decimal
    vigencia_meses: int
    formula: str
    bloqueado: bool  # oportunidade ganha: itens e valores não mudam
    aviso: str | None = None


# ------------------------------------------------------------------------------------------------ e-mail da oportunidade
class EmailOportunidadeIn(BaseModel):
    para_pessoa_ids: list[int] = Field(default_factory=list, max_length=50)  # só contatos da oportunidade
    cc: list[str] = Field(default_factory=list, max_length=50)
    bcc: list[str] = Field(default_factory=list, max_length=50)
    assunto: str = Field(default="", max_length=500)
    corpo: str = Field(default="", max_length=50_000)
    modelo_id: int | None = None


class ModeloRenderizadoOut(BaseModel):
    modelo_id: int
    assunto: str | None
    corpo: str
    faltando: list[str]


class OpcaoSimples(BaseModel):
    id: int
    nome: str


class OpcaoPessoa(OpcaoSimples):
    empresa_id: int | None = None


class OpcaoProduto(OpcaoSimples):
    preco_referencia: Decimal | None = None
    recorrente: bool = False
    frequencia: str | None = None


class OpcaoOportunidade(OpcaoSimples):
    empresa_id: int | None = None
    resultado: str


class OpcaoCampo(BaseModel):
    id: int
    nome: str
    slug: str
    tipo: str
    objeto: str
    opcoes: list[str] = []
    # exibir na etapa (oportunidade): aparece no funil `exibir_funil_id` quando a etapa tem ordem ≥ exibir_etapa_ordem
    exibir_funil_id: int | None = None
    exibir_etapa_id: int | None = None
    exibir_etapa_ordem: int | None = None


class OpcoesComerciais(BaseModel):
    empresas: list[OpcaoSimples]
    pessoas: list[OpcaoPessoa]
    produtos: list[OpcaoProduto]
    oportunidades: list[OpcaoOportunidade]
    funis: list[FunilOut]
    campos: list[OpcaoCampo]
    condicoes_ganho: list[str]
    interesse: list[str]
    motivos_perda: list[str] = []  # motivos de perda ativos (Governança de ajustes), na ordem configurada
    frequencias: list[dict[str, str]] = []  # [{valor: "mensal", rotulo: "Mensal"}, …]


# ------------------------------------------------------------------------------------------------ atividades
class ParticipanteOut(BaseModel):
    id: int
    nome: str
    email: str | None = None


class FusoOut(BaseModel):
    valor: str  # America/Sao_Paulo
    rotulo: str  # Brasília (UTC−3)


TipoAtividade = Literal["tarefa", "email", "ligacao", "whatsapp", "reuniao"]


class AtividadeCriar(BaseModel):
    assunto: str = Field(min_length=1, max_length=200)
    tipo: TipoAtividade
    responsavel_id: int | None = None
    empresa_id: int | None = None
    oportunidade_id: int | None = None
    prazo: date
    hora_inicio: time | None = None
    hora_fim: time | None = None
    fuso: str | None = Field(default=None, max_length=40)
    participantes: Texto = None
    participantes_ids: list[int] = Field(default_factory=list, max_length=100)  # pessoas (0009)
    canal: str | None = Field(default=None, max_length=300)
    objetivo: Texto = None
    resultado: Texto = None
    origem: Literal["manual", "ia", "automacao"] = "manual"
    # atividade preparada pelo playbook (T06 › Preparar próxima atividade)
    playbook_aplicacao_id: int | None = None
    playbook_versao_id: int | None = None
    oportunidade_carimbo: str | None = Field(default=None, max_length=64)


class AtividadeAtualizar(BaseModel):
    assunto: str | None = Field(default=None, min_length=1, max_length=200)
    tipo: TipoAtividade | None = None
    responsavel_id: int | None = None
    empresa_id: int | None = None
    oportunidade_id: int | None = None
    prazo: date | None = None
    hora_inicio: time | None = None
    hora_fim: time | None = None
    fuso: str | None = Field(default=None, max_length=40)
    participantes: Texto = None
    participantes_ids: list[int] | None = Field(default=None, max_length=100)
    canal: str | None = Field(default=None, max_length=300)
    objetivo: Texto = None
    resultado: Texto = None


class ConcluirIn(BaseModel):
    resultado: Texto = None


class AtividadeOut(Schema):
    id: int
    assunto: str
    tipo: str
    responsavel_id: int
    responsavel_nome: str | None = None
    empresa_id: int | None
    empresa_nome: str | None = None
    oportunidade_id: int | None
    oportunidade_titulo: str | None = None
    prazo: date
    hora_inicio: time | None
    hora_fim: time | None
    fuso: str
    participantes: str | None
    participantes_ids: list[int] = []
    participantes_detalhe: list[ParticipanteOut] = []
    canal: str | None
    objetivo: str | None
    resultado: str | None
    status: str
    concluida_em: datetime | None
    origem: str
    atrasada: bool = False
    # 0011: módulo, título, workflow e roteiro
    modulo: str = "comercial"
    titulo_id: int | None = None
    fluxo_execucao_id: int | None = None
    fluxo_id: int | None = None
    fluxo_nome: str | None = None
    fluxo_versao: int | None = None
    fluxo_situacao: str | None = None
    playbook_versao_id: int | None = None
    playbook_aplicacao_id: int | None = None
    playbook_id: int | None = None
    playbook_nome: str | None = None
    playbook_versao: int | None = None
    playbook_etapa_nome: str | None = None
    playbook_original: bool = False
    exige_consulta: bool = False
    consulta_situacao: Literal["pendente", "confirmada"] | None = None
    consulta_confirmada_em: datetime | None = None
    consulta_confirmada_por_nome: str | None = None
    concluida_por_id: int | None = None
    concluida_por_nome: str | None = None
    # só na criação a partir do rascunho do playbook: a próxima ação da oportunidade foi atualizada? (senão, aviso)
    proxima_acao_atualizada: bool | None = None
    aviso: str | None = None


# ------------------------------------------------------------------------------------------------ comunicações
class ComunicacaoEnvioIn(EnvioEmailIn):
    """E-mail enviado pela tela Comunicações: vira uma Comunicação canal e-mail."""

    empresa_id: int | None = None
    oportunidade_id: int | None = None


class PropostaEnvioIn(EnvioEmailIn):
    anexar_pdf: bool = True


class ComunicacaoCriar(BaseModel):
    canal: Literal["reuniao", "email", "whatsapp", "notas"]
    titulo: str | None = Field(default=None, max_length=200)
    conteudo: str = Field(min_length=1, max_length=50000)
    data: date | None = None
    empresa_id: int | None = None
    oportunidade_id: int | None = None


class AnaliseIn(BaseModel):
    analise: dict[str, Any]


class ComunicacaoOut(Schema):
    id: int
    canal: str
    titulo: str | None
    conteudo: str
    data: date | None
    empresa_id: int | None
    empresa_nome: str | None = None
    oportunidade_id: int | None
    oportunidade_titulo: str | None = None
    analise: dict[str, Any] | None
    analisada_em: datetime | None
    criado_em: datetime


class RascunhoOut(BaseModel):
    rascunho: str
    aviso: str


# ------------------------------------------------------------------------------------------------ propostas
StatusProposta = Literal["rascunho", "em_aprovacao", "aprovada_internamente", "enviada", "aceita", "recusada"]


class PropostaCriar(BaseModel):
    titulo: str = Field(min_length=1, max_length=200)
    oportunidade_id: int
    empresa_id: int | None = None
    versao: int | None = Field(default=None, ge=1)
    escopo: str = Field(min_length=1)
    produto_id: int | None = None
    quantidade: Decimal
    preco_unitario: Decimal
    desconto_pct: Decimal | None = Decimal("0")
    mensalidade_adicional: Decimal | None = Decimal("0")
    validade: date
    condicao: str = Field(min_length=1, max_length=40)
    responsavel_id: int | None = None
    status: StatusProposta = "rascunho"
    justificativa_desconto: Texto = None


class PropostaAtualizar(BaseModel):
    titulo: str | None = Field(default=None, min_length=1, max_length=200)
    escopo: str | None = Field(default=None, min_length=1)
    produto_id: int | None = None
    quantidade: Decimal | None = None
    preco_unitario: Decimal | None = None
    desconto_pct: Decimal | None = None
    mensalidade_adicional: Decimal | None = None
    validade: date | None = None
    condicao: str | None = Field(default=None, min_length=1, max_length=40)
    responsavel_id: int | None = None
    status: StatusProposta | None = None
    justificativa_desconto: Texto = None
    modelo_proposta_id: int | None = None


class PropostaOut(Schema):
    id: int
    titulo: str
    oportunidade_id: int
    oportunidade_titulo: str | None = None
    empresa_id: int
    empresa_nome: str | None = None
    versao: int
    escopo: str
    produto_id: int | None
    produto_nome: str | None = None
    quantidade: Decimal
    preco_unitario: Decimal
    desconto_pct: Decimal
    mensalidade_adicional: Decimal
    validade: date
    condicao: str
    responsavel_id: int
    responsavel_nome: str | None = None
    status: str
    justificativa_desconto: str | None
    total: Decimal
    criado_em: datetime
    modelo_proposta_id: int | None = None
    # só na proposta automática: por que a IA não redigiu o escopo (desligada/indisponível); null = sem aviso
    aviso: str | None = None
    # parte 4: proposta gerada das condições comerciais (cópia dos itens); vazia nas demais
    itens: list[dict[str, Any]] = []


class PropostaAutomaticaIn(BaseModel):
    modelo_proposta_id: int | None = None
    produto_id: int | None = None
    usar_ia: bool = False


# ------------------------------------------------------------------------------------------------ modelos de proposta
class ModeloPropostaOut(Schema):
    id: int
    nome: str
    padrao: bool
    introducao: str | None
    termos: str | None
    rodape: str | None
    validade_dias: int
    condicao_padrao: str | None
    ativo: bool
    variaveis: list[str] = []


class ModeloPropostaCriar(BaseModel):
    nome: str = Field(min_length=1, max_length=150)
    padrao: bool = False
    introducao: str | None = Field(default=None, max_length=20000)
    termos: str | None = Field(default=None, max_length=20000)
    rodape: str | None = Field(default=None, max_length=5000)
    validade_dias: int = 15
    condicao_padrao: str | None = Field(default=None, max_length=40)
    ativo: bool = True


class ModeloPropostaAtualizar(BaseModel):
    nome: str | None = Field(default=None, min_length=1, max_length=150)
    padrao: bool | None = None
    introducao: str | None = Field(default=None, max_length=20000)
    termos: str | None = Field(default=None, max_length=20000)
    rodape: str | None = Field(default=None, max_length=5000)
    validade_dias: int | None = None
    condicao_padrao: str | None = Field(default=None, max_length=40)
    ativo: bool | None = None


# ------------------------------------------------------------------------------------------------ metas e forecast
IndicadorMeta = Literal["receita_unica_ganha", "mrr_novo", "vendas_ganhas", "atividades_concluidas", "taxa_conversao"]
UnidadeMeta = Literal["moeda", "numero", "percentual"]


class MetaCriar(BaseModel):
    nome: str = Field(min_length=1, max_length=150)
    responsavel_tipo: Literal["pessoa", "equipe"] = "pessoa"
    responsavel_id: int | None = None
    equipe_id: int | None = None  # 0009: equipe cadastrada (obrigatória quando responsavel_tipo = equipe)
    equipe: str | None = Field(default=None, max_length=120)  # legado: só metas antigas
    inicio: date
    fim: date
    indicador: IndicadorMeta
    alvo: Decimal
    unidade: UnidadeMeta | None = None  # ausente = a do indicador (taxa_conversao = percentual)
    funil_id: int | None = None


class MetaAtualizar(BaseModel):
    nome: str | None = Field(default=None, min_length=1, max_length=150)
    responsavel_tipo: Literal["pessoa", "equipe"] | None = None
    responsavel_id: int | None = None
    equipe_id: int | None = None
    equipe: str | None = Field(default=None, max_length=120)
    inicio: date | None = None
    fim: date | None = None
    indicador: IndicadorMeta | None = None
    alvo: Decimal | None = None
    unidade: UnidadeMeta | None = None
    funil_id: int | None = None


class MetaOut(Schema):
    id: int
    nome: str
    responsavel_tipo: str
    responsavel_id: int | None
    responsavel_nome: str | None = None
    equipe_id: int | None = None
    equipe_nome: str | None = None  # nome da equipe cadastrada (ou o texto legado)
    equipe: str | None
    inicio: date
    fim: date
    indicador: str
    alvo: Decimal
    funil_id: int | None
    funil_nome: str | None = None
    realizado: Decimal = Decimal("0")
    percentual: Decimal | None = None
    formula: str = ""
    unidade: str = "moeda"
    oportunidades_qtd: int = 0  # quantas oportunidades compuseram o realizado
    empresas_qtd: int = 0  # quantas empresas (distintas) dessas oportunidades


class ComposicaoOportunidade(BaseModel):
    id: int
    titulo: str
    empresa_id: int | None
    empresa_nome: str | None
    responsavel_nome: str | None
    resultado: str
    valor_unico: Decimal
    valor_recorrente_mensal: Decimal
    valor: Decimal | None  # o que entrou no realizado: valor único (receita), recorrente mensal (MRR); senão null
    data: date | None  # ganha_em / perdida_em


class ComposicaoMetaOut(BaseModel):
    oportunidades: list[ComposicaoOportunidade] = []
    empresas: list[OpcaoSimples] = []


class MetaDetalhe(MetaOut):
    oportunidades: list[ComposicaoOportunidade] = []
    empresas: list[OpcaoSimples] = []


class ForecastOportunidade(BaseModel):
    id: int
    titulo: str
    empresa_id: int | None
    empresa_nome: str | None
    previsao_fechamento: date | None
    valor_recorrente: Decimal
    frequencia: str | None
    valor_recorrente_mensal: Decimal
    valor_contrato: Decimal
    responsavel_id: int
    responsavel_nome: str | None
    etapa_nome: str | None


class ForecastOut(BaseModel):
    pipeline_aberto: Decimal
    ponderado: Decimal
    mrr_potencial: Decimal
    sem_previsao: int
    abertas: int
    por_etapa: list[dict[str, Any]]
    formulas: dict[str, str]
    limite: str
    oportunidades: list[ForecastOportunidade] = []  # parte 4: abertas, por previsão de fechamento (sem data no fim)


# ------------------------------------------------------------------------------------------------ desempenho
class IndicadorCalculado(BaseModel):
    valor: Decimal | None
    detalhe: str
    formula: str


class VendedorDesempenho(BaseModel):
    usuario_id: int
    nome: str
    ganhas: int
    perdidas: int
    encerradas: int
    conversao: Decimal | None
    receita: Decimal
    sem_proxima_acao: int


class DesempenhoOut(BaseModel):
    inicio: date
    fim: date
    equipe_id: int | None = None  # filtros aplicados (parte 4)
    responsavel_id: int | None = None
    encerradas: int
    conversao: IndicadorCalculado
    receita_ganha: IndicadorCalculado
    ticket_medio: IndicadorCalculado
    ciclo_mediano: IndicadorCalculado
    vendedores: list[VendedorDesempenho]
    limites: list[str]


class MembroOut(BaseModel):
    id: int
    nome: str


class EquipeFiltro(BaseModel):
    id: int
    nome: str
    gestor_id: int | None
    gestor_nome: str | None
    membros: list[MembroOut]


class DesempenhoFiltrosOut(BaseModel):
    """Filtros de Desempenho: `todas` = vê todas as equipes (admin ou ver_todas_equipes); senão só ele e as equipes
    que gere. `equipe_padrao_id` = a única equipe que ele gere (já vem selecionada)."""

    todas: bool
    equipes: list[EquipeFiltro]
    responsaveis: list[MembroOut]
    equipe_padrao_id: int | None


class EvidenciasOut(BaseModel):
    usuario_id: int
    nome: str
    inicio: date
    fim: date
    ganhas: list[OportunidadeOut]
    perdidas: list[OportunidadeOut]
    sem_proxima_acao: list[OportunidadeOut]
    alem_do_limite: list[OportunidadeOut]
    atividades_atrasadas: list[AtividadeOut]
    gargalo: str
    acao_sugerida: str
    limites: list[str]


# ------------------------------------------------------------------------------------------------ dashboards e indicadores
class IndicadorConfigCriar(BaseModel):
    nome: str = Field(min_length=1, max_length=150)
    objeto: Literal["oportunidade"] = "oportunidade"
    metrica: Literal["soma_valor_unico", "quantidade"]
    filtro_campo_id: int | None = None
    filtro_valor: str | None = Field(default=None, max_length=200)


class IndicadorConfigAtualizar(BaseModel):
    nome: str | None = Field(default=None, min_length=1, max_length=150)
    metrica: Literal["soma_valor_unico", "quantidade"] | None = None
    filtro_campo_id: int | None = None
    filtro_valor: str | None = Field(default=None, max_length=200)
    ativo: bool | None = None


class PreviaIndicador(BaseModel):
    valor: Decimal
    quantidade: int
    descricao: str
    formula: str


class IndicadorConfigOut(Schema):
    id: int
    nome: str
    objeto: str
    metrica: str
    filtro_campo_id: int | None
    filtro_campo_nome: str | None = None
    filtro_valor: str | None
    ativo: bool
    resultado: PreviaIndicador | None = None


class DashboardOut(BaseModel):
    pipeline_alto_interesse: Decimal
    oportunidades: int
    recebiveis: int
    proximas_acoes: int
    funil_id: int | None
    pipeline_por_etapa: list[dict[str, Any]]
    indicadores: list[IndicadorConfigOut]


# ------------------------------------------------------------------------------------------------ playbooks e modelos
class ItemRoteiro(BaseModel):
    """Pergunta ou critério do roteiro. `id` estável entre versões (ausente = item novo; o servidor numera)."""

    id: str | None = Field(default=None, max_length=20)
    texto: str = Field(max_length=2000)


class PlaybookCriar(BaseModel):
    """Seção 05. Listas `perguntas`/`criterios` (preferidas) ou o formato antigo em texto (uma linha por item:
    `perguntas_discovery`/`criterios_avanco`). `proxima_acao` (ou `proxima_acao_padrao`). Responsável ausente = autor."""

    nome: str = Field(min_length=1, max_length=150)
    funil_id: int | None = None
    etapa_id: int | None = None
    objetivo: str = Field(min_length=1)
    perguntas: list[ItemRoteiro | str] | None = Field(default=None, max_length=50)
    criterios: list[ItemRoteiro | str] | None = Field(default=None, max_length=50)
    perguntas_discovery: Texto = None
    criterios_avanco: Texto = None
    objecoes: Texto = None
    proxima_acao: Texto = None
    proxima_acao_padrao: Texto = None
    responsavel_id: int | None = None
    ativo: bool = True


class PlaybookAtualizar(BaseModel):
    nome: str | None = Field(default=None, min_length=1, max_length=150)
    funil_id: int | None = None
    etapa_id: int | None = None
    objetivo: str | None = Field(default=None, min_length=1)
    perguntas: list[ItemRoteiro | str] | None = Field(default=None, max_length=50)
    criterios: list[ItemRoteiro | str] | None = Field(default=None, max_length=50)
    perguntas_discovery: Texto = None
    criterios_avanco: Texto = None
    objecoes: Texto = None
    proxima_acao: Texto = None
    proxima_acao_padrao: Texto = None
    responsavel_id: int | None = None
    ativo: bool | None = None


class UsoPlaybookOut(BaseModel):
    oportunidades_na_etapa: int = 0  # abertas no funil + etapa do roteiro
    aplicacoes: int = 0  # aplicações em oportunidades (todas as versões)
    tarefas: int = 0  # tarefas que receberam este roteiro (todas as versões)
    tarefas_pendentes: int = 0


class PlaybookOut(Schema):
    id: int
    nome: str
    funil_id: int | None
    funil_nome: str | None = None
    etapa_id: int | None
    etapa_nome: str | None = None
    objetivo: str
    perguntas: list[ItemRoteiro] = []
    criterios: list[ItemRoteiro] = []
    objecoes: str | None
    proxima_acao: str | None = None
    responsavel_id: int | None
    responsavel_nome: str | None = None
    ativo: bool
    situacao: Literal["ativo", "pausado"] = "ativo"
    versao: int = 1
    versao_atual_id: int | None = None
    versao_autor_id: int | None = None
    versao_autor_nome: str | None = None
    versao_criada_em: datetime | None = None
    uso: UsoPlaybookOut = UsoPlaybookOut()
    # formato antigo (uma linha por item), mantido para quem já usa a rota
    perguntas_discovery: str | None
    criterios_avanco: str
    proxima_acao_padrao: str | None


class PlaybookVersaoOut(Schema):
    id: int
    playbook_id: int
    versao: int
    nome: str
    funil_id: int | None
    funil_nome: str | None = None
    etapa_id: int | None
    etapa_nome: str | None = None
    objetivo: str
    perguntas: list[ItemRoteiro] = []
    criterios: list[ItemRoteiro] = []
    objecoes: str | None
    proxima_acao: str | None
    responsavel_id: int | None
    autor_id: int | None
    autor_nome: str | None = None
    criado_em: datetime
    atual: bool = False


# ------------------------------------------------------------------------------------------------ roteiro na oportunidade
class ConsultaOut(BaseModel):
    situacao: Literal["pendente", "confirmada"]
    confirmada_em: datetime | None = None
    confirmada_por_id: int | None = None
    confirmada_por_nome: str | None = None
    origem: str | None = None


class CriteriosContagemOut(BaseModel):
    feitos: int
    total: int


class RoteiroResumoOut(BaseModel):
    playbook_id: int
    nome: str
    versao: int
    versao_id: int
    funil_id: int | None
    funil_nome: str | None = None
    etapa_id: int | None
    etapa_nome: str | None = None
    objetivo: str
    situacao: Literal["ativo", "pausado"]
    versao_atual: int | None = None  # versão atual do catálogo
    original: bool = False  # orientação original da tarefa (o catálogo mudou de versão ou pausou)


class WorkflowVinculoOut(BaseModel):
    execucao_id: int
    fluxo_id: int
    fluxo_nome: str | None = None
    versao: int | None = None
    situacao: str


class TarefaVinculoOut(BaseModel):
    id: int
    assunto: str
    tipo: str
    responsavel_id: int
    responsavel_nome: str | None = None
    prazo: date
    status: str
    exige_consulta: bool = False
    fluxo_execucao_id: int | None = None


class PessoaRefOut(BaseModel):
    id: int
    nome: str


class PlaybookEtapaOut(BaseModel):
    """Card "Playbook da etapa" (T05). Abrir NÃO cria nada. `situacao`: com_roteiro | sem_roteiro."""

    oportunidade_id: int
    encerrada: bool
    funil_id: int | None
    funil_nome: str | None = None
    etapa_id: int | None
    etapa_nome: str | None = None
    situacao: Literal["com_roteiro", "sem_roteiro"]
    playbook: RoteiroResumoOut | None = None
    aplicacao_id: int | None = None  # None = consulta ainda não iniciada (POST …/playbook-aplicacoes/contexto cria)
    consulta: ConsultaOut
    criterios: CriteriosContagemOut
    workflow: WorkflowVinculoOut | None = None
    tarefa: TarefaVinculoOut | None = None
    pode_criar_roteiro: bool = False
    mantenedores: list[PessoaRefOut] = []
    historico_qtd: int = 0


class HistoricoRoteiroOut(BaseModel):
    aplicacao_id: int
    playbook_id: int
    playbook_nome: str
    versao: int
    funil_nome: str | None = None
    etapa_id: int | None
    etapa_nome: str | None = None
    entrou_em: datetime | None = None
    etapa_atual: bool = False  # é o contexto da entrada atual
    consulta: ConsultaOut
    criterios: CriteriosContagemOut
    respostas_qtd: int = 0
    tarefas: list[TarefaVinculoOut] = []
    atualizado_em: datetime


class RoteiroCompletoOut(RoteiroResumoOut):
    perguntas: list[ItemRoteiro] = []
    criterios: list[ItemRoteiro] = []
    objecoes: str | None = None
    proxima_acao: str | None = None


class AplicacaoOut(BaseModel):
    """T06 — mesma experiência pela oportunidade, pela tarefa ou pela execução do fluxo."""

    id: int
    revisao: int
    oportunidade_id: int
    oportunidade_titulo: str
    oportunidade_aberta: bool
    empresa_id: int | None = None
    empresa_nome: str | None = None
    funil_id: int | None = None
    funil_nome: str | None = None
    etapa_id: int | None = None  # etapa da APLICAÇÃO (da entrada)
    etapa_nome: str | None = None
    etapa_atual_nome: str | None = None  # etapa em que a oportunidade está agora
    etapa_atual: bool  # a aplicação é da entrada atual da oportunidade
    aviso_etapa: str | None = None
    entrada_id: int | None = None
    entrou_em: datetime | None = None
    responsavel_id: int | None = None  # responsável pela atividade (tarefa vinculada) ou do negócio
    responsavel_nome: str | None = None
    playbook: RoteiroCompletoOut
    aviso_original: str | None = None
    respostas: dict[str, str] = {}
    criterios_marcados: list[str] = []
    observacoes: str | None = None
    criterios_contagem: CriteriosContagemOut
    consulta: ConsultaOut
    tarefas: list[TarefaVinculoOut] = []
    atualizado_em: datetime


class AplicacaoContextoIn(BaseModel):
    """Obter-ou-criar: pela tarefa (`atividade_id`) → a aplicação da tarefa (versão original); pela oportunidade →
    entrada atual + versão ativa."""

    oportunidade_id: int | None = None
    atividade_id: int | None = None


class AplicacaoSalvarIn(BaseModel):
    respostas: dict[str, str | None] | None = None
    criterios_marcados: list[str] | None = Field(default=None, max_length=100)
    observacoes: Texto = None
    revisao: int


class AplicacaoConfirmarIn(BaseModel):
    """Confirma a consulta (salva junto o preenchimento enviado, se houver). NÃO marca critérios."""

    origem: Literal["oportunidade", "tarefa", "fluxo"]
    revisao: int
    respostas: dict[str, str | None] | None = None
    criterios_marcados: list[str] | None = Field(default=None, max_length=100)
    observacoes: Texto = None


class ProximaAtividadeOut(BaseModel):
    """Rascunho da próxima atividade (NADA é salvo). Envie de volta em POST /comercial/atividades com
    `playbook_aplicacao_id`, `playbook_versao_id` e `oportunidade_carimbo`."""

    assunto: str
    tipo: str = "reuniao"
    responsavel_id: int | None
    responsavel_nome: str | None = None
    empresa_id: int | None
    empresa_nome: str | None = None
    oportunidade_id: int
    oportunidade_titulo: str
    objetivo: str | None
    prazo: date
    hora_inicio: time | None = None
    hora_fim: time | None = None
    fuso: str = "America/Sao_Paulo"
    participantes_ids: list[int] = []
    playbook_aplicacao_id: int
    playbook_versao_id: int
    oportunidade_carimbo: str
    etapa_atual: bool
    aviso: str | None = None


class ModeloCriar(BaseModel):
    nome: str = Field(min_length=1, max_length=150)
    canal: Literal["email", "whatsapp", "ligacao", "reuniao"]
    finalidade: Literal["prospeccao", "follow_up", "proposta", "cobranca", "renovacao"]
    assunto: str | None = Field(default=None, max_length=200)
    conteudo: str = Field(min_length=1)
    status: Literal["rascunho", "revisado"] | None = None  # parte 4: aceito e ignorado (todos ficam "revisado")
    classificacao: Literal["comercial", "financeiro", "geral"] = "comercial"


class ModeloAtualizar(BaseModel):
    nome: str | None = Field(default=None, min_length=1, max_length=150)
    canal: Literal["email", "whatsapp", "ligacao", "reuniao"] | None = None
    finalidade: Literal["prospeccao", "follow_up", "proposta", "cobranca", "renovacao"] | None = None
    assunto: str | None = Field(default=None, max_length=200)
    conteudo: str | None = Field(default=None, min_length=1)
    status: Literal["rascunho", "revisado"] | None = None
    classificacao: Literal["comercial", "financeiro", "geral"] | None = None
    ativo: bool | None = None


class ModeloOut(Schema):
    id: int
    nome: str
    canal: str
    finalidade: str
    classificacao: str = "comercial"
    assunto: str | None
    conteudo: str
    status: str
    ativo: bool
    variaveis: list[str] = []


class VariavelOut(BaseModel):
    chave: str
    rotulo: str


class SecaoVariaveis(BaseModel):
    nome: str
    variaveis: list[VariavelOut]


class GrupoVariaveis(BaseModel):
    nome: str
    secoes: list[SecaoVariaveis]


class VariaveisOut(BaseModel):
    grupos: list[GrupoVariaveis]
    observacoes: list[str] = []


class PreviaModeloIn(BaseModel):
    oportunidade_id: int | None = None


class PreviaModeloOut(BaseModel):
    assunto: str | None
    conteudo: str
    faltando: list[str]
    aviso: str


# ------------------------------------------------------------------------------------------------ hoje
class HojeOut(BaseModel):
    nome: str
    hoje: date
    pipeline_aberto: Decimal
    oportunidades_ativas: int
    em_negociacao: Decimal
    em_negociacao_qtd: int
    em_negociacao_etapa: str | None
    tarefas_do_dia: int  # = atividades pendentes para hoje ou em atraso
    atividades_pendentes: int = 0  # parte 4: o mesmo número (pendentes para hoje ou em atraso)
    recebiveis_vinculados: int
    # parte 4 (img 16)
    proximas_vendas: Decimal = Decimal("0")
    proximas_vendas_qtd: int = 0
    proximas_vendas_mes: str = ""  # "Novembro"
    forecast: list[dict[str, Any]] = []  # [{mes, mes_nome, ano, realizado, previsao, oportunidades[], oportunidades_resumo}]
    formulas: dict[str, str] = {}
    atencao: list[AtividadeOut]
    agenda: list[AtividadeOut]
    agenda_conectada: bool
    saude_funil: list[dict[str, Any]]
    funil_nome: str | None
    leitura: dict[str, Any]
    ia_ligada: bool


class UsuarioOpcaoOut(BaseModel):
    id: int
    nome: str
    login: str | None = None


class ResponsaveisAtividadesOut(BaseModel):
    """Filtro Responsável das Atividades: `todos` = pode escolher "Todos" (vê atividades de outros)."""

    todos: bool
    usuarios: list[UsuarioOpcaoOut]


class PreviaIndicadorIn(BaseModel):
    metrica: Literal["soma_valor_unico", "quantidade"]
    filtro_campo_id: int | None = None
    filtro_valor: str | None = Field(default=None, max_length=200)
