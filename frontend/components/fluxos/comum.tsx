"use client";

/**
 * Peças compartilhadas de Fluxos de trabalho (T01–T03): rótulos, textos de regra (mesmos do protótipo v9),
 * ramo padrão por modelo/área e consultas de apoio (pessoas, funis, playbooks).
 * A frase oficial da regra vem do servidor (`conferir`); aqui só montamos os resumos dos cards.
 */
import { useQuery } from "@tanstack/react-query";

import type { TomEtiqueta } from "@/components/flic/etiqueta";
import { api } from "@/lib/api";
import { moeda } from "@/lib/format";
import type {
  AplicacaoFluxo,
  ConfigFluxo,
  Fluxo,
  FluxoIn,
  ModeloFluxo,
  ModuloFluxo,
  OpcoesFluxo,
  PessoaOpcao,
  RamoFluxo,
  SituacaoExecucao,
  SituacaoFluxo,
} from "@/lib/tipos-fluxos";

export const MODELOS: ModeloFluxo[] = ["revisao", "aprovacao", "distribuicao", "tarefa"];
export const APLICACOES: AplicacaoFluxo[] = ["comercial", "financeiro", "geral"];

export const ROTULO_MODELO: Record<ModeloFluxo, string> = {
  revisao: "Revisão de cadastro",
  aprovacao: "Aprovação",
  distribuicao: "Distribuição automática",
  tarefa: "Tarefa com responsável automático",
};

export const ROTULO_APLICACAO: Record<AplicacaoFluxo, string> = {
  comercial: "Comercial",
  financeiro: "Financeiro",
  geral: "Geral · Comercial e Financeiro",
};

export const ROTULO_MODULO: Record<ModuloFluxo, string> = { comercial: "Comercial", financeiro: "Financeiro" };

export const SITUACAO_FLUXO: Record<SituacaoFluxo, { rotulo: string; tom: TomEtiqueta }> = {
  rascunho: { rotulo: "Rascunho", tom: "amber" },
  ativo: { rotulo: "Ativo", tom: "green" },
  pausado: { rotulo: "Pausado", tom: "neutra" },
};

export const SITUACAO_EXECUCAO: Record<SituacaoExecucao, { rotulo: string; tom: TomEtiqueta }> = {
  aguardando_revisao: { rotulo: "Aguardando revisão", tom: "azul" },
  aguardando_aprovacao: { rotulo: "Aguardando aprovação", tom: "azul" },
  em_ajustes: { rotulo: "Em ajustes", tom: "amber" },
  aprovado: { rotulo: "Aprovado", tom: "green" },
  reprovado: { rotulo: "Reprovado", tom: "amber" },
  revisado: { rotulo: "Revisado", tom: "green" },
  distribuido: { rotulo: "Distribuído", tom: "green" },
  tarefa_criada: { rotulo: "Tarefa criada", tom: "azul" },
  concluido: { rotulo: "Concluído", tom: "green" },
  excecao: { rotulo: "Exceção", tom: "amber" },
};

export function situacaoExecucao(s: string) {
  return SITUACAO_EXECUCAO[s as SituacaoExecucao] ?? { rotulo: s, tom: "neutra" as TomEtiqueta };
}

export const PENDENTES: SituacaoExecucao[] = ["aguardando_revisao", "aguardando_aprovacao", "em_ajustes", "excecao"];

/** Rótulo do modelo conforme a área (protótipo `wfApplyScope`). */
export function rotuloModelo(modelo: ModeloFluxo, aplicacao: AplicacaoFluxo) {
  if (modelo === "aprovacao") return aplicacao === "financeiro" ? "Aprovação de pagamento" : aplicacao === "geral" ? "Aprovação de propostas e pagamentos" : "Aprovação de proposta";
  if (modelo === "distribuicao") return aplicacao === "financeiro" ? "Distribuição de cobranças" : aplicacao === "geral" ? "Distribuição automática" : "Distribuição de leads";
  return ROTULO_MODELO[modelo];
}

