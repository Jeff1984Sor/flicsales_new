"use client";

/** Financeiro › Caixa: saldo por conta, projeção e limites; Transferir entre contas. Desde 30/12/2026 também é a
 *  casa das Contas financeiras (cadastro, importar planilha, filtros, exportar CSV, editar/inativar e anexos) e das
 *  Transferências (lista, exportar, detalhe com anexos e "+ Transferência"). */
import { useQuery } from "@tanstack/react-query";
import { Suspense, useMemo, useState } from "react";

import { BotaoImportarPlanilha, ContasDoCaixa, useIdDaUrl } from "@/components/cadastros";
import { CHAVE } from "@/components/financeiro/comum";
import { FormTransferencia } from "@/components/financeiro/form-transferencia";
import { TransferenciasDoCaixa } from "@/components/financeiro/transferencias-caixa";
import { VisaoCaixa } from "@/components/financeiro/visao-caixa";
import { useAtalhoNovo } from "@/components/flic/eventos";
import { PageHeader } from "@/components/flic/page-header";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Caixa } from "@/lib/tipos-financeiro";

function TelaCaixa() {
  const { pode } = useAuth();
  const idConta = useIdDaUrl();
  const [transferir, setTransferir] = useState(false);
  const [novaConta, setNovaConta] = useState(false);
  const podeTransferir = pode("financeiro.caixa.editar");
  const podeContas = pode("financeiro.cadastros.editar");
  useAtalhoNovo(() => (podeContas ? setNovaConta(true) : podeTransferir && setTransferir(true)));
  const { data, isPending } = useQuery({ queryKey: [CHAVE, "caixa"], queryFn: () => api.get<Caixa>("/financeiro/caixa") });
  const saldos = useMemo(() => Object.fromEntries((data?.contas ?? []).map((c) => [c.id, c.saldo_atual])), [data]);
  return (
    <>
      <PageHeader
        titulo="Caixa"
        descricao="Contas, transferências, saldos informados e projeção calculados a partir dos registros."
        acoes={
          <>
            <BotaoImportarPlanilha objeto="contas" />
            {podeTransferir && (
              <Button variant="outline" onClick={() => setTransferir(true)}>
                + Transferência
              </Button>
            )}
          </>
        }
        acao={podeContas ? <Button onClick={() => setNovaConta(true)}>+ Nova conta</Button> : undefined}
      />
      <VisaoCaixa caixa={data} carregando={isPending} semContas>
        <ContasDoCaixa key={idConta ?? 0} saldos={saldos} idInicial={idConta} novo={novaConta} onFecharNovo={() => setNovaConta(false)} />
      </VisaoCaixa>
      <TransferenciasDoCaixa />
      <FormTransferencia aberto={transferir} onFechar={() => setTransferir(false)} />
    </>
  );
}

export default function FinanceiroCaixaPage() {
  return (
    <Suspense>
      <TelaCaixa />
    </Suspense>
  );
}
