/** Tipos da tela Gestão comercial (GET /comercial/gestao). Dinheiro vem como string decimal; datas "AAAA-MM-DD". */

export type TipoAlerta = "sem_proxima_acao" | "acao_atrasada" | "etapa_prolongada";

export interface AlertaNegocio {
  tipo: TipoAlerta;
  rotulo: string;
  motivo: string;
}

export interface OpcaoGestao {
  id: number;
  nome: string;
}

export interface PessoaGestao {
  responsavel_id: number;
  nome: string;
  ganho: string;
  meta: string | null;
  atingimento_pct: number | null;
  carteira: string;
  atencao_qtd: number;
  ganhas_qtd: number;
  encerradas_qtd: number;
  conversao_pct: number | null;
}

export interface NegocioGestao {
  id: number;
  titulo: string;
  empresa_nome: string | null;
  responsavel_id: number | null;
  responsavel_nome: string | null;
  etapa_nome: string | null;
  probabilidade: number;
  valor: string;
  ponderado: string;
  necessidade: string | null;
  previsao_fechamento: string | null;
  alertas: AlertaNegocio[];
  /** atividade pendente mais próxima */
  atividade: { id: number; assunto: string; responsavel_id: number | null; prazo: string | null; objetivo: string | null } | null;
}

export interface EtapaGestao {
  etapa: string;
  /** null = negócios sem etapa */
  etapa_id: number | null;
  funil_id: number;
  funil_nome: string | null;
  quantidade: number;
  valor: string;
  /** null quando não há valor aberto no mês */
  pct: number | null;
}

export type SituacaoPlano = "concluida" | "atrasada" | "programada";

export interface ItemPlano {
  atividade_id: number;
  assunto: string;
  oportunidade_id: number;
  empresa_nome: string | null;
  responsavel_nome: string | null;
  prazo: string | null;
  situacao: SituacaoPlano;
}

export interface MetaGestao {
  id: number;
  nome: string;
  responsavel_nome: string | null;
  funil_nome: string | null;
  alvo: string;
}

export interface GestaoComercial {
  /** AAAA-MM */
  mes: string;
  hoje: string;
  meta: string | null;
  ganho: string;
  ganhas_qtd: number;
  falta: string | null;
  ponderado: string;
  previsao: string;
  descoberto: string | null;
  realizado_pct: number | null;
  previsto_pct: number | null;
  abertas_qtd: number;
  abertas_valor: string;
  sem_previsao_qtd: number;
  leitura: { titulo: string; texto: string };
  responsaveis: OpcaoGestao[];
  funis: OpcaoGestao[];
  equipe: PessoaGestao[];
  negocios: NegocioGestao[];
  funil: EtapaGestao[];
  plano: ItemPlano[];
  metas: MetaGestao[];
  formulas: Record<string, string>;
  pode: { acao: boolean; metas: boolean };
}

export interface AcaoGestaoEntrada {
  assunto: string;
  responsavel_id: number;
  /** AAAA-MM-DD */
  prazo: string;
  orientacao: string | null;
}

export interface AcaoGestaoResposta {
  atividade_id: number;
  criada: boolean;
}

export interface MetasGestaoEntrada {
  metas: { id: number; alvo: string }[];
}