export function descricaoModelo(modelo: ModeloFluxo, aplicacao: AplicacaoFluxo) {
  if (modelo === "revisao") return "Encaminhar um cadastro sem e-mail financeiro para conferência.";
  if (modelo === "aprovacao")
    return aplicacao === "financeiro"
      ? "Conferir o pagamento antes de encaminhar a programação financeira."
      : aplicacao === "geral"
        ? "Organizar aprovações de propostas e pagamentos com responsáveis por área."
        : "Pedir aprovação de uma condição comercial antes de prosseguir.";
  if (modelo === "distribuicao")
    return aplicacao === "financeiro"
      ? "Distribuir cobranças pendentes e criar as tarefas de acompanhamento."
      : aplicacao === "geral"
        ? "Distribuir leads e cobranças entre os responsáveis de cada módulo."
        : "Escolher o responsável e criar a tarefa de primeiro contato.";
  return "Criar uma tarefa quando o registro exigir o próximo passo.";
}

/** Nomes sugeridos por modelo e área (protótipo `wfScopeNames`). */
export const NOMES_SUGERIDOS: Record<ModeloFluxo, Record<AplicacaoFluxo, string>> = {
  aprovacao: { comercial: "Aprovar descontos acima de 5%", financeiro: "Aprovar pagamentos acima de R$ 3.000", geral: "Aprovar propostas e pagamentos" },
  distribuicao: { comercial: "Distribuir leads do site", financeiro: "Distribuir cobranças vencidas", geral: "Distribuir leads e cobranças" },
  tarefa: { comercial: "Próximo passo na negociação", financeiro: "Próximo passo na cobrança", geral: "Próximas ações no Comercial e Financeiro" },
  revisao: { comercial: "Revisar cadastros comerciais", financeiro: "Revisar cadastros financeiros", geral: "Revisar cadastros incompletos" },
};

export function modulosDe(aplicacao: AplicacaoFluxo): ModuloFluxo[] {
  return aplicacao === "geral" ? ["comercial", "financeiro"] : [aplicacao];
}

/** Ramo padrão de um modelo numa área (valores de exemplo do protótipo). */
export function ramoPadrao(modelo: ModeloFluxo, modulo: ModuloFluxo): RamoFluxo {
  const fin = modulo === "financeiro";
  if (modelo === "revisao") return { regra: {}, responsavel_id: null, tarefa: "Revisar cadastro de {{empresa}}", prazo_dias: 1 };
  if (modelo === "aprovacao")
    return fin
      ? { regra: { valor_limite: "3000.00" }, responsavel_id: null, tarefa: "Aprovar pagamento de {{empresa}}", prazo_dias: 1 }
      : {
          regra: { desconto_pct: "5" },
          responsavel_id: null,
          tarefa: "Aprovar desconto da proposta de {{empresa}}",
          prazo_dias: 1,
          playbook: { modo: "nenhum", playbook_id: null },
          exigir_consulta: false,
        };
  if (modelo === "distribuicao")
    return fin
      ? { regra: { atraso_minimo_dias: 1 }, participantes: [], forma: "alternada", tarefa: "Contatar {{empresa}} sobre o título vencido", prazo_dias: 1 }
      : { regra: { origem: "Site" }, participantes: [], forma: "alternada", tarefa: "Fazer primeiro contato com {{contato}} · {{empresa}}", prazo_dias: 1 };
  return fin
    ? { regra: { atraso_minimo_dias: 1 }, responsavel: "pessoa", responsavel_id: null, tarefa: "Revisar cobrança de {{empresa}}", prazo_dias: 2 }
    : {
        regra: { funil_id: null, etapa_id: null },
        responsavel: "registro",
        tarefa: "Confirmar próximos passos com {{empresa}}",
        prazo_dias: 2,
        playbook: { modo: "automatico", playbook_id: null },
        exigir_consulta: false,
      };
}

/** Playbook de apoio: só no ramo comercial de aprovação e de tarefa (o ramo financeiro nunca recebe roteiro). */
export function temPlaybook(modelo: ModeloFluxo, modulo: ModuloFluxo) {
  return modulo === "comercial" && (modelo === "aprovacao" || modelo === "tarefa");
}

export function configPadrao(modelo: ModeloFluxo, aplicacao: AplicacaoFluxo, atual?: ConfigFluxo): ConfigFluxo {
  const c: ConfigFluxo = {};
  for (const m of modulosDe(aplicacao)) c[m] = atual?.[m] ?? ramoPadrao(modelo, m);
  return c;
}

export function fluxoNovo(modelo: ModeloFluxo, aplicacao: AplicacaoFluxo): FluxoIn {
  return { nome: NOMES_SUGERIDOS[modelo][aplicacao], modelo, aplicacao, config: configPadrao(modelo, aplicacao) };
}

