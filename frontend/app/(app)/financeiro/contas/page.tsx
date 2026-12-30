import { redirect } from "next/navigation";

/** Contas financeiras foram para o Caixa (30/12/2026). Link antigo (inclusive ?id=) abre o Caixa com a conta. */
export default async function ContasPage({ searchParams }: { searchParams: Promise<{ id?: string }> }) {
  const { id } = await searchParams;
  redirect(id && /^\d+$/.test(id) ? `/financeiro/caixa?id=${id}` : "/financeiro/caixa");
}
