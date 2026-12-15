"use client";

/**
 * Blocos da Gestão comercial, na ordem da tela:
 * PainelMeta · PainelFunil · PainelEquipe · PainelDecisoes · PainelPlano · ComoCalcula.
 * Só leitura: quem usa decide o que abre (`onDecidir`, `onApoiar`, `onAbrirNegocio`). Sem permissão, não passe a função.
 */
import { CalendarCheck, Users } from "lucide-react";
import Link from "next/link";

import { DataTable, type Coluna } from "@/components/flic/data-table";
import { Dinheiro } from "@/components/flic/dinheiro";
import { Etiqueta } from "@/components/flic/etiqueta";
import { Painel } from "@/components/flic/painel";
import { Button } from "@/components/ui/button";
import { data, iniciais, moeda } from "@/lib/format";
import type { GestaoComercial, ItemPlano, NegocioGestao, PessoaGestao, SituacaoPlano } from "@/lib/tipos-gestao-comercial";

import { Alertas, Barra, mesPorExtenso, negociosTexto, NomeNegocio } from "./partes";

export function PainelMeta({ d }: { d: GestaoComercial }) {
  const temMeta = d.meta != null;
  const realizado = Math.min(100, d.realizado_pct ?? 0);
  const adicional = Math.min(100 - realizado, Math.max(0, (d.previsto_pct ?? 0) - (d.realizado_pct ?? 0)));
  const batida = temMeta && Number(d.falta) === 0;
  return (
    <Painel
      titulo="Como estamos diante da meta?"
      acao={
        <Etiqueta tom={batida ? "green" : "amber"} className="text-xs">
          {d.realizado_pct != null ? `${d.realizado_pct}% realizado` : "Sem meta"}
        </Etiqueta>
      }
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-3.5 gap-y-1">
        <Dinheiro valor={d.ganho} className="text-[22px] font-bold md:text-[26px]" />
        <span className="text-muted">de {temMeta ? <Dinheiro valor={d.meta} /> : "meta a definir"}</span>
      </div>
      <Barra
        className="my-3"
        descricao={
          temMeta
            ? `${d.realizado_pct ?? 0}% da meta realizado; previsão adicional de ${moeda(d.ponderado)}`
            : `Meta não definida; ${moeda(d.ganho)} em vendas ganhas`
        }
        segmentos={[
          { pct: realizado, cor: "primary" },
          { pct: adicional, cor: "accent" },
        ]}
      />
      <div className="flex flex-wrap gap-4 text-xs text-muted">
        <span className="inline-flex items-center gap-1.5">
          <i className="size-2.5 rounded-[2px] bg-primary" aria-hidden />
          Vendas ganhas
        </span>
        <span className="inline-flex items-center gap-1.5">
          <i className="size-2.5 rounded-[2px] bg-accent" aria-hidden />
          Previsão adicional
        </span>
      </div>
      <p className="mt-[18px] leading-relaxed text-muted">
        {temMeta ? (
          <>
            <Dinheiro valor={d.ponderado} /> de previsão adicional; <Dinheiro valor={d.descoberto} /> ainda sem cobertura ponderada.
          </>
        ) : (
          "Defina as metas para comparar o realizado com o objetivo."
        )}
      </p>
    </Painel>
  );
}

export function PainelFunil({ d }: { d: GestaoComercial }) {
  // com mais de um funil na lista, o nome do funil separa etapas de mesmo nome
  const variosFunis = new Set(d.funil.map((e) => e.funil_id)).size > 1;
  return (
    <Painel titulo="Onde está o valor do funil?">
      <p className="-mt-2 text-muted">Negócios com fechamento previsto neste mês.</p>
      {d.funil.length === 0 ? (
        <p className="py-6 text-muted">Nenhuma etapa com negócios neste filtro.</p>
      ) : (
        <ul>
          {d.funil.map((e, i) => {
            const nome = variosFunis && e.funil_nome ? `${e.funil_nome}, ${e.etapa}` : e.etapa;
            const abreFunil = variosFunis && d.funil[i - 1]?.funil_id !== e.funil_id;
            return (
              <li key={`${e.funil_id}-${e.etapa_id ?? "sem-etapa"}`} className="my-5">
                {abreFunil && <h3 className="mb-3 text-sm font-bold break-words">{e.funil_nome ?? "Funil"}</h3>}
                <div className="flex items-baseline justify-between gap-3.5 text-sm">
                  <span className="min-w-0 break-words">
                    {e.etapa} · <span className="num">{e.quantidade}</span>
                  </span>
                  <Dinheiro valor={e.valor} className="font-bold" />
                </div>
                <Barra
                  className="mt-[7px] h-2"
                  descricao={e.pct != null ? `${nome}: ${e.pct}% do valor aberto do mês` : `${nome}: sem valor aberto no mês`}
                  segmentos={[{ pct: e.pct, cor: "electric" }]}
                />
              </li>
            );
          })}
        </ul>
      )}
      <p className="text-xs leading-relaxed text-muted">
        Valor aberto é potencial de venda. O forecast aplica a probabilidade configurada em cada etapa.
      </p>
    </Painel>
  );
}

