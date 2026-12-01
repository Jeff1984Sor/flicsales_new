"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { ChartLine } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { DrawerEmpresa } from "@/components/cadastros";
import { AtividadeForm } from "@/components/comercial/atividade-form";
import { CHAVE, hora, useInvalidarComercial } from "@/components/comercial/dados";
import { NovoFunilDrawer } from "@/components/comercial/funil-drawers";
import { OportunidadeDrawer } from "@/components/comercial/oportunidade-drawer";
import { OportunidadeForm } from "@/components/comercial/oportunidade-form";
import { AcessoRapido } from "@/components/flic/acesso-rapido";
import { DataTable, type Coluna } from "@/components/flic/data-table";
import { Dinheiro } from "@/components/flic/dinheiro";
import { Etiqueta } from "@/components/flic/etiqueta";
import { abrirAssistente, useAtalhoNovo } from "@/components/flic/eventos";
import { Fonte } from "@/components/flic/fonte";
import { Insight } from "@/components/flic/insight";
import { KpiCard, Metricas } from "@/components/flic/kpi-card";
import { PageHeader } from "@/components/flic/page-header";
import { Painel } from "@/components/flic/painel";
import { notificar } from "@/components/flic/toast";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data, numero } from "@/lib/format";
import { type Atividade, type ForecastMes, type Hoje, rotuloTipoAtividade } from "@/lib/tipos-comercial";
import { cn } from "@/lib/utils";

const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const nomeMes = (m: number) => MESES[m - 1] ?? "";
const nomeMesTitulo = (m: number) => {
  const n = nomeMes(m);
  return n.charAt(0).toUpperCase() + n.slice(1);
};

function saudacao() {
  const h = Number(new Intl.DateTimeFormat("pt-BR", { hour: "numeric", hour12: false, timeZone: "America/Sao_Paulo" }).format(new Date()));
  return h < 12 ? "Bom dia" : h < 18 ? "Boa tarde" : "Boa noite";
}

function quando(a: Atividade, hojeIso: string) {
  const dia = a.prazo === hojeIso ? "Hoje" : a.atrasada ? `Atrasada desde ${data(a.prazo)}` : data(a.prazo);
  return `${dia}${a.hora_inicio ? `, ${hora(a.hora_inicio)}` : ""}`;
}

/** Colunas da tabela Forecast; a coluna Oportunidade mostra até 2 nomes e "+N". */
function colunasForecast(abrir: (id: number) => void): Coluna<ForecastMes>[] {
  return [
    { id: "mes", titulo: "Mês", celula: (f) => f.mes_nome ?? nomeMesTitulo(f.mes) },
    { id: "ano", titulo: "Ano", celula: (f) => <span className="num">{f.ano}</span> },
    { id: "real", titulo: "Realizado (R$)", alinhar: "direita", celula: (f) => <Dinheiro valor={f.realizado} /> },
    { id: "prev", titulo: "Previsão (R$)", alinhar: "direita", celula: (f) => <Dinheiro valor={f.previsao} /> },
    {
      id: "ops",
      titulo: "Oportunidade",
      celula: (f) =>
        f.oportunidades.length === 0 ? (
          <span className="text-muted">—</span>
        ) : (
          <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5" title={f.oportunidades.map((o) => o.titulo).join(", ")}>
            {f.oportunidades.slice(0, 2).map((o) => (
              <button key={o.id} type="button" className="max-w-[200px] truncate text-left text-primary hover:underline" onClick={() => abrir(o.id)}>
                {o.titulo}
              </button>
            ))}
            {f.oportunidades.length > 2 && <Etiqueta>+{f.oportunidades.length - 2}</Etiqueta>}
          </span>
        ),
    },
  ];
}

