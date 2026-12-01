"use client";

import { ModelosProposta } from "@/components/comercial/modelos-proposta";
import { PageHeader } from "@/components/flic/page-header";

export default function ModelosPropostaPage() {
  return (
    <>
      <PageHeader titulo="Modelos de proposta" descricao="Textos, validade e condição padrão. A proposta nasce nas condições comerciais da oportunidade." />
      <ModelosProposta />
    </>
  );
}