export function PainelEquipe({ d, onApoiar }: { d: GestaoComercial; onApoiar: (p: PessoaGestao) => void }) {
  const colunas: Coluna<PessoaGestao>[] = [
    {
      id: "pessoa",
      titulo: "Pessoa",
      celula: (p) => (
        <span className="flex items-center gap-2.5">
          <span className="grid size-[34px] shrink-0 place-items-center rounded-full bg-tint text-primary" aria-hidden>
            {iniciais(p.nome)}
          </span>
          <strong>{p.nome}</strong>
        </span>
      ),
    },
    {
      id: "ganho",
      titulo: "Ganho / meta",
      celula: (p) => (
        <>
          <Dinheiro valor={p.ganho} />
          <p className="mt-0.5 whitespace-nowrap text-muted">Meta: {p.meta != null ? <Dinheiro valor={p.meta} /> : "não definida"}</p>
        </>
      ),
    },
    {
      id: "atingimento",
      titulo: "Atingimento",
      celula: (p) => (
        <>
          <span className="num">{p.atingimento_pct != null ? `${p.atingimento_pct}%` : "—"}</span>
          <Barra
            className="mt-[7px] h-[5px] w-[105px]"
            descricao={p.atingimento_pct != null ? `${p.nome}: ${p.atingimento_pct}% da meta` : `${p.nome}: meta não definida`}
            segmentos={[{ pct: p.atingimento_pct, cor: "primary" }]}
          />
        </>
      ),
    },
    { id: "carteira", titulo: "Carteira do mês", celula: (p) => <Dinheiro valor={p.carteira} /> },
    {
      id: "atencao",
      titulo: "Atenção",
      celula: (p) => (
        <Etiqueta tom={p.atencao_qtd ? "amber" : "green"} className="text-xs">
          {p.atencao_qtd ? negociosTexto(p.atencao_qtd) : "Em dia"}
        </Etiqueta>
      ),
    },
    {
      id: "gestao",
      titulo: "Gestão",
      celula: (p) => (
        <Button
          size="sm"
          variant="outline"
          aria-label={`Apoiar ${p.nome}`}
          onClick={(e) => {
            e.stopPropagation();
            onApoiar(p);
          }}
        >
          Apoiar
        </Button>
      ),
    },
  ];
  return (
    <Painel titulo="Quem precisa de apoio?" acao={<span className="text-muted">Equipe · {mesPorExtenso(d.mes)}</span>}>
      <DataTable
        semCartao
        colunas={colunas}
        linhas={d.equipe}
        chave={(p) => p.responsavel_id}
        onLinha={onApoiar}
        vazio={{ icone: Users, titulo: "Nenhum responsável neste filtro.", descricao: "As pessoas aparecem quando têm negócios ou metas no mês." }}
      />
    </Painel>
  );
}

export function PainelDecisoes({
  prioridades,
  onDecidir,
  onAbrirNegocio,
}: {
  prioridades: NegocioGestao[];
  onDecidir?: (n: NegocioGestao) => void;
  onAbrirNegocio?: (id: number) => void;
}) {
  return (
    <Painel
      titulo="Negócios que pedem decisão"
      acao={
        <Etiqueta tom={prioridades.length ? "amber" : "green"} className="text-xs">
          {prioridades.length} em atenção
        </Etiqueta>
      }
    >
      {prioridades.length === 0 ? (
        <p className="py-6 text-muted">Nenhum alerta para os negócios deste mês e destes filtros.</p>
      ) : (
        prioridades.map((n) => (
          <article key={n.id} className="flex flex-col gap-3 border-t border-line py-[18px] last:pb-0 md:flex-row md:items-center md:justify-between">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
                <h3 className="min-w-0 text-base font-bold break-words">
                  <NomeNegocio nome={n.empresa_nome ?? n.titulo} onAbrir={onAbrirNegocio && (() => onAbrirNegocio(n.id))} />
                </h3>
                <Alertas alertas={n.alertas} />
              </div>
              <p className="mt-[7px] break-words text-muted">
                {[n.empresa_nome ? n.titulo : null, n.responsavel_nome ?? "Sem responsável", n.etapa_nome].filter(Boolean).join(" · ")} · <Dinheiro valor={n.valor} />
              </p>
              {n.alertas.map((a) => (
                <p key={a.tipo} className="mt-[7px]">
                  {a.motivo}
                </p>
              ))}
            </div>
            {onDecidir && (
              <Button variant="outline" className="self-start md:self-center" onClick={() => onDecidir(n)}>
                Definir próxima ação
              </Button>
            )}
          </article>
        ))
      )}
    </Painel>
  );
}

