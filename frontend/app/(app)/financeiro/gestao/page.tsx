"use client";

/** Financeiro › Gestão financeira (protótipo): KPIs da carteira, fila de decisões, compromissos de cobrança e
 *  "Conferir o resultado". Dados de GET /financeiro/gestao (mesmo escopo de perfil do Hoje). */
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { CHAVE, Limite, ROTULO_SIT_COBRANCA } from "@/components/financeiro/comum";
import { DetalheTitulo } from "@/components/financeiro/detalhe-titulo";
import { FormCobranca } from "@/components/financeiro/form-cobranca";
import { KpiCard, Metricas } from "@/components/flic/kpi-card";
import { PageHeader } from "@/components/flic/page-header";
import { Painel } from "@/components/flic/painel";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data, moeda } from "@/lib/format";
import type { Cobranca, GestaoFinanceira } from "@/lib/tipos-financeiro";

function Item({ titulo, linhas, acao }: { titulo: string; linhas: React.ReactNode[]; acao?: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 border-t border-line py-4 first:border-t-0 first:pt-0 last:pb-0">
      <div className="min-w-0 space-y-1.5">
        <p className="font-semibold">{titulo}</p>
        {linhas.map((l, i) => (
          <p key={i} className="text-sm text-muted">
            {l}
          </p>
        ))}
      </div>
      {acao}
    </div>
  );
}

export default function FinanceiroGestaoPage() {
  const router = useRouter();
  const { podeVer } = useAuth();
  const [titulo, setTitulo] = useState<number | null>(null);
  const [cobranca, setCobranca] = useState<Cobranca | null>(null);
  const { data: g, isPending } = useQuery({ queryKey: [CHAVE, "gestao"], queryFn: () => api.get<GestaoFinanceira>("/financeiro/gestao") });

  const resultado: [string, string, string][] = [
    ["Abrir caixa", "/financeiro/caixa", "financeiro.caixa"],
    ["Ver baixas e estornos", "/financeiro/baixas", "financeiro.baixas"],
    ["Configurar recorrências", "/financeiro/recorrencias", "financeiro.recorrencias"],
  ];

  return (
    <>
      <PageHeader titulo="Gestão financeira" descricao="Revise recebimentos, pagamentos, compromissos e o efeito das suas decisões." />

      <Metricas>
        <KpiCard rotulo="Recebíveis abertos" carregando={isPending} valor={g && moeda(g.recebiveis_abertos.valor)} detalhe={g?.recebiveis_abertos.detalhe} formula={g?.recebiveis_abertos.formula} />
        <KpiCard rotulo="Vencidos" tom={g && g.vencidos_qtd > 0 ? "atencao" : "padrao"} carregando={isPending} valor={g && moeda(g.vencidos.valor)} detalhe={g?.vencidos.detalhe} formula={g?.vencidos.formula} />
        {(isPending || g?.pagamentos_pendentes) && (
          <KpiCard rotulo="Pagamentos pendentes" carregando={isPending} valor={g?.pagamentos_pendentes && moeda(g.pagamentos_pendentes.valor)} detalhe={g?.pagamentos_pendentes?.detalhe} formula={g?.pagamentos_pendentes?.formula} />
        )}
        {(isPending || g?.saldo_gerencial) && (
          <KpiCard rotulo="Saldo gerencial" carregando={isPending} valor={g?.saldo_gerencial && moeda(g.saldo_gerencial.valor)} detalhe={g?.saldo_gerencial?.detalhe} formula={g?.saldo_gerencial?.formula} />
        )}
      </Metricas>

      <div className="mb-[22px] grid gap-[22px] min-[1100px]:grid-cols-2">
        <Painel titulo="Fila de decisões">
          {isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : !g?.decisoes.length ? (
            <p className="text-sm text-muted">Nada pede decisão agora: sem vencidos, rascunhos ou pagamentos aguardando aprovação.</p>
          ) : (
            g.decisoes.map((d) => (
              <Item
                key={`${d.tipo}-${d.titulo_id}`}
                titulo={d.empresa_nome}
                linhas={[
                  <>
                    <span className="font-mono">{moeda(d.valor)}</span>
                    {d.tipo === "aprovacao" ? ` · ${d.texto.toLowerCase()}` : d.vencimento ? ` · vencimento ${data(d.vencimento)}` : ""}
                  </>,
                  ...(d.tipo === "aprovacao" ? [] : [d.texto]),
                ]}
                acao={
                  <Button variant="outline" size="sm" className="shrink-0" onClick={() => setTitulo(d.titulo_id)}>
                    {d.acao}
                  </Button>
                }
              />
            ))
          )}
        </Painel>

        {(isPending || g?.compromissos) && (
          <Painel titulo="Compromissos de cobrança">
            {isPending ? (
              <Skeleton className="h-24 w-full" />
            ) : !g?.compromissos?.length ? (
              <p className="text-sm text-muted">Nenhuma cobrança ou acordo em acompanhamento.</p>
            ) : (
              g.compromissos.map((c) => (
                <Item
                  key={c.id}
                  titulo={c.assunto}
                  linhas={[
                    `${ROTULO_SIT_COBRANCA[c.situacao]}${c.responsavel_nome ? ` · responsável ${c.responsavel_nome}` : ""}`,
                    ...(c.data_prometida || c.valor_prometido
                      ? [
                          <>
                            {c.data_prometida ? `Promessa para ${data(c.data_prometida)}` : "Promessa"}
                            {c.valor_prometido ? <span className="font-mono"> · {moeda(c.valor_prometido)}</span> : null}
                          </>,
                        ]
                      : c.proximo_contato
                        ? [`Próximo contato em ${data(c.proximo_contato)}`]
                        : []),
                    c.situacao === "promessa_pagamento" ? "A promessa não baixa o saldo." : `${c.empresa_nome} · ${c.titulo_descricao}`,
                  ]}
                  acao={
                    <Button variant="outline" size="sm" className="shrink-0" onClick={() => setCobranca(c)}>
                      Revisar acordo
                    </Button>
                  }
                />
              ))
            )}
          </Painel>
        )}
      </div>

      <Painel titulo="Conferir o resultado">
        <p>
          Registrar uma baixa altera o saldo do título e o caixa. Estornar preserva o movimento original e reabre o saldo. Transferências não são receita nem
          despesa.
        </p>
        <div className="mt-4 flex flex-wrap gap-2">
          {resultado
            .filter(([, , recurso]) => podeVer(recurso))
            .map(([rotulo, href]) => (
              <Button key={href} variant="outline" onClick={() => router.push(href)}>
                {rotulo}
              </Button>
            ))}
        </div>
      </Painel>
      {g && <Limite className="mt-4">{g.limites.join(" ")}</Limite>}

      <DetalheTitulo id={titulo} onFechar={() => setTitulo(null)} />
      <FormCobranca aberto={cobranca != null} onFechar={() => setCobranca(null)} cobranca={cobranca} />
    </>
  );
}
