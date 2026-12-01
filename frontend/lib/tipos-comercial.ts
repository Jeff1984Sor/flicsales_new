// Tipos da API do Comercial (/api/comercial) — espelham backend/app/modules/comercial/schemas.py.
// Dinheiro chega como string decimal ("24000.00"); datas-de-dia como "AAAA-MM-DD"; horas como "HH:MM:SS".

export type Decimal = string;

/** Frequência dos valores recorrentes (o mesmo vocabulário dos produtos e serviços). */
export type Frequencia = "diaria" | "semanal" | "mensal" | "semestral" | "anual";

/** `meses` = quantos meses tem um período (para o equivalente mensal: valor ÷ meses). */
export const FREQUENCIAS_OP: { valor: Frequencia; rotulo: string; meses: number }[] = [
  { valor: "diaria", rotulo: "Diária", meses: 1 / 30 },
  { valor: "semanal", rotulo: "Semanal", meses: 12 / 52 },
  { valor: "mensal", rotulo: "Mensal", meses: 1 },
  { valor: "semestral", rotulo: "Semestral", meses: 6 },
  { valor: "anual", rotulo: "Anual", meses: 12 },
];

export const rotuloFrequencia = (f: string | null | undefined) => FREQUENCIAS_OP.find((x) => x.valor === f)?.rotulo ?? "—";

export type Interesse = "baixo" | "medio" | "alto";

export const INTERESSES: { valor: Interesse; rotulo: string }[] = [
  { valor: "baixo", rotulo: "Baixo" },
  { valor: "medio", rotulo: "Médio" },
  { valor: "alto", rotulo: "Alto" },
];