const SITUACAO: Record<SituacaoPlano, { rotulo: string; tom: "green" | "amber" }> = {
  concluida: { rotulo: "Concluída", tom: "green" },
  atrasada: { rotulo: "Atrasada", tom: "amber" },
  programada: { rotulo: "Programada", tom: "green" },
};

export function PainelPlano({
  d,
  verAtividades,
  onDecidir,
  onAbrirNegocio,
}: {
  d: GestaoComercial;
  verAtividades: boolean;
  onDecidir?: (n: NegocioGestao) => void;
  onAbrirNegocio?: (id: number) => void;
}) {
  const colunas: Coluna<ItemPlano>[] = [
    {
      id: "atividade",
      titulo: "Atividade / negócio",
      celula: (a) => (
        <>
          <strong>{a.assunto}</strong>
          <p className="mt-0.5 text-muted">
            <NomeNegocio nome={a.empresa_nome ?? "Abrir negócio"} onAbrir={onAbrirNegocio && (() => onAbrirNegocio(a.oportunidade_id))} />
          </p>
        </>
      ),
    },
    { id: "responsavel", titulo: "Responsável", celula: (a) => a.responsavel_nome ?? "—" },
    { id: "prazo", titulo: "Prazo", celula: (a) => <span className="num">{data(a.prazo)}</span> },
    {
      id: "situacao",
      titulo: "Situação",
      celula: (a) => (
        <Etiqueta tom={SITUACAO[a.situacao].tom} className="text-xs">
          {SITUACAO[a.situacao].rotulo}
        </Etiqueta>
      ),
    },
  ];
  if (onDecidir) {
    colunas.push({
      id: "acao",
      titulo: "Ação",
      celula: (a) => {
        const negocio = d.negocios.find((n) => n.id === a.oportunidade_id);
        if (!negocio) return null;
        return (
          <Button size="sm" variant="outline" onClick={() => onDecidir(negocio)}>
            {a.situacao === "concluida" ? "Próximo passo" : "Revisar ação"}
          </Button>
        );
      },
    });
  }
  return (
    <Painel
      titulo="Plano de ação da equipe"
      acao={
        verAtividades && (
          <Button variant="outline" render={<Link href="/comercial/atividades" />}>
            Ver todas as atividades
          </Button>
        )
      }
    >
      <DataTable
        semCartao
        colunas={colunas}
        linhas={d.plano}
        chave={(a) => a.atividade_id}
        vazio={{ icone: CalendarCheck, titulo: "Nenhuma ação no plano.", descricao: "Defina uma próxima ação em um negócio para montar o plano." }}
      />
    </Painel>
  );
}

const ROTULO_FORMULA: Record<string, string> = {
  meta: "Meta do mês",
  ganho: "Vendas ganhas",
  falta: "Falta para a meta",
  ponderado: "Funil ponderado",
  previsao: "Previsão de fechamento",
  descoberto: "Sem cobertura",
  conversao: "Conversão",
  limite: "Limite",
};

export function ComoCalcula({ formulas }: { formulas: Record<string, string> | undefined }) {
  const linhas = Object.entries(formulas ?? {});
  return (
    <Painel>
      <details>
        <summary className="cursor-pointer font-medium">Como os indicadores são calculados</summary>
        <div className="mt-3 space-y-2 leading-relaxed text-muted">
          {linhas.length > 0 ? (
            <ul className="list-disc space-y-1.5 pl-5">
              {linhas.map(([chave, texto]) => (
                <li key={chave}>
                  {ROTULO_FORMULA[chave] && <strong className="text-ink">{ROTULO_FORMULA[chave]}: </strong>}
                  {texto}
                </li>
              ))}
            </ul>
          ) : (
            <p>
              Ganhos: soma do valor do contrato das oportunidades ganhas no mês. Meta: soma das metas de vendas ganhas com o mesmo mês completo, responsável e
              funil. Previsão: ganhos do mês + valor aberto previsto no mês × probabilidade da etapa. Conversão: ganhas ÷ encerradas no período. Recebimentos não são
              somados a estes indicadores.
            </p>
          )}
        </div>
      </details>
    </Painel>
  );
}
