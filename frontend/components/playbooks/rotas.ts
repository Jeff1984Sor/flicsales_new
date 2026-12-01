/**
 * Rotas do roteiro (playbook) usadas pelas telas do Comercial e pelo F-Fluxos — um só lugar, alinhado ao backend
 * (`backend/app/modules/comercial/rotas_playbooks.py`). Todas passam pelo BFF (`api.*` de `lib/api.ts`).
 */
export const ROTAS_PLAYBOOK = {
  catalogo: "/comercial/playbooks",
  playbook: (id: number) => `/comercial/playbooks/${id}`,
  /** GET — card "Playbook da etapa" (abrir não cria nada). */
  daOportunidade: (oportunidadeId: number) => `/comercial/oportunidades/${oportunidadeId}/playbook`,
  /** GET — consultas anteriores (outras etapas e versões). */
  historico: (oportunidadeId: number) => `/comercial/oportunidades/${oportunidadeId}/playbook/historico`,
  /** POST `{oportunidade_id}` ou `{atividade_id}` — obter ou criar a aplicação do contexto. */
  contexto: "/comercial/playbook-aplicacoes/contexto",
  /** GET (obter) · PUT (salvar respostas, critérios e observações com `revisao`). */
  aplicacao: (id: number) => `/comercial/playbook-aplicacoes/${id}`,
  /** POST — confirmar consulta `{origem, revisao, respostas?, criterios_marcados?, observacoes?}`. */
  confirmar: (id: number) => `/comercial/playbook-aplicacoes/${id}/confirmar`,
  /** POST — rascunho da próxima atividade (NÃO salva). */
  proximaAtividade: (id: number) => `/comercial/playbook-aplicacoes/${id}/proxima-atividade`,
  concluirAtividade: (atividadeId: number) => `/comercial/atividades/${atividadeId}/concluir`,
} as const;

/** Mensagem do servidor quando a tarefa exige consulta e ela ainda está pendente. */
export const MSG_CONSULTA_EXIGIDA = "Confirme a consulta ao playbook indicado antes de concluir esta tarefa.";
