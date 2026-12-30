import { redirect } from "next/navigation";

/** A tela Aprovações saiu (30/12/2026): contas a pagar e descontos não passam mais por aprovação. Link antigo → A pagar. */
export default function AprovacoesPage() {
  redirect("/financeiro/pagar");
}
