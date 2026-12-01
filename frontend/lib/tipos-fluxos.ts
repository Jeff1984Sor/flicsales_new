// Tipos de Núcleo › Fluxos de trabalho (T01–T03) e Financeiro › Tarefas. Espelham
// backend/app/modules/orquestracao/rotas_fluxos.py, app/domain/fluxos.py e financeiro/rotas_tarefas.py.

export type ModeloFluxo = "revisao" | "aprovacao" | "distribuicao" | "tarefa";
export type AplicacaoFluxo = "comercial" | "financeiro" | "geral";
export type ModuloFluxo = "comercial" | "financeiro";
export type SituacaoFluxo = "rascunho" | "ativo" | "pausado";
export type OrigemLead = "Site" | "Evento" | "Indicação" | "Todas";
export type FormaDistribuicao = "alternada" | "menor_carteira";
export type ModoPlaybook = "nenhum" | "automatico" | "especifico";

/** Situação da execução (máquina de situações do domínio). */
export type SituacaoExecucao =
  | "aguardando_revisao"
  | "aguardando_aprovacao"
  | "em_ajustes"
  | "aprovado"
  | "reprovado"
  | "revisado"
  | "distribuido"
  | "tarefa_criada"
  | "concluido"
  | "excecao";

/** Condição do ramo (só os campos do modelo/área valem). */
export interface RegraFluxo {
  /** Aprovação comercial: desconto maior que X% (0–100, decimal em string). */
  desconto_pct?: string | null;
  /** Aprovação financeira: valor maior que R$ X (decimal em string, ≥ 0). */
  valor_limite?: string | null;
  /** Distribuição/tarefa financeira: atraso mínimo em dias (inteiro > 0). */
  atraso_minimo_dias?: number | null;
  /** Distribuição comercial: origem do lead. */
  origem?: OrigemLead | null;
  /** Tarefa comercial: funil e etapa de entrada. */
  funil_id?: number | null;
  etapa_id?: number | null;
}

export interface PlaybookRamo {
  modo: ModoPlaybook;
  playbook_id: number | null;
  /** Roteiro específico: funil e etapa do roteiro (restringem o ramo comercial). */
  funil_id?: number | null;
  etapa_id?: number | null;
}

/** Ramo de um módulo. Em "geral" o fluxo tem os dois; o ramo financeiro nunca recebe playbook. */
export interface RamoFluxo {
  regra: RegraFluxo;
  /** Revisão/aprovação/tarefa financeira: pessoa. */
  responsavel_id?: number | null;
  /** Tarefa: "registro" = responsável atual do registro (sempre na tarefa comercial); "pessoa" = `responsavel_id`. */
  responsavel?: "registro" | "pessoa";
  /** Distribuição: quem pode receber (ordem = ordem da alternância e do desempate). */
  participantes?: number[];
  forma?: FormaDistribuicao | null;
  tarefa: string;
  prazo_dias: number;
  /** Só no ramo comercial de aprovação e de tarefa. */
  playbook?: PlaybookRamo | null;
  exigir_consulta?: boolean;
}

export interface ConfigFluxo {
  comercial?: RamoFluxo | null;
  financeiro?: RamoFluxo | null;
}

/** POST /orquestracao/fluxos (cria em rascunho) · PATCH /orquestracao/fluxos/{id} */
export interface FluxoIn {
  nome: string;
  modelo: ModeloFluxo;
  aplicacao: AplicacaoFluxo;
  config: ConfigFluxo;
}

export interface RamoFrase {
  modulo: ModuloFluxo;
  quando: string;
  regra: string;
  responsavel: string;
  tarefa: string | null;
  prazo: string;
  playbook: string;
  resumo: string;
}

/** Frase completa da regra (domínio `frase`). Em Geral, `regra`/`responsavel`/`resumo` juntam os dois ramos. */
export interface FraseFluxo {
  quando: string;
  regra: string;
  responsavel: string;
  resumo: string;
  ramos: RamoFrase[];
  calendario: string;
}

