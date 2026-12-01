"use client";

/**
 * usePrepararProximaAtividade — "Preparar próxima atividade" a partir de uma aplicação do roteiro: pede ao servidor o
 * rascunho (assunto = próxima ação sugerida, responsável do negócio, empresa, oportunidade, objetivo; reunião com data,
 * início, fim e fuso) e abre o formulário de atividade PREENCHIDO. Nada é salvo até o clique em "Salvar atividade".
 *
 * Uso: `const { preparar, pendente, painel } = usePrepararProximaAtividade();`
 *      `preparar({ aplicacaoId, rotulo: "Discovery consultivo · v1", reserva })` e renderize `{painel}`.
 *  - `reserva?: () => RascunhoAtividade`  rascunho local se o servidor ainda não tiver a rota (404)
 */
import { useMutation } from "@tanstack/react-query";
import { BookOpenCheck } from "lucide-react";
import { useState } from "react";

import { AtividadeForm } from "@/components/comercial/atividade-form";
import { ApiError, api } from "@/lib/api";
import type { RascunhoAtividade } from "@/lib/tipos-comercial";

import { ROTAS_PLAYBOOK } from "./rotas";

type Pedido = { aplicacaoId: number; rotulo: string; reserva?: () => RascunhoAtividade };

export function usePrepararProximaAtividade() {
  const [aberto, setAberto] = useState<{ rascunho: RascunhoAtividade; rotulo: string } | null>(null);
  const m = useMutation({
    mutationFn: async (p: Pedido) => {
      try {
        return { rascunho: await api.post<RascunhoAtividade>(ROTAS_PLAYBOOK.proximaAtividade(p.aplicacaoId), {}), rotulo: p.rotulo };
      } catch (e) {
        if (e instanceof ApiError && e.status === 404 && p.reserva) return { rascunho: p.reserva(), rotulo: p.rotulo };
        throw e;
      }
    },
    onSuccess: setAberto,
  });
  const painel = (
    <AtividadeForm
      aberto={!!aberto}
      onFechar={() => setAberto(null)}
      inicial={aberto?.rascunho}
      titulo="Preparar próxima atividade"
      aviso={
        <>
          <BookOpenCheck className="mr-1.5 inline size-4 text-primary" aria-hidden />
          Atividade preparada a partir do playbook {aberto?.rotulo}. Confira responsável, data e horário antes de salvar.
          {aberto?.rascunho.aviso && <span className="mt-1 block text-amber-ink">{aberto.rascunho.aviso}</span>}
        </>
      }
    />
  );
  return { preparar: m.mutate, pendente: m.isPending, painel };
}