/** Aceita o valor novo ("medio") e o antigo ("Médio", do campo personalizado). */
export function interesseDe(v: string | null | undefined): Interesse | null {
  const k = (v ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
  return k === "baixo" || k === "medio" || k === "alto" ? k : null;
}

export const rotuloInteresse = (v: string | null | undefined) => INTERESSES.find((i) => i.valor === interesseDe(v))?.rotulo ?? "—";

export interface Etapa {
  id: number;
  funil_id: number;
  nome: string;
  ordem: number;
  probabilidade: number;
  limite_dias: number | null;
  criterios: string | null;
  /** Objetivo da etapa (até 200). */
  objetivo?: string | null;
  /** Descrição da etapa (até 1500), visível no detalhe da negociação. */
  descricao?: string | null;
}

/** Etapa enviada ao criar funil (POST /comercial/funis) ou configurar etapas (PUT /funis/{id}/etapas). */
export interface EtapaEntrada {
  id?: number | null;
  nome: string;
  probabilidade: number;
  limite_dias: number | null;
  objetivo: string | null;
  descricao: string | null;
  criterios: string | null;
}

export const LIMITE_OBJETIVO_ETAPA = 200;
export const LIMITE_DESCRICAO_ETAPA = 1500;

/** POST /comercial/funis/etapas/escrever */
export interface EscreverEtapaIn {
  campo: "objetivo" | "descricao";
  funil_nome?: string | null;
  etapa_nome: string;
  etapas_do_funil?: string[];
  texto_atual?: string | null;
}

export interface EscreverEtapaOut {
  texto: string;
  origem: "ia";
}

export interface Funil {
  id: number;
  nome: string;
  ativo: boolean;
  etapas: Etapa[];
}

export type Resultado = "aberta" | "ganha" | "perdida";

export interface Oportunidade {
  id: number;
  titulo: string;
  funil_id: number;
  funil_nome: string | null;
  etapa_id: number | null;
  etapa_nome: string | null;
  etapa_probabilidade: number | null;
  resultado: Resultado;
  empresa_id: number | null;
  empresa_nome: string | null;
  contato_id: number | null;
  contato_nome: string | null;
  responsavel_id: number;
  responsavel_nome: string | null;
  valor_unico: Decimal;
  valor_recorrente_mensal: Decimal;
  previsao_fechamento: string | null;
  proxima_acao: string | null;
  proxima_acao_prazo: string | null;
  origem: string | null;
  necessidade: string | null;
  decisor: string | null;
  orcamento_concorrencia: string | null;
  criterio_sucesso: string | null;
  motivo_perda: string | null;
  concorrente: string | null;
  data_retomada: string | null;
  ganha_em: string | null;
  perdida_em: string | null;
  entrou_etapa_em: string | null;
  dias_na_etapa: number;
  alem_do_limite: boolean;
  interesse: string | null;
  campos_custom: Record<string, unknown>;
  criado_em: string;
  /** Valor recorrente por período da `frequencia` (calculado das condições comerciais quando há itens). */
  valor_recorrente?: Decimal;
  frequencia?: Frequencia | null;
  /** Meses de vigência usados no valor do contrato (1–120, padrão 12). */
  vigencia_meses?: number;
  /** valor único + recorrente mensal × vigência. */
  valor_contrato?: Decimal;
  perda_observacao?: string | null;
  /** true = valores calculados das condições comerciais (somente leitura no formulário). */
  tem_itens?: boolean;
  itens_qtd?: number;
  /** `interesse` traz o código (baixo|medio|alto); este, o rótulo (Baixo/Médio/Alto). */
  interesse_rotulo?: string | null;
  /** Objetivo e descrição da etapa atual (configurados no funil). */
  etapa_objetivo?: string | null;
  etapa_descricao?: string | null;
}

/** GET /comercial/oportunidades/{id}/contatos */
export interface ContatoOportunidade {
  pessoa_id: number;
  nome: string;
  email: string | null;
  telefone: string | null;
  cargo: string | null;
  papel: string | null;
  principal: boolean;
  opt_out: boolean;
}

/** POST /comercial/oportunidades/{id}/contatos — associa uma pessoa existente OU cadastra uma nova. */
export interface ContatoOportunidadeIn {
  pessoa_id?: number | null;
  papel?: string | null;
  nova_pessoa?: { nome: string; email: string | null; telefone: string | null; cargo: string | null } | null;
}

export interface Recebivel {
  id: number;
  descricao: string;
  valor_original: Decimal;
  saldo: Decimal;
  vencimento: string;
  status: string;
  parcela: number | null;
  parcelas_total: number | null;
}

export interface OportunidadeDetalhe extends Oportunidade {
  contexto: { texto: string; fonte: string | null; limite: string };
  /** Vazio para quem não tem financeiro.titulos.ver (aí só vem a quantidade em recebiveis_preparados). */
  recebiveis: Recebivel[];
  recebiveis_preparados: number;
  atividades_pendentes: number;
  comunicacoes: number;
  propostas: number;
}

/** Condições comerciais: item (produto ou serviço) da oportunidade. total = qtd × unitário × (1 − desc). */
export interface OportunidadeItem {
  id: number;
  oportunidade_id: number;
  produto_id: number | null;
  produto_nome?: string | null;
  descricao: string;
  quantidade: Decimal;
  preco_unitario: Decimal;
  desconto_pct: Decimal;
  justificativa_desconto: string | null;
  recorrente: boolean;
  frequencia: Frequencia | null;
  total: Decimal;
  ordem: number;
}

/** GET /comercial/oportunidades/{id}/condicoes — itens + totais recalculados, com a fórmula. */
export interface CondicoesComerciaisOut {
  oportunidade_id: number;
  itens: OportunidadeItem[];
  valor_unico: Decimal;
  valor_recorrente: Decimal;
  frequencia: Frequencia | null;
  valor_recorrente_mensal: Decimal;
  valor_contrato: Decimal;
  vigencia_meses: number;
  formula: string;
  /** oportunidade ganha: itens e valores não mudam */
  bloqueado: boolean;
  aviso?: string | null;
}

export interface OportunidadeItemEntrada {
  produto_id?: number | null;
  descricao?: string;
  quantidade?: string;
  preco_unitario?: string;
  desconto_pct?: string;
  justificativa_desconto?: string | null;
  recorrente?: boolean;
  frequencia?: Frequencia | null;
}

export type TipoEvento =
  | "criada"
  | "etapa"
  | "ganha"
  | "perdida"
  | "reaberta"
  | "proxima_acao"
  | "proposta"
  | "reuniao"
  | "nota"
  | "anotacao"
  | "responsavel"
  | "atividade"
  | "atividade_concluida"
  | "item"
  | "email";

export interface Evento {
  id: number;
  quando: string;
  tipo: string;
  texto: string;
  usuario_id: number | null;
  usuario_nome: string | null;
}

export interface GanhoOut {
  oportunidade: Oportunidade;
  recebiveis: Recebivel[];
  mensagem: string;
}

/** Corpo de criar/editar oportunidade. `empresa_nome` cria a empresa (prospect) se ainda não existir. */
export interface OportunidadeEntrada {
  titulo?: string;
  funil_id?: number;
  etapa_id?: number | null;
  empresa_id?: number | null;
  empresa_nome?: string | null;
  responsavel_id?: number | null;
  contato_id?: number | null;
  valor_unico?: string | null;
  valor_recorrente_mensal?: string | null;
  previsao_fechamento?: string | null;
  proxima_acao?: string | null;
  proxima_acao_prazo?: string | null;
  origem?: string | null;
  necessidade?: string | null;
  decisor?: string | null;
  orcamento_concorrencia?: string | null;
  criterio_sucesso?: string | null;
  interesse?: string | null;
  valor_recorrente?: string | null;
  frequencia?: Frequencia | null;
  valor_contrato?: string | null;
  vigencia_meses?: number;
}

/** POST /comercial/oportunidades/{id}/perder (modal "Motivo de perda"). */
export interface PerderEntrada {
  motivo: string;
  observacao: string | null;
}

/** POST /comercial/oportunidades/{id}/enviar-email — "Criar e-mail" no card da oportunidade. */
export interface EmailOportunidadeIn {
  para_pessoa_ids: number[];
  cc: string[];
  bcc: string[];
  assunto: string;
  corpo: string;
  modelo_id: number | null;
}

/** GET /comercial/atividades/responsaveis — quem o usuário pode filtrar (todos = pode escolher "Todos"). */
export interface ResponsaveisAtividades {
  todos: boolean;
  usuarios: { id: number; nome: string }[];
}

export interface Opcao {
  id: number;
  nome: string;
}

export interface CampoOpcao {
  id: number;
  nome: string;
  slug: string;
  tipo: string;
  objeto: string;
  opcoes: string[];
}

export interface OpcoesComerciais {
  empresas: Opcao[];
  pessoas: (Opcao & { empresa_id: number | null })[];
  produtos: (Opcao & { preco_referencia: Decimal | null; recorrente: boolean; frequencia?: Frequencia | null })[];
  oportunidades: (Opcao & { empresa_id: number | null; resultado: Resultado })[];
  funis: Funil[];
  campos: CampoOpcao[];
  condicoes_ganho: string[];
  interesse: string[];
}

export interface UsuarioOpcao {
  id: number;
  nome: string;
  login: string | null;
}

// ---------------------------------------------------------------------------------------------- atividades
export type TipoAtividade = "tarefa" | "email" | "ligacao" | "whatsapp" | "reuniao";

export const TIPOS_ATIVIDADE: { valor: TipoAtividade; rotulo: string }[] = [
  { valor: "tarefa", rotulo: "Tarefa" },
  { valor: "email", rotulo: "E-mail" },
  { valor: "ligacao", rotulo: "Ligação" },
  { valor: "whatsapp", rotulo: "WhatsApp" },
  { valor: "reuniao", rotulo: "Reunião" },
];

export const rotuloTipoAtividade = (t: string) => TIPOS_ATIVIDADE.find((x) => x.valor === t)?.rotulo ?? t;

export interface Atividade {
  id: number;
  assunto: string;
  tipo: TipoAtividade;
  responsavel_id: number;
  responsavel_nome: string | null;
  empresa_id: number | null;
  empresa_nome: string | null;
  oportunidade_id: number | null;
  oportunidade_titulo: string | null;
  prazo: string;
  hora_inicio: string | null;
  hora_fim: string | null;
  fuso: string;
  participantes: string | null;
  /** Pessoas (contatos da oportunidade) participantes. */
  participantes_ids?: number[];
  participantes_detalhe?: { id: number; nome: string; email: string | null }[];
  canal: string | null;
  objetivo: string | null;
  resultado: string | null;
  status: "pendente" | "concluida";
  concluida_em: string | null;
  origem: "manual" | "ia" | "automacao";
  atrasada: boolean;
  // --- 0011 (workflows e playbooks) ---
  /** Comercial (padrão) ou Financeiro (tarefa ligada a um título; não aparece na lista do Comercial). */
  modulo?: "comercial" | "financeiro";
  titulo_id?: number | null;
  /** Execução do fluxo de trabalho que gerou a tarefa (+ nome, versão da definição e situação). */
  fluxo_execucao_id?: number | null;
  fluxo_id?: number | null;
  fluxo_nome?: string | null;
  fluxo_versao?: number | null;
  fluxo_situacao?: string | null;
  /** Roteiro ATRIBUÍDO à tarefa (versão original, mesmo se o playbook mudou ou foi pausado). */
  playbook_versao_id?: number | null;
  playbook_aplicacao_id?: number | null;
  playbook_id?: number | null;
  playbook_nome?: string | null;
  playbook_versao?: number | null;
  playbook_etapa_nome?: string | null;
  /** A versão atribuída não é mais a atual do catálogo (ou o roteiro foi pausado). */
  playbook_original?: boolean;
  /** A tarefa só conclui com a consulta ao roteiro confirmada. */
  exige_consulta?: boolean;
  consulta_situacao?: SituacaoConsulta | null;
  consulta_confirmada_em?: string | null;
  consulta_confirmada_por_nome?: string | null;
  concluida_por_id?: number | null;
  concluida_por_nome?: string | null;
  /** Só na criação a partir do rascunho do roteiro: a próxima ação da oportunidade foi atualizada? */
  proxima_acao_atualizada?: boolean | null;
  /** Aviso do servidor ao salvar (ex.: a próxima ação da oportunidade mudou e não foi sobrescrita). */
  aviso?: string | null;
}

/** Fusos do Brasil aceitos nas atividades (espelha `FUSOS_BRASIL` do backend; GET /comercial/atividades/fusos). */
export interface FusoOpcao {
  valor: string;
  rotulo: string;
}

export const FUSOS_BRASIL: FusoOpcao[] = [
  { valor: "America/Noronha", rotulo: "Fernando de Noronha (UTC−2)" },
  { valor: "America/Sao_Paulo", rotulo: "Brasília (UTC−3)" },
  { valor: "America/Bahia", rotulo: "Bahia (UTC−3)" },
  { valor: "America/Fortaleza", rotulo: "Nordeste (UTC−3)" },
  { valor: "America/Recife", rotulo: "Pernambuco (UTC−3)" },
  { valor: "America/Belem", rotulo: "Pará (UTC−3)" },
  { valor: "America/Araguaina", rotulo: "Tocantins (UTC−3)" },
  { valor: "America/Maceio", rotulo: "Alagoas e Sergipe (UTC−3)" },
  { valor: "America/Cuiaba", rotulo: "Mato Grosso (UTC−4)" },
  { valor: "America/Campo_Grande", rotulo: "Mato Grosso do Sul (UTC−4)" },
  { valor: "America/Manaus", rotulo: "Amazonas (UTC−4)" },
  { valor: "America/Porto_Velho", rotulo: "Rondônia (UTC−4)" },
  { valor: "America/Boa_Vista", rotulo: "Roraima (UTC−4)" },
  { valor: "America/Rio_Branco", rotulo: "Acre (UTC−5)" },
];

export interface AtividadeEntrada {
  assunto: string;
  tipo: TipoAtividade;
  responsavel_id?: number | null;
  empresa_id?: number | null;
  oportunidade_id?: number | null;
  prazo: string;
  hora_inicio?: string | null;
  hora_fim?: string | null;
  fuso?: string | null;
  participantes?: string | null;
  participantes_ids?: number[];
  canal?: string | null;
  objetivo?: string | null;
  resultado?: string | null;
  origem?: "manual" | "ia" | "automacao";
  /** Atividade preparada a partir de um roteiro (Preparar próxima atividade). */
  playbook_aplicacao_id?: number | null;
  playbook_versao_id?: number | null;
  /** Carimbo da oportunidade quando o rascunho foi preparado (se mudou, o servidor não sobrescreve a próxima ação). */
  oportunidade_carimbo?: string | null;
}

// ---------------------------------------------------------------------------------------------- comunicações
export type CanalComunicacao = "reuniao" | "email" | "whatsapp" | "notas";

export const CANAIS_COMUNICACAO: { valor: CanalComunicacao; rotulo: string }[] = [
  { valor: "notas", rotulo: "Notas de reunião" },
  { valor: "reuniao", rotulo: "Reunião" },
  { valor: "email", rotulo: "E-mail" },
  { valor: "whatsapp", rotulo: "WhatsApp" },
];

export const rotuloCanal = (c: string) =>
  ({ reuniao: "Reunião", email: "E-mail", whatsapp: "WhatsApp", notas: "Notas" })[c] ?? c;

export interface AnaliseComunicacao {
  necessidades: string[];
  objecoes: string[];
  compromissos: string[];
  citacoes: { trecho: string; fonte: string | null }[];
  limites: string[];
  origem?: string;
  resumo?: string;
  tarefa_sugerida?: { assunto?: string; prazo?: string; tipo?: TipoAtividade } | string;
}

export interface Comunicacao {
  id: number;
  canal: CanalComunicacao;
  titulo: string | null;
  conteudo: string;
  data: string | null;
  empresa_id: number | null;
  empresa_nome: string | null;
  oportunidade_id: number | null;
  oportunidade_titulo: string | null;
  analise: AnaliseComunicacao | null;
  analisada_em: string | null;
  criado_em: string;
}

// ---------------------------------------------------------------------------------------------- propostas
export type StatusProposta = "rascunho" | "em_aprovacao" | "aprovada_internamente" | "enviada" | "aceita" | "recusada";

export const STATUS_PROPOSTA: { valor: StatusProposta; rotulo: string }[] = [
  { valor: "rascunho", rotulo: "Rascunho" },
  { valor: "em_aprovacao", rotulo: "Em aprovação" },
  { valor: "aprovada_internamente", rotulo: "Aprovada internamente" },
  { valor: "enviada", rotulo: "Enviada" },
  { valor: "aceita", rotulo: "Aceita" },
  { valor: "recusada", rotulo: "Recusada" },
];

export const CONDICOES_PROPOSTA = ["À vista", "2 parcelas", "3 parcelas", "Recorrente mensal"];

export interface Proposta {
  id: number;
  titulo: string;
  oportunidade_id: number;
  oportunidade_titulo: string | null;
  empresa_id: number;
  empresa_nome: string | null;
  versao: number;
  escopo: string;
  produto_id: number | null;
  produto_nome: string | null;
  quantidade: Decimal;
  preco_unitario: Decimal;
  desconto_pct: Decimal;
  mensalidade_adicional: Decimal;
  validade: string;
  condicao: string;
  responsavel_id: number;
  responsavel_nome: string | null;
  status: StatusProposta;
  justificativa_desconto: string | null;
  total: Decimal;
  criado_em: string;
  /** modelo de proposta usado (ausente em backend antigo) */
  modelo_proposta_id?: number | null;
  /** só na proposta automática: ex. "IA desligada: escopo montado pelo cadastro do produto." */
  aviso?: string | null;
  /** cópia das condições comerciais quando a proposta nasceu delas */
  itens?: {
    descricao: string;
    quantidade: Decimal;
    preco_unitario: Decimal;
    desconto_pct: Decimal;
    recorrente: boolean;
    frequencia: Frequencia | null;
    total: Decimal;
  }[];
}

/** POST /comercial/oportunidades/{id}/proposta-automatica */
export interface PropostaAutomaticaIn {
  modelo_proposta_id: number | null;
  /** ignorado quando a oportunidade tem condições comerciais (os itens vão para a proposta) */
  produto_id: number | null;
  usar_ia: boolean;
}

/** Propostas › Modelos de proposta (GET /comercial/modelos-proposta). */
export interface ModeloProposta {
  id: number;
  nome: string;
  padrao: boolean;
  introducao: string | null;
  termos: string | null;
  rodape: string | null;
  validade_dias: number;
  condicao_padrao: string | null;
  ativo: boolean;
  variaveis: string[];
}

export interface ModeloPropostaIn {
  nome?: string;
  padrao?: boolean;
  introducao?: string | null;
  termos?: string | null;
  rodape?: string | null;
  validade_dias?: number;
  condicao_padrao?: string | null;
  ativo?: boolean;
}

/** Variáveis aceitas nos textos do modelo de proposta (clicáveis no formulário). */
export const VARIAVEIS_PROPOSTA: { chave: string; rotulo: string }[] = [
  { chave: "empresa.nome", rotulo: "Empresa" },
  { chave: "empresa.cnpj", rotulo: "CNPJ" },
  { chave: "contato.nome", rotulo: "Contato" },
  { chave: "oportunidade.titulo", rotulo: "Oportunidade" },
  { chave: "proposta.titulo", rotulo: "Título da proposta" },
  { chave: "proposta.total", rotulo: "Total" },
  { chave: "proposta.validade", rotulo: "Validade" },
  { chave: "proposta.condicao", rotulo: "Condição" },
  { chave: "responsavel.nome", rotulo: "Responsável" },
  { chave: "hoje", rotulo: "Data de hoje" },
];

// ---------------------------------------------------------------------------------------------- metas e forecast
export type IndicadorMeta = "receita_unica_ganha" | "mrr_novo" | "vendas_ganhas" | "atividades_concluidas" | "taxa_conversao";

export type UnidadeMeta = "moeda" | "numero" | "percentual";

/** Cada indicador tem uma unidade fixa (validada também no servidor). */
export const INDICADORES_META: { valor: IndicadorMeta; rotulo: string; moeda: boolean; unidade: UnidadeMeta }[] = [
  { valor: "receita_unica_ganha", rotulo: "Receita única ganha", moeda: true, unidade: "moeda" },
  { valor: "mrr_novo", rotulo: "MRR novo", moeda: true, unidade: "moeda" },
  { valor: "vendas_ganhas", rotulo: "Vendas ganhas", moeda: false, unidade: "numero" },
  { valor: "atividades_concluidas", rotulo: "Atividades concluídas", moeda: false, unidade: "numero" },
  { valor: "taxa_conversao", rotulo: "Taxa de conversão", moeda: false, unidade: "percentual" },
];

export const UNIDADES_META: { valor: UnidadeMeta; rotulo: string }[] = [
  { valor: "moeda", rotulo: "Valor (R$)" },
  { valor: "numero", rotulo: "Número" },
  { valor: "percentual", rotulo: "Percentual (%)" },
];

export interface Meta {
  id: number;
  nome: string;
  responsavel_tipo: "pessoa" | "equipe";
  responsavel_id: number | null;
  responsavel_nome: string | null;
  /** Texto legado (metas antigas). Metas novas usam equipe_id. */
  equipe: string | null;
  equipe_id?: number | null;
  equipe_nome?: string | null;
  inicio: string;
  fim: string;
  indicador: IndicadorMeta;
  alvo: Decimal;
  funil_id: number | null;
  funil_nome: string | null;
  realizado: Decimal;
  percentual: Decimal | null;
  formula: string;
  unidade?: UnidadeMeta;
  /** quantas oportunidades e empresas compuseram o realizado */
  oportunidades_qtd?: number;
  empresas_qtd?: number;
}

/** GET /comercial/metas/{id} — a meta com as oportunidades e empresas que compuseram o realizado. */
export interface MetaDetalhe extends Meta {
  oportunidades: {
    id: number;
    titulo: string;
    empresa_id: number | null;
    empresa_nome: string | null;
    responsavel_nome: string | null;
    resultado: Resultado;
    valor_unico: Decimal;
    valor_recorrente_mensal: Decimal;
    data: string | null;
  }[];
  empresas: { id: number; nome: string }[];
}

export interface OportunidadeForecast {
  id: number;
  titulo: string;
  empresa_nome: string | null;
  previsao_fechamento: string | null;
  valor_recorrente: Decimal;
  frequencia: Frequencia | null;
  valor_contrato: Decimal;
  responsavel_nome: string | null;
}

export interface Forecast {
  pipeline_aberto: Decimal;
  ponderado: Decimal;
  mrr_potencial: Decimal;
  sem_previsao: number;
  abertas: number;
  por_etapa: { etapa: string; probabilidade: number; quantidade: number; valor: Decimal; ponderado: Decimal }[];
  formulas: Record<"pipeline_aberto" | "ponderado" | "mrr_potencial" | "sem_previsao", string>;
  limite: string;
  oportunidades?: OportunidadeForecast[];
}

// ---------------------------------------------------------------------------------------------- desempenho
export interface IndicadorCalculado {
  valor: Decimal | null;
  detalhe: string;
  formula: string;
}

export interface VendedorDesempenho {
  usuario_id: number;
  nome: string;
  ganhas: number;
  perdidas: number;
  encerradas: number;
  conversao: Decimal | null;
  receita: Decimal;
  sem_proxima_acao: number;
}

export interface Desempenho {
  inicio: string;
  fim: string;
  encerradas: number;
  conversao: IndicadorCalculado;
  receita_ganha: IndicadorCalculado;
  ticket_medio: IndicadorCalculado;
  ciclo_mediano: IndicadorCalculado;
  vendedores: VendedorDesempenho[];
  limites: string[];
}

/** GET /comercial/desempenho/filtros — equipes que o usuário pode ver (com gestor e membros). */
export interface FiltrosDesempenho {
  equipes: { id: number; nome: string; gestor_id: number | null; gestor_nome: string | null; membros: { id: number; nome: string }[] }[];
  /** pessoas que o usuário pode filtrar */
  responsaveis: { id: number; nome: string }[];
  equipe_padrao_id: number | null;
  todas: boolean;
}

export interface Evidencias {
  usuario_id: number;
  nome: string;
  inicio: string;
  fim: string;
  ganhas: Oportunidade[];
  perdidas: Oportunidade[];
  sem_proxima_acao: Oportunidade[];
  alem_do_limite: Oportunidade[];
  atividades_atrasadas: Atividade[];
  gargalo: string;
  acao_sugerida: string;
  limites: string[];
}

// ---------------------------------------------------------------------------------------------- dashboards
export interface PreviaIndicador {
  valor: Decimal;
  quantidade: number;
  descricao: string;
  formula: string;
}

export interface IndicadorConfig {
  id: number;
  nome: string;
  objeto: string;
  metrica: "soma_valor_unico" | "quantidade";
  filtro_campo_id: number | null;
  filtro_campo_nome: string | null;
  filtro_valor: string | null;
  ativo: boolean;
  resultado: PreviaIndicador | null;
}

export interface Dashboard {
  pipeline_alto_interesse: Decimal;
  oportunidades: number;
  recebiveis: number;
  proximas_acoes: number;
  funil_id: number | null;
  pipeline_por_etapa: { etapa: string; quantidade: number; valor: Decimal }[];
  indicadores: IndicadorConfig[];
}

// ---------------------------------------------------------------------------------------------- playbooks e modelos
/** Pergunta ou critério do roteiro, com `id` estável entre versões ("p1…", "c1…"). Na gravação, item novo vai sem `id`
 * (o servidor numera sem reaproveitar ids antigos). */
export interface ItemRoteiro {
  id: string;
  texto: string;
}

export interface ItemRoteiroEntrada {
  id?: string;
  texto: string;
}

export type SituacaoConsulta = "pendente" | "confirmada";
export type OrigemConsulta = "oportunidade" | "tarefa" | "fluxo";
export type SituacaoPlaybook = "ativo" | "pausado";

/** Vínculos de uso do playbook (card do catálogo). */
export interface UsoPlaybook {
  /** Oportunidades abertas no funil+etapa do roteiro. */
  oportunidades_na_etapa: number;
  /** Aplicações (consultas) em oportunidades, todas as versões. */
  aplicacoes: number;
  /** Tarefas que receberam o roteiro, todas as versões. */
  tarefas: number;
  tarefas_pendentes: number;
}

/** GET /comercial/playbooks[?incluir_inativos=true] · GET /comercial/playbooks/{id} */
export interface Playbook {
  id: number;
  nome: string;
  funil_id: number | null;
  funil_nome: string | null;
  etapa_id: number | null;
  etapa_nome: string | null;
  objetivo: string;
  perguntas: ItemRoteiro[];
  criterios: ItemRoteiro[];
  objecoes: string | null;
  proxima_acao: string | null;
  /** Responsável pelo conteúdo. */
  responsavel_id: number | null;
  responsavel_nome: string | null;
  /** Ativo = pode ser escolhido em novas atribuições; Pausado preserva as consultas históricas. */
  ativo: boolean;
  situacao: SituacaoPlaybook;
  versao: number;
  versao_atual_id: number | null;
  versao_autor_id: number | null;
  versao_autor_nome: string | null;
  versao_criada_em: string | null;
  uso: UsoPlaybook;
  /** Formato antigo (uma linha por item), mantido para quem já usa a rota. */
  perguntas_discovery: string | null;
  criterios_avanco: string;
  proxima_acao_padrao: string | null;
}

/** POST /comercial/playbooks · PATCH /comercial/playbooks/{id}. Outro ativo no funil+etapa → 400 com o nome dele. */
export interface PlaybookEntrada {
  nome: string;
  funil_id: number | null;
  etapa_id: number | null;
  objetivo: string;
  perguntas: ItemRoteiroEntrada[];
  criterios: ItemRoteiroEntrada[];
  objecoes: string | null;
  proxima_acao: string | null;
  responsavel_id: number | null;
  ativo: boolean;
}

export interface ConsultaRoteiro {
  situacao: SituacaoConsulta;
  confirmada_em?: string | null;
  confirmada_por_id?: number | null;
  confirmada_por_nome?: string | null;
  origem?: string | null;
}

export interface ContagemCriterios {
  feitos: number;
  total: number;
}

/** Identificação de uma versão do roteiro. `original` = orientação original da tarefa (catálogo mudou ou pausou). */
export interface RoteiroResumo {
  playbook_id: number;
  nome: string;
  versao: number;
  versao_id: number;
  funil_id: number | null;
  funil_nome: string | null;
  etapa_id: number | null;
  etapa_nome: string | null;
  objetivo: string;
  situacao: SituacaoPlaybook;
  versao_atual: number | null;
  original: boolean;
}

export interface RoteiroCompleto extends RoteiroResumo {
  perguntas: ItemRoteiro[];
  criterios: ItemRoteiro[];
  objecoes: string | null;
  proxima_acao: string | null;
}

/** Execução de fluxo de trabalho vinculada. */
export interface WorkflowVinculo {
  execucao_id: number;
  fluxo_id: number;
  fluxo_nome: string | null;
  versao: number | null;
  situacao: string;
}

export interface TarefaVinculo {
  id: number;
  assunto: string;
  tipo: string;
  responsavel_id: number;
  responsavel_nome: string | null;
  prazo: string;
  status: "pendente" | "concluida";
  exige_consulta: boolean;
  fluxo_execucao_id: number | null;
}

/** GET /comercial/oportunidades/{id}/playbook — card "Playbook da etapa" (abrir não cria nada). */
export interface PlaybookEtapa {
  oportunidade_id: number;
  /** Oportunidade ganha ou perdida: o card prioriza o histórico. */
  encerrada: boolean;
  funil_id: number | null;
  funil_nome: string | null;
  etapa_id: number | null;
  etapa_nome: string | null;
  situacao: "com_roteiro" | "sem_roteiro";
  playbook: RoteiroResumo | null;
  /** null = consulta ainda não iniciada (o T06 cria pelo contexto). */
  aplicacao_id: number | null;
  consulta: ConsultaRoteiro;
  criterios: ContagemCriterios;
  workflow: WorkflowVinculo | null;
  tarefa: TarefaVinculo | null;
  pode_criar_roteiro: boolean;
  /** Quem pode resolver a configuração do roteiro (vazio quando o próprio usuário pode). */
  mantenedores: { id: number; nome: string }[];
  historico_qtd: number;
}

/** GET /comercial/oportunidades/{id}/playbook/historico (todas as etapas e versões, mais recente primeiro). */
export interface ConsultaPlaybookHistorico {
  aplicacao_id: number;
  playbook_id: number;
  playbook_nome: string;
  versao: number;
  funil_nome: string | null;
  etapa_id: number | null;
  etapa_nome: string | null;
  entrou_em: string | null;
  /** É o contexto da entrada atual da oportunidade. */
  etapa_atual: boolean;
  consulta: ConsultaRoteiro;
  criterios: ContagemCriterios;
  respostas_qtd: number;
  tarefas: TarefaVinculo[];
  atualizado_em: string;
}

/** Aplicação do roteiro (T06): a mesma pela oportunidade, pela tarefa e pelo fluxo. */
export interface AplicacaoPlaybook {
  id: number;
  /** Controle de concorrência: devolva ao salvar (409 se mudou, com a atual). */
  revisao: number;
  oportunidade_id: number;
  oportunidade_titulo: string;
  oportunidade_aberta: boolean;
  empresa_id: number | null;
  empresa_nome: string | null;
  /** Funil/etapa da APLICAÇÃO (da entrada na etapa). */
  funil_id: number | null;
  funil_nome: string | null;
  etapa_id: number | null;
  etapa_nome: string | null;
  /** Etapa em que a oportunidade está agora. */
  etapa_atual_nome: string | null;
  etapa_atual: boolean;
  aviso_etapa: string | null;
  entrada_id: number | null;
  entrou_em: string | null;
  /** Responsável pela atividade (tarefa vinculada) ou, sem tarefa, pelo negócio. */
  responsavel_id: number | null;
  responsavel_nome: string | null;
  playbook: RoteiroCompleto;
  /** "Orientação original da tarefa…" quando o catálogo mudou de versão ou pausou. */
  aviso_original: string | null;
  respostas: Record<string, string>;
  criterios_marcados: string[];
  observacoes: string | null;
  criterios_contagem: ContagemCriterios;
  consulta: ConsultaRoteiro;
  /** Tarefas que compartilham esta aplicação (pendentes primeiro). */
  tarefas: TarefaVinculo[];
  atualizado_em: string;
}

/** PUT /comercial/playbook-aplicacoes/{id} — grava só o enviado; não confirma. */
export interface AplicacaoPlaybookEntrada {
  respostas?: Record<string, string | null>;
  criterios_marcados?: string[];
  observacoes?: string | null;
  revisao: number;
}

/** POST /comercial/playbook-aplicacoes/{id}/confirmar — salva o enviado e registra a confirmação (não marca critérios). */
export interface ConfirmarConsultaEntrada extends AplicacaoPlaybookEntrada {
  origem: OrigemConsulta;
}

/** 409 ao salvar/confirmar: a aplicação mudou desde que foi aberta. */
export interface ConflitoAplicacao {
  detail: string;
  atual: AplicacaoPlaybook;
}

/** POST /comercial/playbook-aplicacoes/{id}/proxima-atividade — rascunho NÃO salvo; o usuário revisa e confirma. */
export interface RascunhoAtividade {
  assunto: string;
  tipo: TipoAtividade;
  responsavel_id: number | null;
  responsavel_nome?: string | null;
  empresa_id: number | null;
  empresa_nome?: string | null;
  oportunidade_id: number;
  oportunidade_titulo?: string;
  objetivo: string | null;
  prazo: string;
  hora_inicio: string | null;
  hora_fim: string | null;
  fuso: string;
  participantes_ids: number[];
  playbook_aplicacao_id: number;
  playbook_versao_id: number;
  oportunidade_carimbo: string | null;
  /** false = roteiro de etapa anterior: a atividade não altera a próxima ação da etapa atual. */
  etapa_atual: boolean;
  aviso?: string | null;
}

export type CanalModelo = "email" | "whatsapp" | "ligacao" | "reuniao";
export type FinalidadeModelo = "prospeccao" | "follow_up" | "proposta" | "cobranca" | "renovacao";

export const CANAIS_MODELO: { valor: CanalModelo; rotulo: string }[] = [
  { valor: "email", rotulo: "E-mail" },
  { valor: "whatsapp", rotulo: "WhatsApp" },
  { valor: "ligacao", rotulo: "Ligação" },
  { valor: "reuniao", rotulo: "Reunião" },
];

export const FINALIDADES_MODELO: { valor: FinalidadeModelo; rotulo: string }[] = [
  { valor: "prospeccao", rotulo: "Prospecção" },
  { valor: "follow_up", rotulo: "Follow-up" },
  { valor: "proposta", rotulo: "Proposta" },
  { valor: "cobranca", rotulo: "Cobrança" },
  { valor: "renovacao", rotulo: "Renovação" },
];

/** Classificação do modelo: Comercial lista comercial+geral; Financeiro (cobranças) lista financeiro+geral. */
export type ClassificacaoModelo = "comercial" | "financeiro" | "geral";

export const CLASSIFICACOES_MODELO: { valor: ClassificacaoModelo; rotulo: string }[] = [
  { valor: "comercial", rotulo: "Comercial" },
  { valor: "financeiro", rotulo: "Financeiro" },
  { valor: "geral", rotulo: "Geral" },
];

export interface ModeloComunicacao {
  id: number;
  nome: string;
  canal: CanalModelo;
  finalidade: FinalidadeModelo;
  /** ausente enquanto o backend não publicar a coluna: trate como "comercial" */
  classificacao?: ClassificacaoModelo;
  assunto: string | null;
  conteudo: string;
  /** não aparece mais na tela (todos ficam "revisado") */
  status?: "rascunho" | "revisado";
  ativo: boolean;
  variaveis: string[];
}

/** GET /comercial/modelos/variaveis — variáveis aceitas nos modelos de e-mail, organizadas. */
export interface VariaveisModelos {
  grupos: { nome: string; secoes: { nome: string; variaveis: { chave: string; rotulo: string }[] }[] }[];
  observacoes?: string[];
}

export interface PreviaModelo {
  assunto: string | null;
  conteudo: string;
  faltando: string[];
  aviso: string;
}

// ---------------------------------------------------------------------------------------------- hoje
export interface LeituraMomento {
  titulo: string;
  analise: string;
  proxima_acao: string | null;
  evidencias: { texto?: string; trecho?: string; fonte: string; registro?: { tipo: string; id: number } }[];
  limites: string[];
  acoes_sugeridas: { tipo: string; rotulo: string; registro?: { tipo: string; id: number }; payload?: Record<string, unknown> }[];
  origem: string;
}

export interface SaudeEtapa {
  etapa_id: number;
  etapa: string;
  quantidade: number;
  valor: Decimal;
  probabilidade: number;
}

/** Linha da tabela Forecast do Hoje: realizado = ganhas no mês; previsão = Σ valor do contrato das abertas com previsão no mês. */
export interface ForecastMes {
  ano: number;
  mes: number;
  mes_nome?: string;
  realizado: Decimal;
  previsao: Decimal;
  oportunidades: { id: number; titulo: string; empresa?: string | null; situacao?: "ganha" | "prevista" }[];
  oportunidades_resumo?: string;
}

export interface Hoje {
  nome: string;
  hoje: string;
  pipeline_aberto: Decimal;
  oportunidades_ativas: number;
  em_negociacao: Decimal;
  em_negociacao_qtd: number;
  em_negociacao_etapa: string | null;
  tarefas_do_dia: number;
  recebiveis_vinculados: number;
  atencao: Atividade[];
  agenda: Atividade[];
  agenda_conectada: boolean;
  saude_funil: SaudeEtapa[];
  funil_nome: string | null;
  leitura: LeituraMomento;
  ia_ligada: boolean;
  /** pendentes para hoje ou em atraso */
  atividades_pendentes?: number;
  /** Σ das abertas com previsão de fechamento no mês corrente */
  proximas_vendas?: Decimal;
  proximas_vendas_qtd?: number;
  /** nome do mês corrente ("Novembro") */
  proximas_vendas_mes?: string;
  forecast?: ForecastMes[];
  formulas?: Record<string, string>;
}
