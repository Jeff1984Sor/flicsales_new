"use client";

/**
 * NovaPessoaDrawer — cadastro COMPLETO de pessoa/contato (o mesmo formulário de Núcleo › Cadastros mestres), para abrir
 * de qualquer tela (ex.: "+ Contato" na oportunidade). Ao salvar, a pessoa já aparece em Cadastros mestres e
 * `onCriada` recebe o registro salvo (use `pessoa.id` para associá-la).
 *
 * Props:
 *  - `aberto: boolean`  `onFechar: () => void`
 *  - `onCriada?: (pessoa: Pessoa) => void`
 *  - `empresaId?: number | null`   já vincula a nova pessoa a esta empresa (o usuário pode trocar)
 */
import { DrawerPessoa } from "@/components/cadastros/drawer-pessoa";
import type { Pessoa } from "@/lib/tipos-nucleo";

export function NovaPessoaDrawer({
  aberto,
  onFechar,
  onCriada,
  empresaId = null,
}: {
  aberto: boolean;
  onFechar: () => void;
  onCriada?: (pessoa: Pessoa) => void;
  empresaId?: number | null;
}) {
  return <DrawerPessoa aberto={aberto} onFechar={onFechar} pessoaId={null} empresaIdInicial={empresaId} onSalva={onCriada} />;
}
