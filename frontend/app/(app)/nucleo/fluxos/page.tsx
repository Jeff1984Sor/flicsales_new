"use client";

import { Suspense } from "react";

import { TelaFluxos } from "@/components/fluxos/tela-fluxos";

export default function NucleoFluxosPage() {
  return (
    <Suspense>
      <TelaFluxos />
    </Suspense>
  );
}
