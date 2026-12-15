"use client";

/**
 * TelaGestaoComercial — visão do gestor: resultado do mês diante da meta, negócios que pedem decisão e plano da equipe.
 * Os números vêm calculados do servidor (GET /comercial/gestao), já no escopo de quem está logado.
 */
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChartNoAxesCombined } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";

import { CHAVE } from "@/components/comercial/dados";
import { OportunidadeDrawer } from "@/components/comercial/oportunidade-drawer";
import { Dinheiro } from "@/components/flic/dinheiro";
import { EmptyState } from "@/components/flic/empty-state";
import { Insight } from "@/components/flic/insight";
import { KpiCard, Metricas } from "@/components/flic/kpi-card";
import { PageHeader } from "@/components/flic/page-header";
import { GradePaineis } from "@/components/flic/painel";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { hojeISO } from "@/lib/format";
import type { GestaoComercial, NegocioGestao, PessoaGestao } from "@/lib/tipos-gestao-comercial";
import { cn } from "@/lib/utils";

import { CalculoDrawer, DecisaoDrawer, MetasDrawer, PessoaDrawer } from "./drawers";
import { type ChaveFiltro, FiltrosGestao, mesValido } from "./filtros";
import { ComoCalcula, PainelDecisoes, PainelEquipe, PainelFunil, PainelMeta, PainelPlano } from "./paineis";
import { mesPorExtenso } from "./partes";

type PainelAberto = { tipo: "decisao"; id: number } | { tipo: "pessoa"; id: number } | { tipo: "calculo" } | { tipo: "metas" };

// o número acompanha a largura do cartão: valor em reais não aparece cortado em tela estreita
const CARTAO = "@container";
const VALOR = "text-[clamp(12px,11cqi,29px)]";

const idValido = (v: string | null) => (v && /^[1-9]\d*$/.test(v) ? v : "");