export interface Fluxo extends FluxoIn {
  id: number;
  modelo_rotulo: string;
  aplicacao_rotulo: string;
  situacao: SituacaoFluxo;
  versao: number;
  autor_id: number | null;
  autor_nome: string | null;
  ativado_em: string | null;
  criado_em: string;
  atualizado_em: string;
  frase: FraseFluxo;
  /** Execuções aguardando uma pessoa ou em exceção. */
  pendencias: number;
  execucoes: number;
  pode_configurar: boolean;
}

export interface IndicadoresFluxos {
  fluxos_ativos: number;
  pendencias_humanas: number;
  registros_distribuidos: number;
  tarefas_geradas: number;
}

/** GET /orquestracao/fluxos?aplicacao=todas|comercial|financeiro|geral */
export interface ListaFluxos {
  itens: Fluxo[];
  indicadores: IndicadoresFluxos;
  pode_criar: Record<AplicacaoFluxo, boolean>;
}

export interface AreaModelo {
  evento: string;
  quando: string;
  objeto: string;
  tarefa_padrao: string;
  /** Ramo de exemplo (parcial: o assistente completa o resto). */
  exemplo: Partial<RamoFluxo> & { regra?: RegraFluxo };
  aceita_playbook: boolean;
}

/** GET /orquestracao/fluxos/modelos — os 4 modelos iniciais com exemplo por área. */
export interface ModeloInicialFluxo {
  modelo: ModeloFluxo;
  rotulo: string;
  nome_sugerido: string;
  descricao: string;
  aplicacao_sugerida: AplicacaoFluxo;
  areas: Record<ModuloFluxo, AreaModelo>;
}

export interface PessoaOpcao {
  id: number;
  nome: string | null;
}

/** GET /orquestracao/fluxos/opcoes — listas do assistente (pessoas elegíveis por área, funis, playbooks…). */
export interface OpcoesFluxo {
  pessoas: {
    comercial: PessoaOpcao[];
    financeiro: PessoaOpcao[];
    aprovacao_comercial: PessoaOpcao[];
    aprovacao_financeira: PessoaOpcao[];
  };
  funis: { id: number; nome: string; etapas: { id: number; nome: string }[] }[];
  playbooks: { id: number; nome: string; funil_id: number | null; etapa_id: number | null; ativo: boolean; versao: number }[];
  origens: OrigemLead[];
  formas: { id: FormaDistribuicao; rotulo: string }[];
  variaveis: string[];
  prazo_maximo: number;
  calendario: string;
}

export interface ConflitoFluxo {
  fluxo_id: number | null;
  fluxo_nome: string;
  modulo: ModuloFluxo;
  motivo: string;
  /** Texto pronto: "Pause “X” antes de ativar outra regra para a mesma entrada (…)". */
  mensagem: string;
}

/** POST /orquestracao/fluxos/conferir `{...FluxoIn, fluxo_id}` — valida completo, frase e conflitos. Nada é gravado. */
export interface ConferenciaFluxo {
  valido: boolean;
  erro: string | null;
  config: ConfigFluxo | null;
  frase: FraseFluxo | null;
  conflitos: ConflitoFluxo[];
  pode_ativar: boolean;
}

export interface HistoricoExecucao {
  quando: string;
  usuario_id: number | null;
  usuario_nome: string | null;
  acao: string;
  texto: string;
  de: string | null;
  para: string | null;
  motivo: string | null;
}

export interface TarefaGerada {
  id: number;
  assunto: string;
  modulo: ModuloFluxo;
  responsavel_id: number;
  responsavel_nome: string | null;
  prazo: string;
  status: "pendente" | "concluida";
  oportunidade_id: number | null;
  titulo_id: number | null;
  empresa_id: number | null;
  playbook_versao_id: number | null;
  playbook_aplicacao_id: number | null;
  exige_consulta: boolean;
  concluida_em: string | null;
}

export type AcaoExecucao = "concluir" | "aprovar" | "ajustes" | "reprovar" | "reenviar" | "reprocessar" | "atribuir";

