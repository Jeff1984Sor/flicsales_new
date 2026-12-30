"use client";

/** Transferências dentro do Caixa (a tela própria saiu em 30/12/2026): lista paginada, exportar CSV e detalhe com
 *  anexos. "+ Transferência" fica no cabeçalho do Caixa (FormTransferencia). */
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ArrowLeftRight } from "lucide-react";
import { useState } from "react";

import { Anexos } from "@/components/flic/anexos";
import { BarraFiltros } from "@/components/flic/barra-filtros";
import { DataTable, type Coluna } from "@/components/flic/data-table";
import { Dinheiro } from "@/components/flic/dinheiro";
import { Drawer } from "@/components/flic/drawer";
import { api } from "@/lib/api";
import { data } from "@/lib/format";
import type { Transferencia } from "@/lib/tipos-financeiro";
import type { Pagina } from "@/lib/types";

import { CHAVE, Limite } from "./comum";

const COLUNAS: Coluna<Transferencia>[] = [
  { id: "data", titulo: "Data", celula: (t) => <span className="num">{data(t.data)}</span> },
  { id: "origem", titulo: "Origem", celula: (t) => t.conta_origem_nome },
  { id: "destino", titulo: "Destino", celula: (t) => t.conta_destino_nome },
  { id: "desc", titulo: "Descrição", celula: (t) => <span className="text-muted">{t.descricao ?? "—"}</span> },
  { id: "valor", titulo: "Valor", alinhar: "direita", celula: (t) => <Dinheiro valor={t.valor} /> },
];

const POR_PAGINA = 20;

export function TransferenciasDoCaixa() {
  const [sel, setSel] = useState<Transferencia | null>(null);
  const [pagina, setPagina] = useState(1);
  const lista = useQuery({
    queryKey: [CHAVE, "transferencias", pagina],
    queryFn: () => api.get<Pagina<Transferencia>>("/financeiro/transferencias", { pagina, por_pagina: POR_PAGINA }),
    placeholderData: keepPreviousData,
  });
  return (
    <>
      <h2 className="mt-8 mb-3 text-[15px] font-semibold">Transferências entre contas</h2>
      <BarraFiltros
        exportar={{
          nome: "transferencias",
          linhas: lista.data?.itens ?? [],
          colunas: [
            { titulo: "Data", valor: (t) => data(t.data) },
            { titulo: "Origem", valor: (t) => t.conta_origem_nome },
            { titulo: "Destino", valor: (t) => t.conta_destino_nome },
            { titulo: "Valor", valor: (t) => t.valor.replace(".", ",") },
            { titulo: "Descrição", valor: (t) => t.descricao },
          ],
        }}
      />
      <DataTable
        colunas={COLUNAS}
        linhas={lista.data?.itens}
        chave={(t) => t.id}
        onLinha={setSel}
        carregando={lista.isPending}
        vazio={{ icone: ArrowLeftRight, titulo: "Nenhuma transferência registrada.", descricao: "Transferências entre contas não são receita nem despesa." }}
        paginacao={lista.data ? { pagina, porPagina: POR_PAGINA, total: lista.data.total, onChange: setPagina } : undefined}
      />
      <Limite>Registro entre contas, sem envio de dinheiro. Não altera receita ou despesa.</Limite>
      <Drawer
        aberto={!!sel}
        onFechar={() => setSel(null)}
        rotulo="CAIXA / TRANSFERÊNCIA"
        titulo={sel ? `${sel.conta_origem_nome} → ${sel.conta_destino_nome}` : undefined}
        descricao={sel ? data(sel.data) : undefined}
      >
        {sel && (
          <>
            <p className="text-[29px] font-bold">
              <Dinheiro valor={sel.valor} />
            </p>
            {sel.descricao && <p className="mt-2 text-sm text-muted">{sel.descricao}</p>}
            <Anexos objeto="transferencia" id={sel.id} className="mt-6" />
          </>
        )}
      </Drawer>
    </>
  );
}
