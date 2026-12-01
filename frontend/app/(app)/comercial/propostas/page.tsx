import { redirect } from "next/navigation";

/** Propostas saíram do menu: nascem nas condições comerciais da oportunidade. Links antigos vão para Oportunidades. */
export default function PropostasPage() {
  redirect("/comercial/oportunidades");
}