/** Pendências (GET …/pendencias) e histórico (GET …/execucoes, paginado). */
export interface ExecucaoResumo {
  id: number;
  fluxo_id: number;
  fluxo_nome: string;
  fluxo_versao: number;
  modelo: ModeloFluxo;
  modelo_rotulo: string;
  modulo: ModuloFluxo;
  evento: string;
  evento_rotulo: string;
  ocorrencia: string;
  objeto_tipo: "empresa" | "proposta" | "titulo" | "oportunidade" | "pessoa";
  objeto_id: number;
  /** Nome do registro de origem (empresa, oportunidade, título…). */
  objeto_rotulo: string;
  objeto_revisao: string | null;
  revisao_atual: string | null;
  /** O registro mudou desde a análise (decisão sobre conteúdo desatualizado é interrompida). */
  dados_alterados: boolean;
  situacao: SituacaoExecucao;
  situacao_rotulo: string;
  assunto: string | null;
  responsavel_atual_id: number | null;
  responsavel_atual_nome: string | null;
  prazo: string | null;
  motivo: string | null;
  decidido_por_id: number | null;
  decidido_por_nome: string | null;
  decidido_em: string | null;
  criado_em: string;
  concluida_em: string | null;
  /** Ações que o usuário pode aplicar agora (vazio = só leitura). */
  acoes: AcaoExecucao[];
  pode_decidir: boolean;
}

/** Valor bruto de um campo do objeto analisado (snapshot). */
export type ValorObjeto = string | number | boolean | null;

/** GET /orquestracao/fluxos/execucoes/{id} */
export interface ExecucaoDetalhe extends ExecucaoResumo {
  historico: HistoricoExecucao[];
  tarefas: TarefaGerada[];
  /** Campos do registro analisado (empresa: email_financeiro; proposta: versao, desconto_pct, total…; título: saldo…). */
  objeto: Record<string, ValorObjeto>;
  regra: string | null;
  config_usada: Partial<RamoFluxo>;
}

/** POST /orquestracao/fluxos/execucoes/{id}/decidir — 409 `{detail, revisao_atual}` se o registro mudou. */
export interface DecisaoIn {
  acao: AcaoExecucao;
  motivo: string | null;
  revisao: string | null;
  /** Revisão de cadastro: e-mail financeiro conferido/corrigido. */
  email_financeiro?: string | null;
  /** "atribuir" (exceção): quem assume. */
  responsavel_id?: number | null;
}

/** POST /orquestracao/fluxos/simular — entrada de teste: o que aconteceria, sem gravar. */
export interface SimulacaoIn {
  fluxo_id: number;
  modulo: ModuloFluxo;
  objeto_id: number;
}

export interface SimulacaoOut {
  simulacao: true;
  gravado: false;
  fluxo_id: number;
  modulo: ModuloFluxo;
  evento: string;
  evento_rotulo: string;
  objeto_tipo: string;
  objeto_id: number;
  objeto_rotulo: string;
  regra: string | null;
  atende: boolean;
  motivo: string | null;
  situacao: SituacaoExecucao | null;
  situacao_rotulo: string | null;
  responsavel_id: number | null;
  responsavel_nome: string | null;
  tarefa: string | null;
  prazo: string | null;
  playbook: { playbook_id: number; versao_id: number; nome: string; versao: number } | null;
  playbook_observacao: string | null;
  exige_consulta: boolean;
  calendario: string;
  observacao: string;
}

/** GET /financeiro/tarefas?situacao=pendente|concluida|atrasada|todas&responsavel_id=&titulo_id= (Pagina) */
export interface TarefaFinanceira {
  id: number;
  assunto: string;
  tipo: string;
  status: "pendente" | "concluida";
  prazo: string;
  atrasada: boolean;
  responsavel_id: number;
  responsavel_nome: string | null;
  empresa_id: number | null;
  empresa_nome: string | null;
  titulo_id: number | null;
  titulo_descricao: string | null;
  titulo_direcao: "receber" | "pagar" | null;
  titulo_saldo: string | null;
  objetivo: string | null;
  resultado: string | null;
  concluida_em: string | null;
  concluida_por_id: number | null;
  concluida_por_nome: string | null;
  fluxo_execucao_id: number | null;
  fluxo_nome: string | null;
  fluxo_versao: number | null;
}
