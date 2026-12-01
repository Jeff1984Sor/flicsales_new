"use client";

/**
 * RoteiroDaTarefa (T07) — bloco "Roteiro de apoio à tarefa" na ficha da atividade: roteiro atribuído (etapa, versão),
 * situação da consulta, exigência para concluir, fluxo de trabalho de origem e o botão para abrir o roteiro (T06).
 * Sem roteiro nem fluxo, não renderiza nada.
 *
 * Props: `atividade: Atividade`.
 */
import { useState } from "react";

import { Etiqueta } from "@/components/flic/etiqueta";
import { Button } from "@/components/ui/button";
import { dataHora } from "@/lib/format";
import type { Atividade } from "@/lib/tipos-comercial";

import { ConsultaPlaybook } from "./consulta-playbook";

/** A tarefa tem roteiro atribuído (versão ou aplicação). */
export const temRoteiro = (a: Atividade) => !!(a.playbook_versao_id || a.playbook_aplicacao_id);

export function RoteiroDaTarefa({ atividade: a }: { atividade: Atividade }) {
  const [aberto, setAberto] = useState(false);
  const roteiro = temRoteiro(a);
  if (!roteiro && !a.fluxo_execucao_id) return null;
  const confirmada = a.consulta_situacao === "confirmada";
  return (
    <section className="mb-5 rounded-[9px] border border-electric/30 border-l-4 border-l-electric bg-tint p-4" aria-label="Roteiro de apoio à tarefa">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="eyebrow">Roteiro de apoio à tarefa</span>
        {roteiro && <Etiqueta tom={confirmada ? "green" : "amber"}>{confirmada ? "Consulta confirmada" : "Consulta pendente"}</Etiqueta>}
      </div>
      {roteiro ? (
        <>
          <h3 className="mt-2 text-base font-bold">{a.playbook_nome ?? "Playbook da etapa"}</h3>
          <p className="text-sm text-muted">
            {a.playbook_etapa_nome ?? "Etapa"} · versão <span className="num">{a.playbook_versao ?? 1}</span>
            {a.playbook_original ? " · orientação original da tarefa" : ""}
          </p>
          <p className="mt-2 text-sm">
            {confirmada
              ? `Consulta confirmada por ${a.consulta_confirmada_por_nome ?? "—"}${a.consulta_confirmada_em ? ` em ${dataHora(a.consulta_confirmada_em)}` : ""}.`
              : a.exige_consulta
                ? "Confirme a consulta antes de concluir esta tarefa."
                : "Consulta disponível para orientar a execução."}
          </p>
        </>
      ) : (
        <p className="mt-2 text-sm text-muted">Sem roteiro de apoio atribuído a esta tarefa.</p>
      )}
      {a.fluxo_execucao_id && (
        <p className="mt-2 border-t border-electric/20 pt-2 text-[13px] text-muted">
          Workflow: <strong className="text-ink">{a.fluxo_nome ?? "Fluxo de trabalho"}</strong>
          {a.fluxo_versao ? (
            <>
              {" "}
              · versão <span className="num">{a.fluxo_versao}</span>
            </>
          ) : null}{" "}
          · execução <span className="num">#{a.fluxo_execucao_id}</span>
        </p>
      )}
      {a.status === "concluida" && (
        <p className="mt-2 text-[13px] text-muted">
          Concluída{a.concluida_por_nome ? ` por ${a.concluida_por_nome}` : ""}
          {a.concluida_em ? ` em ${dataHora(a.concluida_em)}` : ""}.
        </p>
      )}
      {roteiro && (
        <Button size="sm" className="mt-3" onClick={() => setAberto(true)}>
          Consultar roteiro da tarefa
        </Button>
      )}
      <ConsultaPlaybook aberto={aberto} aplicacaoId={a.playbook_aplicacao_id ?? null} atividadeId={a.id} onFechar={() => setAberto(false)} />
    </section>
  );
}
