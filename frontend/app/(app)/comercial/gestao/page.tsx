import { redirect } from "next/navigation";

/** "Gestão comercial" saiu do menu: a rota antiga leva às Oportunidades (modelos de proposta ficam em Propostas). */
export default function GestaoComercialPage() {
  redirect("/comercial/oportunidades");
}
