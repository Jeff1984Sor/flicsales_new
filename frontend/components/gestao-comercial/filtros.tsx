"use client";

/**
 * Filtros da Gestão comercial: mês de fechamento, responsável e funil. O estado mora na URL (quem usa decide);
 * o mês tem rascunho próprio para não atrapalhar quem digita o ano no campo.
 */
import { useState } from "react";

import { NativeSelect } from "@/components/flic/form";
import { Input } from "@/components/ui/input";
import type { OpcaoGestao } from "@/lib/tipos-gestao-comercial";

const MES_MIN = "2020-01";
const MES_MAX = "2100-12";

export type ChaveFiltro = "mes" | "responsavel_id" | "funil_id";

export const mesValido = (v: string | null): v is string => !!v && /^\d{4}-(0[1-9]|1[0-2])$/.test(v) && v >= MES_MIN && v <= MES_MAX;

export function FiltrosGestao({
  mes,
  responsavelId,
  funilId,
  responsaveis,
  funis,
  onMudar,
}: {
  mes: string;
  responsavelId: string;
  funilId: string;
  responsaveis: OpcaoGestao[];
  funis: OpcaoGestao[];
  onMudar: (chave: ChaveFiltro, valor: string) => void;
}) {
  const [rascunho, setRascunho] = useState(mes);
  const [mesAnterior, setMesAnterior] = useState(mes);
  if (mes !== mesAnterior) {
    setMesAnterior(mes);
    setRascunho(mes);
  }
  return (
    <section aria-label="Filtros" className="card-surface flex flex-wrap items-end gap-x-5 gap-y-3 px-5 py-4">
      <label className="min-w-40 flex-1 text-xs">
        Mês de fechamento
        <Input
          type="month"
          min={MES_MIN}
          max={MES_MAX}
          value={rascunho}
          onChange={(e) => {
            setRascunho(e.target.value);
            if (mesValido(e.target.value)) onMudar("mes", e.target.value);
          }}
          onBlur={() => setRascunho(mes)}
          className="mt-1.5"
        />
      </label>
      <label className="min-w-40 flex-1 text-xs">
        Responsável
        <NativeSelect value={responsavelId} onChange={(e) => onMudar("responsavel_id", e.target.value)} className="mt-1.5">
          <option value="">Toda a equipe</option>
          {responsaveis.map((r) => (
            <option key={r.id} value={r.id}>
              {r.nome}
            </option>
          ))}
        </NativeSelect>
      </label>
      <label className="min-w-40 flex-1 text-xs">
        Funil
        <NativeSelect value={funilId} onChange={(e) => onMudar("funil_id", e.target.value)} className="mt-1.5">
          <option value="">Todos os funis</option>
          {funis.map((f) => (
            <option key={f.id} value={f.id}>
              {f.nome}
            </option>
          ))}
        </NativeSelect>
      </label>
      <p className="text-xs leading-relaxed text-muted lg:max-w-56">
        Valor do contrato em reais.
        <br />
        Recebimentos ficam no Financeiro.
      </p>
    </section>
  );
}
