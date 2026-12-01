"use client";

/**
 * useConcluirAtividade — concluir uma atividade do Comercial. Se a tarefa exige consulta ao roteiro e ela ainda está
 * pendente, o servidor recusa (400) e o roteiro da tarefa abre com a mensagem; após confirmar, o usuário conclui de novo.
 *
 * Uso: `const { concluir, pendente, painel } = useConcluirAtividade();` → `concluir(a)` e renderize `{painel}`.
 */
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { useInvalidarComercial } from "@/components/comercial/dados";
import { notificar } from "@/components/flic/toast";
import { ApiError, api } from "@/lib/api";
import type { Atividade } from "@/lib/tipos-comercial";

import { ConsultaPlaybook } from "./consulta-playbook";
import { MSG_CONSULTA_EXIGIDA, ROTAS_PLAYBOOK } from "./rotas";
import { temRoteiro } from "./roteiro-tarefa";

export function useConcluirAtividade() {
  const invalidar = useInvalidarComercial();
  const [roteiro, setRoteiro] = useState<{ atividadeId: number; aplicacaoId: number | null; mensagem: string } | null>(null);
  const m = useMutation({
    mutationFn: (a: Atividade) => api.post<Atividade>(ROTAS_PLAYBOOK.concluirAtividade(a.id), {}),
    meta: { silencioso: true },
    onSuccess: (a) => {
      invalidar();
      notificar(`Concluída: ${a.assunto}`);
    },
    onError: (e, a) => {
      const msg = e instanceof Error ? e.message : MSG_CONSULTA_EXIGIDA;
      notificar(msg);
      const consulta = msg === MSG_CONSULTA_EXIGIDA || /consulta ao playbook/i.test(msg);
      if (e instanceof ApiError && e.status === 400 && (consulta || (a.exige_consulta && temRoteiro(a)))) {
        setRoteiro({ atividadeId: a.id, aplicacaoId: a.playbook_aplicacao_id ?? null, mensagem: msg });
      }
    },
  });
  const painel = (
    <ConsultaPlaybook
      aberto={!!roteiro}
      aplicacaoId={roteiro?.aplicacaoId ?? null}
      atividadeId={roteiro?.atividadeId ?? null} mensagem={roteiro?.mensagem ?? null} onFechar={() => setRoteiro(null)} />
  );
  return { concluir: m.mutate, pendente: m.isPending, painel };
}