export default function ComercialHojePage() {
  const router = useRouter();
  const { pode, usuario } = useAuth();
  const invalidar = useInvalidarComercial();
  const [novaOp, setNovaOp] = useState(false);
  const [novaAtividade, setNovaAtividade] = useState(false);
  const [novoFunil, setNovoFunil] = useState(false);
  const [novaEmpresa, setNovaEmpresa] = useState(false);
  const [aberta, setAberta] = useState<number | null>(null);
  const [atividade, setAtividade] = useState<Atividade | null>(null);
  const podeOp = pode("comercial.oportunidades.editar");
  const podeAtividade = pode("comercial.atividades.editar");
  useAtalhoNovo(() => podeOp && setNovaOp(true));

  const { data: h, isPending } = useQuery({ queryKey: [CHAVE, "hoje"], queryFn: () => api.get<Hoje>("/comercial/hoje") });

  const concluir = useMutation({
    mutationFn: (a: Atividade) => api.post<Atividade>(`/comercial/atividades/${a.id}/concluir`, {}),
    onSuccess: (a) => {
      invalidar();
      notificar(`Concluída: ${a.assunto}`);
    },
  });

  function entenderEAgir() {
    const acao = h?.leitura.acoes_sugeridas[0];
    const reg = acao?.registro ?? h?.leitura.evidencias[0]?.registro;
    if (!reg) {
      abrirAssistente("Este módulo");
      return;
    }
    if (reg.tipo === "oportunidade") setAberta(reg.id);
    else if (reg.tipo === "atividade") {
      const a = [...(h?.atencao ?? []), ...(h?.agenda ?? [])].find((x) => x.id === reg.id);
      if (a) setAtividade(a);
      else router.push("/comercial/atividades");
    } else if (reg.tipo === "titulo") router.push(`/financeiro/receber?id=${reg.id}`);
    else abrirAssistente("Este módulo");
  }

  const abrirAtividade = (a: Atividade) => (a.oportunidade_id ? setAberta(a.oportunidade_id) : setAtividade(a));
  const primeiroNome = (h?.nome ?? usuario?.nome ?? "").split(" ")[0];
  const pendentes = h?.atividades_pendentes ?? h?.tarefas_do_dia;
  const qtdNegociacao = h?.em_negociacao_qtd ?? 0;

  return (
    <>
      <AcessoRapido
        itens={[
          ...(podeOp ? [{ rotulo: "+ Oportunidade", onClick: () => setNovaOp(true) }] : []),
          ...(podeAtividade ? [{ rotulo: "+ Atividade", onClick: () => setNovaAtividade(true) }] : []),
          ...(pode("nucleo.cadastros.editar") ? [{ rotulo: "+ Empresa", onClick: () => setNovaEmpresa(true) }] : []),
          ...(podeOp ? [{ rotulo: "+ Criar funil", onClick: () => setNovoFunil(true) }] : []),
        ]}
      />
      <PageHeader
        titulo="Seu dia, em perspectiva."
        descricao={`${saudacao()}${primeiroNome ? `, ${primeiroNome}` : ""}. Seu próximo movimento começa aqui.`}
        acao={podeOp ? <Button onClick={() => setNovaOp(true)}>+ Oportunidade</Button> : undefined}
      />

      {isPending || !h ? (
        <Skeleton className="mb-[25px] h-28 w-full rounded-[10px]" />
      ) : (
        <Insight
          titulo={h.leitura.titulo}
          texto={
            <>
              {h.leitura.analise}
              {h.leitura.proxima_acao && (
                <>
                  {" "}
                  <strong className="text-ink">Próxima ação sugerida:</strong> {h.leitura.proxima_acao}.
                </>
              )}
            </>
          }
          iaDesligada={!h.ia_ligada}
          acao={{ rotulo: "Entender e agir", onClick: entenderEAgir }}
        >
          <Fonte
            evidencia={h.leitura.evidencias.slice(0, 3).map((e) => e.texto ?? e.trecho ?? "")}
            fonte={h.leitura.evidencias.slice(0, 3).map((e) => e.fonte)}
            limite={h.leitura.limites}
          />
        </Insight>
      )}

      <Metricas>
        <KpiCard
          rotulo="Pipeline aberto"
          carregando={isPending}
          valor={<Dinheiro valor={h?.pipeline_aberto} />}
          detalhe={`${numero(h?.oportunidades_ativas)} oportunidades ativas`}
          formula={h?.formulas?.pipeline_aberto ?? "Σ valor único das oportunidades abertas"}
        />
        <KpiCard
          rotulo="Em negociação"
          carregando={isPending}
          valor={<Dinheiro valor={h?.em_negociacao} />}
          detalhe={
            <>
              {numero(qtdNegociacao)} oportunidade{qtdNegociacao === 1 ? "" : "s"} · Valores únicos
              <Link href="/comercial/oportunidades" className="mt-1 block underline underline-offset-2">
                Abrir oportunidades
              </Link>
            </>
          }
          formula={`Σ valor único das abertas na última etapa do funil${h?.em_negociacao_etapa ? ` (${h.em_negociacao_etapa})` : ""}`}
        />
        <KpiCard
          rotulo="Atividades pendentes"
          carregando={isPending}
          valor={numero(pendentes)}
          detalhe={`${numero(pendentes)} para hoje ou em atraso`}
          formula={h?.formulas?.atividades_pendentes ?? "Atividades pendentes com prazo hoje ou em atraso"}
        />
        <KpiCard
          rotulo="Próximas vendas"
          carregando={isPending}
          valor={<Dinheiro valor={h?.proximas_vendas ?? "0"} />}
          detalhe={h ? `Fechamento previsto para ${(h.proximas_vendas_mes || nomeMes(Number(h.hoje.slice(5, 7)))).toLowerCase()}` : undefined}
          formula={h?.formulas?.proximas_vendas ?? "Σ valor do contrato das abertas com previsão de fechamento no mês atual"}
        />
      </Metricas>

      <div className="grid gap-[22px] min-[1100px]:grid-cols-2">
        <Painel titulo="O que exige atenção hoje">
          {(h?.atencao ?? []).map((a) => (
            <div key={a.id} className="flex items-center gap-3 border-b border-line py-3 last:border-0">
              <span className={cn("size-2 shrink-0 rounded-full", a.atrasada ? "bg-amber" : "bg-accent")} aria-hidden />
              <div className="min-w-0 flex-1">
                <strong className="block truncate">{a.assunto}</strong>
                <p className={cn("text-xs", a.atrasada ? "text-amber-ink" : "text-muted")}>
                  {a.responsavel_nome} · {quando(a, h?.hoje ?? "")} · {rotuloTipoAtividade(a.tipo)}
                  {a.empresa_nome ? ` · ${a.empresa_nome}` : ""}
                </p>
              </div>
              <Button variant="outline" size="sm" onClick={() => abrirAtividade(a)}>
                Revisar
              </Button>
              {podeAtividade && (
                <Button variant="outline" size="sm" onClick={() => concluir.mutate(a)} disabled={concluir.isPending}>
                  Concluir
                </Button>
              )}
            </div>
          ))}
          {h && h.atencao.length === 0 && <p className="text-muted">Tudo em dia.</p>}
        </Painel>
        <Painel titulo="Próximos compromissos" acao={h?.agenda_conectada ? <Etiqueta tom="green">Agenda conectada</Etiqueta> : undefined}>
          {(h?.agenda ?? []).map((a) => (
            <div key={a.id} className="flex items-center gap-3 border-b border-line py-3 last:border-0">
              <div className="min-w-0 flex-1">
                <strong className="block truncate">{a.assunto}</strong>
                <p className="text-xs text-muted">
                  {a.responsavel_nome} · {data(a.prazo)}
                  {a.hora_inicio ? ` · ${hora(a.hora_inicio)}${a.hora_fim ? `–${hora(a.hora_fim)}` : ""}` : ""} · {rotuloTipoAtividade(a.tipo)}
                </p>
              </div>
              <Button variant="outline" size="sm" onClick={() => abrirAtividade(a)}>
                Abrir
              </Button>
            </div>
          ))}
          {h && h.agenda.length === 0 && <p className="text-muted">Nenhum compromisso próximo.</p>}
        </Painel>
      </div>

      <Painel titulo="Forecast" semPadding>
        <DataTable
          semCartao
          colunas={colunasForecast(setAberta)}
          linhas={h?.forecast ?? (h ? [] : undefined)}
          chave={(f) => `${f.ano}-${f.mes}`}
          carregando={isPending}
          vazio={{ icone: ChartLine, titulo: "Sem forecast para exibir.", descricao: "O mês atual e os próximos três aparecem aqui." }}
        />
        <p className="px-6 py-3 text-xs text-muted">
          Realizado = {h?.formulas?.forecast_realizado ?? "Σ valor do contrato das oportunidades ganhas no mês"}. Previsão ={" "}
          {h?.formulas?.forecast_previsao ?? "Σ valor do contrato das abertas com previsão de fechamento no mês"}. Vendas não compõem o caixa.
        </p>
      </Painel>

      <OportunidadeForm aberto={novaOp} onFechar={() => setNovaOp(false)} aoSalvar={() => router.push("/comercial/oportunidades")} />
      <AtividadeForm aberto={novaAtividade} onFechar={() => setNovaAtividade(false)} />
      <AtividadeForm aberto={!!atividade} atividade={atividade} onFechar={() => setAtividade(null)} />
      <NovoFunilDrawer aberto={novoFunil} onFechar={() => setNovoFunil(false)} aoCriar={() => router.push("/comercial/oportunidades")} />
      <DrawerEmpresa aberto={novaEmpresa} onFechar={() => setNovaEmpresa(false)} empresaId={null} onSalva={() => setNovaEmpresa(false)} />
      <OportunidadeDrawer id={aberta} onFechar={() => setAberta(null)} />
    </>
  );
}
