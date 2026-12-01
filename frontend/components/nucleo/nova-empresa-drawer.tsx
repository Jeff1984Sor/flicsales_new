"use client";

/**
 * NovaEmpresaDrawer — cadastro COMPLETO de empresa (o mesmo formulário de Núcleo › Cadastros mestres), para abrir de
 * qualquer tela (ex.: "+ Empresa" na oportunidade). Ao salvar, a empresa já aparece em Cadastros mestres e
 * `onCriada` recebe o registro salvo (use `empresa.id` para selecioná-la).
 *
 * Props:
 *  - `aberto: boolean`  `onFechar: () => void`
 *  - `onCriada?: (empresa: EmpresaDetalhe) => void`
 *  - `nomeInicial?: string`        pré-preenche o nome (ex.: o termo digitado na busca)
 *  - `empresaId?: number | null`   abre uma empresa existente para editar (padrão: nova)
 */
import { DrawerEmpresa } from "@/components/cadastros/drawer-empresa";
import type { EmpresaDetalhe } from "@/lib/tipos-nucleo";

export function NovaEmpresaDrawer({
  aberto,
  onFechar,
  onCriada,
  nomeInicial,
  empresaId = null,
}: {
  aberto: boolean;
  onFechar: () => void;
  onCriada?: (empresa: EmpresaDetalhe) => void;
  nomeInicial?: string;
  empresaId?: number | null;
}) {
  return <DrawerEmpresa aberto={aberto} onFechar={onFechar} empresaId={empresaId} nomeInicial={nomeInicial} onSalva={onCriada} />;
}
