import { redirect } from "next/navigation";

/** Transferências foram para o Caixa (30/12/2026). Link antigo → Caixa. */
export default function TransferenciasPage() {
  redirect("/financeiro/caixa");
}
