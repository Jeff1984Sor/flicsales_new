import { Suspense } from "react";

import { TelaGestaoComercial } from "@/components/gestao-comercial/tela-gestao";

/** Gestão comercial (visão do gestor). Os filtros ficam na URL: `?mes=&responsavel_id=&funil_id=`. */
export default function GestaoComercialPage() {
  return (
    <Suspense>
      <TelaGestaoComercial />
    </Suspense>
  );
}
