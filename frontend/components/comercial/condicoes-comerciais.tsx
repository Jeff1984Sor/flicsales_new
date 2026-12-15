"use client";

/**
 * Condições comerciais da oportunidade — produtos e serviços com valores (aba "Produtos e serviços" do detalhe).
 *
 *  - `useItensOportunidade(id)`   GET /comercial/oportunidades/{id}/condicoes → itens + totais + fórmula
 *        (itens: POST/PATCH/DELETE /comercial/oportunidades/{id}/itens[/{item_id}])
 *  - `<CondicoesComerciais oportunidade editar podeGerarProposta onGerarProposta />`
 *        tabela de itens (+ Produto ou serviço / Editar / Remover), vigência em meses e o resumo com a fórmula visível.
 *        Cada mudança recalcula no servidor valor único, valor recorrente, frequência e valor do contrato da
 *        oportunidade. Oportunidade ganha: somente leitura (valor muda só com revisão financeira).
 *  - `<ItemForm>` drawer do item: produto do catálogo preenche descrição, preço, recorrente e frequência (editáveis);
 *        desconto > 0 exige justificativa; total = qtd × unitário × (1 − desconto).
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { Boxes, Loader2, Pencil, Trash2 } from "lucide-react";
import { useState } from "react";

import { ConfirmDialog } from "@/components/flic/confirm-dialog";
import { DataTable, type Coluna } from "@/components/flic/data-table";
import { Dinheiro } from "@/components/flic/dinheiro";
import { CampoDrawer, Drawer, LinhaCampos } from "@/components/flic/drawer";
import { Etiqueta } from "@/components/flic/etiqueta";
import { NativeSelect } from "@/components/flic/form";
import { notificar } from "@/components/flic/toast";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { decimal, moeda } from "@/lib/format";
import {
  type CondicoesComerciaisOut,
  FREQUENCIAS_OP,
  type Frequencia,
  type Oportunidade,
  type OportunidadeEntrada,
  type OportunidadeItem,
  type OportunidadeItemEntrada,
  rotuloFrequencia,
} from "@/lib/tipos-comercial";

import { CHAVE, useInvalidarComercial, useOpcoes } from "./dados";

export function useItensOportunidade(id: number | null | undefined) {
  return useQuery({
    queryKey: [CHAVE, "oportunidade", id, "itens"],
    queryFn: () => api.get<CondicoesComerciaisOut>(`/comercial/oportunidades/${id}/condicoes`),
    enabled: id != null,
    meta: { silencioso: true },
  });
}

export function CondicoesComerciais({
  oportunidade: o,
  editar,
  podeGerarProposta,
  onGerarProposta,
}: {
  oportunidade: Oportunidade;
  editar: boolean;
  podeGerarProposta: boolean;
  onGerarProposta: () => void;
}) {
  const invalidar = useInvalidarComercial();
  const itens = useItensOportunidade(o.id);
  const [form, setForm] = useState<{ aberto: boolean; item: OportunidadeItem | null }>({ aberto: false, item: null });
  const [remover, setRemover] = useState<OportunidadeItem | null>(null);
  const [vigencia, setVigencia] = useState(String(o.vigencia_meses ?? 12));
  const c = itens.data;
  const bloqueado = c?.bloqueado ?? o.resultado === "ganha";
  const podeEditar = editar && !bloqueado;
  const lista = c?.itens ?? [];

  const excluir = useMutation({
    mutationFn: (item: OportunidadeItem) => api.del<OportunidadeItem[]>(`/comercial/oportunidades/${o.id}/itens/${item.id}`),
    onSuccess: () => {
      invalidar();
      notificar("Item removido das condições comerciais");
      setRemover(null);
    },
  });
  const salvarVigencia = useMutation({
    mutationFn: (meses: number) => api.patch<Oportunidade>(`/comercial/oportunidades/${o.id}`, { vigencia_meses: meses } satisfies OportunidadeEntrada),
    onSuccess: () => {
      invalidar();
      notificar("Vigência atualizada. Valor do contrato recalculado.");
    },
  });

  const colunas: Coluna<OportunidadeItem>[] = [
    {
      id: "item",
      titulo: "Produto ou serviço",
      celula: (i) => (
        <>
          <strong>{i.descricao}</strong>
          {i.produto_nome && i.produto_nome !== i.descricao && <p className="text-xs text-muted">{i.produto_nome}</p>}
          {Number(i.desconto_pct) > 0 && i.justificativa_desconto && <p className="text-xs text-muted">Desconto: {i.justificativa_desconto}</p>}
        </>
      ),
    },
    { id: "qtd", titulo: "Qtd.", alinhar: "direita", celula: (i) => <span className="num">{Number(i.quantidade).toLocaleString("pt-BR")}</span> },
    { id: "unit", titulo: "Unitário", alinhar: "direita", celula: (i) => <Dinheiro valor={i.preco_unitario} /> },
    { id: "desc", titulo: "Desc.", alinhar: "direita", celula: (i) => <span className="num">{decimal(i.desconto_pct)}%</span> },
    {
      id: "rec",
      titulo: "Cobrança",
      celula: (i) => (i.recorrente ? <Etiqueta tom="azul">{rotuloFrequencia(i.frequencia)}</Etiqueta> : <Etiqueta>Única</Etiqueta>),
    },
    { id: "total", titulo: "Total", alinhar: "direita", celula: (i) => <Dinheiro valor={i.total} /> },
    ...(podeEditar
      ? [
          {
            id: "cmd",
            titulo: "",
            alinhar: "direita" as const,
            celula: (i: OportunidadeItem) => (
              <div className="flex justify-end gap-1" onClick={(e) => e.stopPropagation()}>
                <Button size="icon-sm" variant="ghost" aria-label={`Editar ${i.descricao}`} onClick={() => setForm({ aberto: true, item: i })}>
                  <Pencil />
                </Button>
                <Button size="icon-sm" variant="ghost" aria-label={`Remover ${i.descricao}`} onClick={() => setRemover(i)}>
                  <Trash2 />
                </Button>
              </div>
            ),
          },
        ]
      : []),
  ];

  const unico = c?.valor_unico ?? o.valor_unico;
  const recorrente = c?.valor_recorrente ?? o.valor_recorrente ?? o.valor_recorrente_mensal;
  const frequencia = c ? c.frequencia : (o.frequencia ?? null);
  const mensal = c?.valor_recorrente_mensal ?? o.valor_recorrente_mensal;
  // só os itens avulsos das condições comerciais entram na soma; sem itens, o contrato é a recorrência
  const avulso = lista.length > 0 && Number(unico) > 0;
  const meses = c?.vigencia_meses ?? o.vigencia_meses ?? 12;
  const contrato = c?.valor_contrato ?? o.valor_contrato ?? "0";

  return (
    <section aria-label="Condições comerciais">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted">Produtos e serviços com valores. Os totais da oportunidade saem daqui.</p>
        <div className="flex flex-wrap gap-2">
          {podeGerarProposta && o.resultado === "aberta" && (
            <Button variant="outline" size="sm" onClick={onGerarProposta}>
              <span className="text-accent">✧</span> Gerar proposta
            </Button>
          )}
          {podeEditar && (
            <Button size="sm" onClick={() => setForm({ aberto: true, item: null })}>
              + Produto ou serviço
            </Button>
          )}
        </div>
      </div>
      {itens.isError ? (
        <p className="rounded-[8px] border border-line bg-subtle p-3 text-sm text-muted">Condições comerciais indisponíveis no momento.</p>
      ) : (
        <DataTable
          colunas={colunas}
          linhas={c?.itens}
          chave={(i) => i.id}
          onLinha={podeEditar ? (i) => setForm({ aberto: true, item: i }) : undefined}
          carregando={itens.isPending}
          vazio={{ icone: Boxes, titulo: "Sem produtos ou serviços.", descricao: "Adicione itens para calcular os valores da oportunidade." }}
        />
      )}

      <div className="mt-4 grid gap-4 md:grid-cols-[1fr_200px]">
        <div className="rounded-[8px] border border-line bg-subtle p-4 text-sm">
          <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1.5">
            <dt className="text-muted">Valor recorrente{frequencia ? ` (${rotuloFrequencia(frequencia).toLowerCase()})` : ""}</dt>
            <dd className="text-right">
              <Dinheiro valor={recorrente} />
            </dd>
            <dt className="text-muted">Equivalente mensal</dt>
            <dd className="text-right">
              <Dinheiro valor={mensal} />
            </dd>
            {avulso && (
              <>
                <dt className="text-muted">Itens sem recorrência</dt>
                <dd className="text-right">
                  <Dinheiro valor={unico} />
                </dd>
              </>
            )}
            <dt className="font-semibold">Valor do contrato</dt>
            <dd className="text-right font-semibold">
              <Dinheiro valor={contrato} />
            </dd>
          </dl>
          <p className="mt-3 text-xs text-muted">
            {c?.formula ? (
              c.formula
            ) : (
              <>
                Valor do contrato = recorrente mensal × vigência ·{" "}
                <span className="num">
                  {moeda(mensal)} × {meses}
                </span>
              </>
            )}
          </p>
          <p className="mt-1 text-xs text-muted">Recorrente mensal: diária × 30 · semanal × 52 ÷ 12 · mensal × 1 · semestral ÷ 6 · anual ÷ 12.</p>
          {lista.length === 0 && <p className="mt-1 text-xs text-muted">Sem itens, valem os valores digitados na oportunidade.</p>}
        </div>
        <form
          className="rounded-[8px] border border-line p-4"
          onSubmit={(e) => {
            e.preventDefault();
            const n = Number(vigencia);
            if (!Number.isInteger(n) || n < 1 || n > 120) {
              notificar("A vigência vai de 1 a 120 meses.");
              return;
            }
            salvarVigencia.mutate(n);
          }}
        >
          <CampoDrawer rotulo="Vigência (meses)">
            <Input type="number" min={1} max={120} step={1} value={vigencia} onChange={(e) => setVigencia(e.target.value)} disabled={!podeEditar} />
          </CampoDrawer>
          {podeEditar && (
            <Button type="submit" variant="outline" size="sm" className="mt-2" disabled={salvarVigencia.isPending || Number(vigencia) === meses}>
              Salvar vigência
            </Button>
          )}
        </form>
      </div>
      {c?.aviso && <p className="mt-3 text-xs text-amber-ink">{c.aviso}</p>}
      {bloqueado && <p className="mt-3 text-xs text-muted">Venda ganha: itens e valores não mudam sem revisão financeira.</p>}

      <ItemForm aberto={form.aberto} item={form.item} oportunidadeId={o.id} onFechar={() => setForm({ aberto: false, item: null })} />
      <ConfirmDialog
        open={!!remover}
        onOpenChange={(v) => !v && setRemover(null)}
        titulo="Remover item?"
        descricao={remover ? `“${remover.descricao}” sai das condições comerciais e os valores da oportunidade são recalculados.` : undefined}
        confirmar="Remover"
        destrutivo
        carregando={excluir.isPending}
        onConfirm={() => remover && excluir.mutate(remover)}
      />
    </section>
  );
}

interface ValoresItem {
  produto_id: string;
  descricao: string;
  quantidade: string;
  preco_unitario: string;
  desconto_pct: string;
  justificativa_desconto: string;
  recorrente: boolean;
  frequencia: Frequencia;
}

function valoresDe(i: OportunidadeItem | null): ValoresItem {
  return {
    produto_id: i?.produto_id != null ? String(i.produto_id) : "",
    descricao: i?.descricao ?? "",
    quantidade: i ? String(Number(i.quantidade)) : "1",
    preco_unitario: i ? String(Number(i.preco_unitario)) : "",
    desconto_pct: i ? String(Number(i.desconto_pct)) : "0",
    justificativa_desconto: i?.justificativa_desconto ?? "",
    recorrente: i?.recorrente ?? false,
    frequencia: i?.frequencia ?? "mensal",
  };
}

export function ItemForm({
  aberto,
  item,
  oportunidadeId,
  onFechar,
}: {
  aberto: boolean;
  item: OportunidadeItem | null;
  oportunidadeId: number;
  onFechar: () => void;
}) {
  return (
    <Drawer aberto={aberto} onFechar={onFechar} rotulo="OPORTUNIDADE / CONDIÇÕES COMERCIAIS" titulo={item ? "Editar item" : "Novo produto ou serviço"}>
      {aberto && <CorpoItem key={item?.id ?? "novo"} item={item} oportunidadeId={oportunidadeId} onFechar={onFechar} />}
    </Drawer>
  );
}

function CorpoItem({ item, oportunidadeId, onFechar }: { item: OportunidadeItem | null; oportunidadeId: number; onFechar: () => void }) {
  const invalidar = useInvalidarComercial();
  const { data: opcoes } = useOpcoes();
  const [v, setV] = useState<ValoresItem>(() => valoresDe(item));
  const set = <K extends keyof ValoresItem>(k: K, valor: ValoresItem[K]) => setV((x) => ({ ...x, [k]: valor }));

  const salvar = useMutation({
    mutationFn: (corpo: OportunidadeItemEntrada) =>
      item
        ? api.patch<OportunidadeItem>(`/comercial/oportunidades/${oportunidadeId}/itens/${item.id}`, corpo)
        : api.post<OportunidadeItem>(`/comercial/oportunidades/${oportunidadeId}/itens`, corpo),
    onSuccess: () => {
      invalidar();
      notificar(item ? "Item atualizado. Valores recalculados." : "Item incluído. Valores recalculados.");
      onFechar();
    },
  });

  function escolherProduto(id: string) {
    const p = opcoes?.produtos.find((x) => String(x.id) === id);
    setV((x) => ({
      ...x,
      produto_id: id,
      ...(p
        ? {
            descricao: p.nome,
            preco_unitario: p.preco_referencia != null ? String(Number(p.preco_referencia)) : x.preco_unitario,
            recorrente: p.recorrente,
            frequencia: p.frequencia ?? (p.recorrente ? "mensal" : x.frequencia),
          }
        : {}),
    }));
  }

  const qtd = Number(v.quantidade);
  const unit = Number(v.preco_unitario);
  const desc = Number(v.desconto_pct || 0);
  const previa = Number.isFinite(qtd * unit * (1 - desc / 100)) ? qtd * unit * (1 - desc / 100) : 0;

  function enviar(e: React.FormEvent) {
    e.preventDefault();
    if (!v.descricao.trim()) return notificar("Informe a descrição do item.");
    if (!(qtd > 0)) return notificar("A quantidade deve ser maior que zero.");
    if (!(unit >= 0) || v.preco_unitario === "") return notificar("Informe o preço unitário.");
    if (desc < 0 || desc > 100) return notificar("O desconto vai de 0 a 100%.");
    if (desc > 0 && !v.justificativa_desconto.trim()) return notificar("Desconto maior que zero exige justificativa.");
    salvar.mutate({
      produto_id: v.produto_id ? Number(v.produto_id) : null,
      descricao: v.descricao.trim(),
      quantidade: v.quantidade,
      preco_unitario: v.preco_unitario,
      desconto_pct: v.desconto_pct || "0",
      justificativa_desconto: desc > 0 ? v.justificativa_desconto.trim() : null,
      recorrente: v.recorrente,
      frequencia: v.recorrente ? v.frequencia : null,
    });
  }

  return (
    <form onSubmit={enviar}>
      <CampoDrawer rotulo="Produto ou serviço do catálogo" dica="Preenche descrição, preço de referência e recorrência. Tudo continua editável.">
        <NativeSelect value={v.produto_id} onChange={(e) => escolherProduto(e.target.value)}>
          <option value="">Item avulso</option>
          {(opcoes?.produtos ?? []).map((p) => (
            <option key={p.id} value={p.id}>
              {p.nome}
              {p.preco_referencia ? ` · ${moeda(p.preco_referencia)}` : ""}
            </option>
          ))}
        </NativeSelect>
      </CampoDrawer>
      <CampoDrawer rotulo="Descrição" obrigatorio>
        <Input value={v.descricao} onChange={(e) => set("descricao", e.target.value)} maxLength={200} required />
      </CampoDrawer>
      <LinhaCampos colunas={3}>
        <CampoDrawer rotulo="Quantidade" obrigatorio>
          <Input type="number" min="0.001" step="0.001" value={v.quantidade} onChange={(e) => set("quantidade", e.target.value)} required />
        </CampoDrawer>
        <CampoDrawer rotulo="Preço unitário (R$)" obrigatorio>
          <Input type="number" min="0" step="0.01" value={v.preco_unitario} onChange={(e) => set("preco_unitario", e.target.value)} required />
        </CampoDrawer>
        <CampoDrawer rotulo="Desconto (%)">
          <Input type="number" min="0" max="100" step="0.01" value={v.desconto_pct} onChange={(e) => set("desconto_pct", e.target.value)} />
        </CampoDrawer>
      </LinhaCampos>
      {desc > 0 && (
        <CampoDrawer rotulo="Justificativa do desconto" obrigatorio>
          <Textarea value={v.justificativa_desconto} onChange={(e) => set("justificativa_desconto", e.target.value)} maxLength={1000} required />
        </CampoDrawer>
      )}
      <LinhaCampos>
        <CampoDrawer rotulo="Cobrança">
          <NativeSelect value={v.recorrente ? "recorrente" : "unica"} onChange={(e) => set("recorrente", e.target.value === "recorrente")}>
            <option value="unica">Única</option>
            <option value="recorrente">Recorrente</option>
          </NativeSelect>
        </CampoDrawer>
        {v.recorrente && (
          <CampoDrawer rotulo="Frequência">
            <NativeSelect value={v.frequencia} onChange={(e) => set("frequencia", e.target.value as Frequencia)}>
              {FREQUENCIAS_OP.map((f) => (
                <option key={f.valor} value={f.valor}>
                  {f.rotulo}
                </option>
              ))}
            </NativeSelect>
          </CampoDrawer>
        )}
      </LinhaCampos>
      <div className="mt-5 rounded-[8px] border border-line bg-subtle p-3 text-sm">
        <div className="flex items-center justify-between gap-2">
          <span className="text-muted">Total do item{v.recorrente ? ` (${rotuloFrequencia(v.frequencia).toLowerCase()})` : ""}</span>
          <Dinheiro valor={previa} />
        </div>
        <p className="mt-1 text-xs text-muted">Total = quantidade × unitário × (1 − desconto). O servidor arredonda e grava.</p>
      </div>
      <div className="mt-5 flex gap-2">
        <Button type="submit" disabled={salvar.isPending}>
          {salvar.isPending && <Loader2 className="animate-spin" />}
          Salvar item
        </Button>
        <Button type="button" variant="outline" onClick={onFechar}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}