/** "Quando começa" (protótipo `wfTrigger`). */
export function quandoTexto(modelo: ModeloFluxo, modulo: ModuloFluxo) {
  if (modelo === "revisao") return "Cadastro de empresa salvo";
  if (modulo === "financeiro") return modelo === "aprovacao" ? "Pagamento encaminhado para aprovação" : "Título a receber vencido";
  if (modelo === "aprovacao") return "Proposta encaminhada para aprovação";
  if (modelo === "distribuicao") return "Novo lead recebido";
  return "Oportunidade entrou em uma etapa";
}

export function quandoFluxo(f: FluxoIn) {
  const ms = modulosDe(f.aplicacao);
  if (f.modelo === "revisao" || ms.length === 1) return quandoTexto(f.modelo, ms[0]);
  return `${quandoTexto(f.modelo, "comercial")} ou ${quandoTexto(f.modelo, "financeiro").toLowerCase()}`;
}

/** Listas do assistente (GET /orquestracao/fluxos/opcoes) — vazias enquanto carregam ou sem acesso. */
export type Apoio = OpcoesFluxo;

const APOIO_VAZIO: Apoio = {
  pessoas: { comercial: [], financeiro: [], aprovacao_comercial: [], aprovacao_financeira: [] },
  funis: [],
  playbooks: [],
  origens: ["Site", "Evento", "Indicação", "Todas"],
  formas: [
    { id: "alternada", rotulo: "Alternada" },
    { id: "menor_carteira", rotulo: "Menor carteira" },
  ],
  variaveis: ["{{empresa}}", "{{contato}}", "{{oportunidade}}", "{{titulo}}", "{{etapa}}", "{{responsavel}}"],
  prazo_maximo: 30,
  calendario: "Calendário: segunda a sexta, sem feriados configurados (America/Sao_Paulo)",
};

/** Pessoas elegíveis para escolher no ramo (aprovação usa a alçada; o resto, o acesso à área). */
export function pessoasDoRamo(apoio: Apoio, modelo: ModeloFluxo, m: ModuloFluxo): PessoaOpcao[] {
  if (modelo === "aprovacao") return m === "comercial" ? apoio.pessoas.aprovacao_comercial : apoio.pessoas.aprovacao_financeira;
  return apoio.pessoas[m];
}

export function nomePessoa(apoio: Apoio, id: number | null | undefined) {
  if (id == null) return null;
  const todas = [...apoio.pessoas.comercial, ...apoio.pessoas.financeiro, ...apoio.pessoas.aprovacao_comercial, ...apoio.pessoas.aprovacao_financeira];
  return todas.find((p) => p.id === id)?.nome?.split(" ")[0] ?? `Pessoa #${id}`;
}

export function nomeEtapa(apoio: Apoio, funilId: number | null | undefined, etapaId: number | null | undefined) {
  const funil = apoio.funis.find((f) => f.id === funilId);
  const etapa = funil?.etapas.find((e) => e.id === etapaId);
  if (!etapa) return null;
  return apoio.funis.length > 1 && funil ? `${etapa.nome} (${funil.nome})` : etapa.nome;
}

const pct = (v: string | null | undefined) => (v == null || v === "" ? "0" : String(Number(v)).replace(".", ","));

/** Condição do ramo (protótipo `wfRule`). */
export function regraTexto(modelo: ModeloFluxo, modulo: ModuloFluxo, ramo: RamoFluxo | null | undefined, apoio: Apoio) {
  const r = ramo?.regra ?? {};
  if (modelo === "revisao") return "E-mail financeiro não preenchido";
  if (modulo === "financeiro" && modelo === "aprovacao") return `Pagamento maior que ${moeda(r.valor_limite)}`;
  if (modulo === "financeiro") {
    const d = r.atraso_minimo_dias ?? 0;
    return `Saldo em aberto e atraso de pelo menos ${d} ${d === 1 ? "dia" : "dias"}`;
  }
  if (modelo === "aprovacao") return `Desconto maior que ${pct(r.desconto_pct)}%`;
  if (modelo === "distribuicao") return !r.origem || r.origem === "Todas" ? "Todas as origens" : `Origem: ${r.origem}`;
  return `Etapa: ${nomeEtapa(apoio, r.funil_id, r.etapa_id) ?? "a definir"}`;
}

