"use client";

/**
 * GanhoDrawer — "Revisar fechamento" (protótipo `winForm`/`confirmWin`): prepara recebíveis em RASCUNHO e leva a
 * Financeiro › A receber. Não registra pagamento nem movimenta o caixa.
 * PerdaModal — modal "Motivo de perda" (motivo da lista + anotação livre). Nada é excluído.
 */
import { useMutation } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { CampoDrawer, Drawer } from "@/components/flic/drawer";
import { NativeSelect } from "@/components/flic/form";
import { FormDialog } from "@/components/flic/form-dialog";
import { notificar } from "@/components/flic/toast";
import { useOpcoesLista } from "@/components/governanca/opcoes-lista";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { hojeISO } from "@/lib/format";
import type { GanhoOut, Oportunidade, PerderEntrada } from "@/lib/tipos-comercial";

import { CampoEmpresa, empresaDoTexto, lerForm, nulo, useInvalidarComercial, useOpcoes } from "./dados";

function somarDias(iso: string, dias: number) {
  const [a, m, d] = iso.split("-").map(Number);
  const dt = new Date(Date.UTC(a, m - 1, d + dias));
  return dt.toISOString().slice(0, 10);
}

export function GanhoDrawer({ oportunidade: o, aberto, onFechar }: { oportunidade: Oportunidade | null; aberto: boolean; onFechar: () => void }) {
  const router = useRouter();
  const { data: opcoes } = useOpcoes();
  const invalidar = useInvalidarComercial();
  const ganhar = useMutation({
    mutationFn: (corpo: Record<string, unknown>) => api.post<GanhoOut>(`/comercial/oportunidades/${o?.id}/ganhar`, corpo),
    onSuccess: (r) => {
      invalidar();
      notificar(r.mensagem || "Venda ganha. Revise os recebíveis antes de confirmar.");
      onFechar();
      router.push("/financeiro/receber");
    },
  });

  function enviar(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = lerForm(e.currentTarget);
    if (!f.empresa.trim()) {
      notificar("Informe a empresa para preparar os recebíveis.");
      return;
    }
    ganhar.mutate({
      ...empresaDoTexto(f.empresa, opcoes?.empresas ?? []),
      valor: f.valor,
      condicao: f.condicao,
      primeiro_vencimento: nulo(f.primeiro_vencimento),
    });
  }

  return (
    <Drawer aberto={aberto && !!o} onFechar={onFechar} titulo="Revisar fechamento" descricao={o ? `${o.empresa_nome ?? "Empresa a definir"} · ${o.titulo}` : undefined}>
      {aberto && o && (
        <form onSubmit={enviar}>
          <CampoDrawer rotulo="Empresa" obrigatorio>
            <CampoEmpresa empresas={opcoes?.empresas} defaultValue={o.empresa_nome} required />
          </CampoDrawer>
          <CampoDrawer rotulo="Valor do contrato acordado (R$)" obrigatorio>
            <Input name="valor" type="number" min="0.01" step="0.01" required defaultValue={Number(o.valor_contrato) || ""} />
          </CampoDrawer>
          <CampoDrawer rotulo="Condição comercial">
            <NativeSelect name="condicao" defaultValue="Parcela única">
              {(opcoes?.condicoes_ganho ?? ["Parcela única", "2 parcelas iguais"]).map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </NativeSelect>
          </CampoDrawer>
          <CampoDrawer rotulo="Primeiro vencimento" obrigatorio>
            <Input name="primeiro_vencimento" type="date" required defaultValue={somarDias(hojeISO(), 10)} />
          </CampoDrawer>
          <div className="mt-5 rounded-[8px] border border-electric/20 bg-electric/5 p-4 text-sm leading-relaxed">
            O fechamento prepara recebíveis em rascunho. Ele não registra pagamento nem movimenta o caixa.
          </div>
          <Button type="submit" className="mt-5" disabled={ganhar.isPending}>
            {ganhar.isPending && <Loader2 className="animate-spin" />}
            Confirmar venda e preparar recebíveis
          </Button>
        </form>
      )}
    </Drawer>
  );
}

/**
 * PerdaModal — "Marcar como perdido": modal "Motivo de perda" com a lista de motivos (Governança de ajustes, ativos)
 * obrigatória + Anotação livre (opcional) → `POST …/perder {motivo, observacao}`. Nada é excluído.
 * Sem lista cadastrada, o motivo vira texto livre.
 */
export function PerdaModal({
  oportunidade: o,
  aberto,
  onFechar,
  aoPerder,
}: {
  oportunidade: Oportunidade | null;
  aberto: boolean;
  onFechar: () => void;
  aoPerder?: () => void;
}) {
  const invalidar = useInvalidarComercial();
  const { opcoes: motivos } = useOpcoesLista("motivo_perda");
  const [motivo, setMotivo] = useState("");
  const [observacao, setObservacao] = useState("");
  const comLista = motivos.length > 0;
  const fechar = () => {
    setMotivo("");
    setObservacao("");
    onFechar();
  };
  const perder = useMutation({
    mutationFn: (corpo: PerderEntrada) => api.post<Oportunidade>(`/comercial/oportunidades/${o?.id}/perder`, corpo),
    onSuccess: () => {
      invalidar();
      notificar("Oportunidade encerrada como perdida. O histórico foi mantido.");
      aoPerder?.();
      fechar();
    },
  });

  return (
    <FormDialog
      open={aberto && !!o}
      onOpenChange={(v) => !v && fechar()}
      titulo="Motivo de perda"
      descricao="Escolha um motivo de perda para esta negociação."
      rotuloSalvar="Marcar perda"
      salvando={perder.isPending}
      onSubmit={(e) => {
        e.preventDefault();
        if (!motivo.trim()) {
          notificar(comLista ? "Escolha o motivo da perda" : "Descreva o motivo da perda");
          return;
        }
        perder.mutate({ motivo: motivo.trim(), observacao: nulo(observacao) });
      }}
    >
      <CampoDrawer rotulo="Motivo de perda" obrigatorio>
        {comLista ? (
          <NativeSelect value={motivo} onChange={(e) => setMotivo(e.target.value)} required>
            <option value="">Selecione um motivo</option>
            {motivos.map((m) => (
              <option key={m.id} value={m.nome}>
                {m.nome}
              </option>
            ))}
          </NativeSelect>
        ) : (
          <Input value={motivo} onChange={(e) => setMotivo(e.target.value)} maxLength={200} required />
        )}
      </CampoDrawer>
      <CampoDrawer rotulo="Anotação">
        <Textarea value={observacao} onChange={(e) => setObservacao(e.target.value)} maxLength={2000} rows={4} />
      </CampoDrawer>
      <p className="mt-4 text-xs text-muted">Nada é excluído: a oportunidade fica encerrada, com histórico, e pode ser reaberta.</p>
    </FormDialog>
  );
}
