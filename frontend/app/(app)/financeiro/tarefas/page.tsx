"use client";

import { Suspense } from "react";

import { TelaTarefasFinanceiro } from "@/components/fluxos/tela-tarefas-financeiro";

export default function FinanceiroTarefasPage() {
  return (
    <Suspense>
      <TelaTarefasFinanceiro />
    </Suspense>
  );
}