export function TelaGestaoComercial() {
  const { podeVer } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const pMes = params.get("mes");
  const mes = mesValido(pMes) ? pMes : undefined;
  const responsavelId = idValido(params.get("responsavel_id"));
  const funilId = idValido(params.get("funil_id"));

  const [painel, setPainel] = useState<PainelAberto | null>(null);
  const [aberta, setAberta] = useState<number | null>(null);
  const fechar = useCallback(() => setPainel(null), []);
  const fecharOportunidade = useCallback(() => setAberta(null), []);

  const {
    data: d,
    error,
    isFetching,
    isPlaceholderData,
    refetch,
  } = useQuery({
    queryKey: [CHAVE, "gestao", mes ?? "", responsavelId, funilId],
    queryFn: () => api.get<GestaoComercial>("/comercial/gestao", { mes, responsavel_id: responsavelId, funil_id: funilId }),
    placeholderData: keepPreviousData,
    meta: { silencioso: true },
  });

  const mudarFiltro = (chave: ChaveFiltro, valor: string) => {
    const novo = new URLSearchParams(params.toString());
    if (valor) novo.set(chave, valor);
    else novo.delete(chave);
    const qs = novo.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  };

  const abrirNegocio = podeVer("comercial.oportunidades") ? setAberta : undefined;
  const decidir = d?.pode.acao ? (n: NegocioGestao) => setPainel({ tipo: "decisao", id: n.id }) : undefined;
  const apoiar = (p: PessoaGestao) => setPainel({ tipo: "pessoa", id: p.responsavel_id });
  const temFiltro = !!(mes || responsavelId || funilId);

  return (
    <>
      <div className="eyebrow mb-2">VISÃO DO GESTOR</div>
      <PageHeader
        titulo="Gestão comercial"
        descricao="Entenda o resultado. Priorize os negócios. Apoie sua equipe."
        acao={d?.pode.metas && <Button onClick={() => setPainel({ tipo: "metas" })}>Editar metas</Button>}
      />
      <FiltrosGestao
        mes={mes ?? d?.mes ?? hojeISO().slice(0, 7)}
        responsavelId={responsavelId}
        funilId={funilId}
        responsaveis={d?.responsaveis ?? []}
        funis={d?.funis ?? []}
        onMudar={mudarFiltro}
      />

      {d ? (
        <div aria-busy={isPlaceholderData} className={cn("transition-opacity", isPlaceholderData && "pointer-events-none opacity-60")}>
          <Metricas>
            <KpiCard
              className={CARTAO}
              rotulo="Meta do mês"
              valor={<span className={VALOR}>{d.meta != null ? <Dinheiro valor={d.meta} /> : "Não definida"}</span>}
              detalhe={mesPorExtenso(d.mes)}
              formula={d.formulas?.meta}
            />
            <KpiCard
              className={CARTAO}
              rotulo="Vendas ganhas"
              valor={<Dinheiro valor={d.ganho} className={VALOR} />}
              detalhe={`${d.ganhas_qtd} ${d.ganhas_qtd === 1 ? "venda" : "vendas"} · ${d.realizado_pct != null ? `${d.realizado_pct}% da meta` : "Cadastre uma meta"}`}
              formula={d.formulas?.ganho}
            />
            <KpiCard
              className={CARTAO}
              rotulo="Falta para a meta"
              valor={<Dinheiro valor={d.falta} className={VALOR} />}
              detalhe="Meta menos vendas já ganhas"
              formula={d.formulas?.falta}
            />
            <KpiCard
              className={CARTAO}
              rotulo="Previsão de fechamento"
              valor={<Dinheiro valor={d.previsao} className={VALOR} />}
              detalhe="Ganhos + funil ponderado do mês"
              formula={d.formulas?.previsao}
            />
          </Metricas>
          <Insight
            eyebrow="LEITURA PARA DECIDIR"
            titulo={d.leitura.titulo}
            texto={d.leitura.texto}
            acao={{ rotulo: "Entender a previsão", onClick: () => setPainel({ tipo: "calculo" }) }}
          />
          <GradePaineis className="gap-y-0 [&>*]:min-w-0">
            <PainelMeta d={d} />
            <PainelFunil d={d} />
          </GradePaineis>
          <PainelEquipe d={d} onApoiar={apoiar} />
          <PainelDecisoes prioridades={d.negocios.filter((n) => n.alertas.length > 0)} onDecidir={decidir} onAbrirNegocio={abrirNegocio} />
          <PainelPlano d={d} verAtividades={podeVer("comercial.atividades")} onDecidir={decidir} onAbrirNegocio={abrirNegocio} />
          <ComoCalcula formulas={d.formulas} />

          <MetasDrawer aberto={painel?.tipo === "metas"} d={d} verMetas={podeVer("comercial.metas")} onFechar={fechar} />
          <CalculoDrawer aberto={painel?.tipo === "calculo"} d={d} onFechar={fechar} onAbrirNegocio={abrirNegocio} />
          <PessoaDrawer
            pessoa={painel?.tipo === "pessoa" ? (d.equipe.find((p) => p.responsavel_id === painel.id) ?? null) : null}
            d={d}
            onFechar={fechar}
            onDecidir={decidir}
            onAbrirNegocio={abrirNegocio}
          />
          <DecisaoDrawer
            negocio={painel?.tipo === "decisao" ? (d.negocios.find((n) => n.id === painel.id) ?? null) : null}
            d={d}
            onFechar={fechar}
            onAbrirNegocio={abrirNegocio}
          />
        </div>
      ) : error ? (
        <div className="card-surface mt-5">
          <EmptyState
            icone={ChartNoAxesCombined}
            titulo="Não foi possível abrir a gestão comercial."
            descricao={
              error instanceof ApiError && error.status === 404
                ? temFiltro
                  ? "Os filtros escolhidos não estão disponíveis para o seu perfil."
                  : "Os indicadores de gestão ainda não estão disponíveis neste ambiente."
                : error.message
            }
            acao={
              <div className="flex flex-wrap justify-center gap-2">
                <Button variant="outline" disabled={isFetching} onClick={() => void refetch()}>
                  Tentar novamente
                </Button>
                {temFiltro && <Button onClick={() => router.replace(pathname, { scroll: false })}>Limpar filtros</Button>}
              </div>
            }
          />
        </div>
      ) : (
        <div role="status" aria-label="Carregando a gestão comercial">
          <Metricas>
            {["Meta do mês", "Vendas ganhas", "Falta para a meta", "Previsão de fechamento"].map((r) => (
              <KpiCard key={r} rotulo={r} valor={null} carregando />
            ))}
          </Metricas>
          <Skeleton className="mb-[25px] h-28 w-full" />
          <GradePaineis>
            <Skeleton className="h-60 w-full" />
            <Skeleton className="h-60 w-full" />
          </GradePaineis>
        </div>
      )}

      {/* por último: abre por cima dos painéis da gestão e o Esc fecha só ele */}
      <OportunidadeDrawer id={aberta} onFechar={fecharOportunidade} />
    </>
  );
}