export function responsavelTexto(modelo: ModeloFluxo, ramo: RamoFluxo | null | undefined, apoio: Apoio) {
  if (!ramo) return "—";
  if (modelo === "distribuicao") {
    const nomes = (ramo.participantes ?? []).map((id) => nomePessoa(apoio, id)).filter(Boolean);
    return `${nomes.length ? nomes.join(" e ") : "Sem participantes"} · ${ramo.forma === "menor_carteira" ? "menor carteira" : "alternada"}`;
  }
  if (ramo.responsavel === "registro") return "Responsável do registro";
  return nomePessoa(apoio, ramo.responsavel_id) ?? "A definir";
}

export function prazoTexto(n: number) {
  return n === 0 ? "no mesmo dia" : `em até ${n} ${n === 1 ? "dia útil" : "dias úteis"}`;
}

/** Junta os textos dos dois ramos em "Comercial: … · Financeiro: …" quando o fluxo é Geral. */
export function porRamo(f: FluxoIn, fn: (m: ModuloFluxo, ramo: RamoFluxo | null | undefined) => string) {
  const ms = modulosDe(f.aplicacao);
  if (ms.length === 1) return fn(ms[0], f.config[ms[0]]);
  return ms.map((m) => `${ROTULO_MODULO[m]}: ${fn(m, f.config[m])}`).join(" · ");
}

export function playbookTexto(ramo: RamoFluxo | null | undefined, apoio: Apoio) {
  const p = ramo?.playbook;
  if (!p || p.modo === "nenhum") return "Sem playbook";
  const t = p.modo === "automatico" ? "Automático conforme funil e etapa" : `Roteiro específico: ${apoio.playbooks.find((x) => x.id === p.playbook_id)?.nome ?? "a definir"}`;
  return t + (ramo?.exigir_consulta ? " · consulta obrigatória" : "");
}

/** Fluxo salvo → dados do assistente. Rascunho pode vir com campos faltando: completa com o ramo padrão. */
export function paraEntrada(f: Fluxo): FluxoIn {
  const config: ConfigFluxo = {};
  for (const m of modulosDe(f.aplicacao)) {
    const padrao = ramoPadrao(f.modelo, m);
    const salvo = f.config?.[m];
    config[m] = salvo
      ? { ...padrao, ...salvo, regra: { ...padrao.regra, ...salvo.regra }, tarefa: salvo.tarefa ?? padrao.tarefa, prazo_dias: salvo.prazo_dias ?? padrao.prazo_dias }
      : padrao;
  }
  return { nome: f.nome, modelo: f.modelo, aplicacao: f.aplicacao, config };
}

/** Listas do assistente. Falha silenciosa: a tela segue com listas vazias (o servidor valida tudo). */
export function useApoio(ativo = true): Apoio {
  const q = useQuery({
    queryKey: ["fluxos", "opcoes"],
    queryFn: () => api.get<OpcoesFluxo>("/orquestracao/fluxos/opcoes"),
    staleTime: 60_000,
    enabled: ativo,
    meta: { silencioso: true },
  });
  return q.data ?? APOIO_VAZIO;
}

/** Link do registro de origem de uma execução/tarefa. */
export function linkOrigem(o: { objeto_tipo: string; objeto_id: number; oportunidade_id?: number | null; titulo_direcao?: "receber" | "pagar" | null }) {
  if (o.objeto_tipo === "oportunidade") return { href: `/comercial/oportunidades?id=${o.objeto_id}`, rotulo: "Abrir oportunidade" };
  if (o.objeto_tipo === "proposta")
    return o.oportunidade_id ? { href: `/comercial/oportunidades?id=${o.oportunidade_id}`, rotulo: "Abrir oportunidade da proposta" } : { href: "/comercial/propostas", rotulo: "Abrir propostas" };
  if (o.objeto_tipo === "titulo") return { href: `/financeiro/${o.titulo_direcao === "pagar" ? "pagar" : "receber"}?titulo=${o.objeto_id}`, rotulo: "Abrir título financeiro" };
  if (o.objeto_tipo === "empresa") return { href: `/nucleo/cadastros?id=${o.objeto_id}`, rotulo: "Abrir cadastro" };
  if (o.objeto_tipo === "pessoa") return { href: "/comercial/pessoas", rotulo: "Abrir contato" };
  return null;
}
