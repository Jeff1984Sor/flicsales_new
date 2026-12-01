"use client";

/**
 * TelaQualidadeDados — Núcleo › Administração › "Qualidade de dados" (`/nucleo/qualidade`).
 * 3 indicadores (Duplicidades · Dados incompletos · Vínculos a revisar) e 4 abas:
 *  - Duplicidades: grupos de empresas/pessoas parecidos → "Revisar união" (escolhe o principal; campos vazios do
 *    principal podem ser completados pelo outro) ou "Manter separados".
 *  - Dados incompletos: Registro · O que falta · Impacto · Ação ("Completar cadastro" abre o cadastro).
 *  - Vínculos a revisar: registros ligados a contextos diferentes → "Revisar vínculo".
 *  - Uniões revisadas: histórico das uniões confirmadas.
 * Ver = `nucleo.administracao.ver`; unir / manter separados = `nucleo.cadastros.editar`. Rotas `/nucleo/qualidade/*`.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, History, Link2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Fragment, useState } from "react";

import { DrawerEmpresa } from "@/components/cadastros/drawer-empresa";
import { DrawerPessoa } from "@/components/cadastros/drawer-pessoa";
import { useInvalidarCadastros } from "@/components/cadastros/comum";
import { ConfirmDialog } from "@/components/flic/confirm-dialog";
import { DataTable, type Coluna } from "@/components/flic/data-table";
import { Drawer } from "@/components/flic/drawer";
import { EmptyState } from "@/components/flic/empty-state";
import { Etiqueta } from "@/components/flic/etiqueta";
import { KpiCard, Metricas } from "@/components/flic/kpi-card";
import { PageHeader } from "@/components/flic/page-header";
import { Painel } from "@/components/flic/painel";
import { notificar } from "@/components/flic/toast";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dataHora, documento as fmtDocumento } from "@/lib/format";
import type {
  DadoIncompleto,
  GrupoDuplicidade,
  RegistroDuplicado,
  ResumoQualidade,
  TipoCadastroQualidade,
  UniaoResultado,
  UniaoRevisada,
  UnirEntrada,
  VinculoRevisar,
} from "@/lib/tipos-nucleo";
import { cn } from "@/lib/utils";

type Aba = "duplicidades" | "incompletos" | "vinculos" | "unioes";
const ABAS: { id: Aba; rotulo: string }[] = [
  { id: "duplicidades", rotulo: "Duplicidades" },
  { id: "incompletos", rotulo: "Dados incompletos" },
  { id: "vinculos", rotulo: "Vínculos a revisar" },
  { id: "unioes", rotulo: "Uniões revisadas" },
];

const CHAVE = ["nucleo", "qualidade"] as const;

const plural = (n: number, um: string, varios: string) => `${n} ${n === 1 ? um : varios}`;
const rotuloTipo = (t: TipoCadastroQualidade) => (t === "empresa" ? "Empresa" : "Pessoa");
const ROTULO_TABELA: Record<string, string> = {
  oportunidade: "oportunidades",
  oportunidade_contato: "contatos de oportunidades",
  pessoa: "contatos",
  atividade: "atividades",
  comunicacao: "comunicações",
  proposta: "propostas",
  titulo: "títulos",
  recorrencia: "recorrências",
};
const resumoTexto = (r: Record<string, number>) => {
  const partes = Object.entries(r)
    .filter(([, n]) => typeof n === "number" && n > 0)
    .map(([t, n]) => `${n} ${ROTULO_TABELA[t] ?? t.replaceAll("_", " ")}`);
  return partes.length ? partes.join(" · ") : "Nenhum vínculo a mover";
};

/** Texto com trechos **negrito** vindos da API (sem HTML). */
function TextoMarcado({ texto }: { texto: string }) {
  const partes = texto.split("**");
  return (
    <>
      {partes.map((p, i) => (i % 2 === 1 ? <strong key={i}>{p}</strong> : <Fragment key={i}>{p}</Fragment>))}
    </>
  );
}

function useQualidade<T>(parte: string, ligado = true) {
  return useQuery({ queryKey: [...CHAVE, parte], queryFn: () => api.get<T>(`/nucleo/qualidade/${parte}`), enabled: ligado });
}

// ------------------------------------------------------------------------------------------------ duplicidades
function LadoDuplicado({ r, tipo }: { r: RegistroDuplicado; tipo: TipoCadastroQualidade }) {
  const doc = r.documento ? `${tipo === "empresa" ? "CNPJ" : "Documento"} ${fmtDocumento(r.documento)}` : (r.email ?? r.telefone ?? "Sem documento");
  return (
    <div className="flex-1 rounded-[10px] border border-line bg-surface p-4">
      <strong className="text-sm">{r.nome}</strong>
      <p className="mt-2 text-sm text-muted">{doc}</p>
      <p className="mt-2 text-sm">
        {plural(r.oportunidades, "oportunidade", "oportunidades")} · {plural(r.contatos, "contato", "contatos")} ·{" "}
        {plural(r.recebiveis, "recebível", "recebíveis")}
      </p>
    </div>
  );
}

function AbaDuplicidades({ podeEditar }: { podeEditar: boolean }) {
  const qc = useQueryClient();
  const { data, isPending, isError } = useQualidade<GrupoDuplicidade[]>("duplicidades");
  const [revisar, setRevisar] = useState<GrupoDuplicidade | null>(null);
  const separar = useMutation({
    mutationFn: (g: GrupoDuplicidade) => {
      const [a, b] = [...g.registros.map((r) => r.id)].sort((x, y) => x - y);
      return api.post<unknown>("/nucleo/qualidade/manter-separados", { tipo: g.tipo, a_id: a, b_id: b });
    },
    onSuccess: () => {
      notificar("Cadastros mantidos separados. Este par não aparece mais aqui.");
      void qc.invalidateQueries({ queryKey: CHAVE });
    },
  });

  if (isPending) return <Painel><p className="text-sm text-muted">Verificando…</p></Painel>;
  if (isError) return <Painel><p className="text-sm text-muted">Não foi possível verificar duplicidades agora. Nada foi alterado; tente de novo.</p></Painel>;
  if (!data.length)
    return (
      <Painel>
        <EmptyState icone={CheckCircle2} titulo="Nenhuma duplicidade encontrada." descricao="A verificação compara CNPJ, nomes parecidos (sem Ltda, ME, S.A.), e-mail e telefone." />
      </Painel>
    );

  return (
    <>
      {data.map((g) => (
        <Painel
          key={`${g.tipo}-${g.registros.map((r) => r.id).join("-")}`}
          titulo="Possível duplicidade encontrada"
          acao={
            <span className="flex gap-1.5">
              <Etiqueta tom="neutra">{rotuloTipo(g.tipo)}</Etiqueta>
              <Etiqueta tom="amber">{g.motivo}</Etiqueta>
            </span>
          }
        >
          <div className="flex flex-col gap-3 md:flex-row">
            {g.registros.map((r) => (
              <LadoDuplicado key={r.id} r={r} tipo={g.tipo} />
            ))}
          </div>
          <p className="mt-4 border-l-2 border-primary bg-tint px-3 py-2 text-sm">
            Compare os campos e escolha o cadastro principal antes de unir. Valores financeiros e o histórico permanecem preservados.
          </p>
          {podeEditar && (
            <div className="mt-4 flex flex-wrap gap-2">
              <Button onClick={() => setRevisar(g)}>Revisar união</Button>
              <Button variant="outline" disabled={separar.isPending} onClick={() => separar.mutate(g)}>
                Manter separados
              </Button>
            </div>
          )}
        </Painel>
      ))}
      <RevisarUniao grupo={revisar} onFechar={() => setRevisar(null)} />
    </>
  );
}

function RevisarUniao({ grupo, onFechar }: { grupo: GrupoDuplicidade | null; onFechar: () => void }) {
  return (
    <Drawer
      aberto={!!grupo}
      onFechar={onFechar}
      rotulo="QUALIDADE DE DADOS / UNIÃO"
      titulo="Revisar união"
      descricao={grupo ? `${rotuloTipo(grupo.tipo)} · ${grupo.motivo}` : undefined}
    >
      {grupo && <ConteudoUniao key={grupo.registros.map((r) => r.id).join("-")} grupo={grupo} onFechar={onFechar} />}
    </Drawer>
  );
}

function ConteudoUniao({ grupo, onFechar }: { grupo: GrupoDuplicidade; onFechar: () => void }) {
  const qc = useQueryClient();
  const invalidar = useInvalidarCadastros();
  // sugestão: principal = o que tem mais vínculos
  const vinculos = (r: RegistroDuplicado) => r.oportunidades + r.contatos + r.recebiveis;
  const sugerido = [...grupo.registros].sort((a, b) => vinculos(b) - vinculos(a))[0];
  const [principalId, setPrincipalId] = useState(sugerido.id);
  const [completar, setCompletar] = useState(true);
  const [confirmar, setConfirmar] = useState(false);
  const absorvidos = grupo.registros.filter((r) => r.id !== principalId);
  const principal = grupo.registros.find((r) => r.id === principalId) ?? sugerido;

  const unir = useMutation({
    mutationFn: async () => {
      const resultados: UniaoResultado[] = [];
      for (const a of absorvidos) {
        const corpo: UnirEntrada = { tipo: grupo.tipo, principal_id: principalId, absorvido_id: a.id, completar_vazios: completar };
        resultados.push(await api.post<UniaoResultado>("/nucleo/qualidade/unir", corpo));
      }
      return resultados;
    },
    onSuccess: (rs) => {
      setConfirmar(false);
      notificar.sucesso(rs.length === 1 ? rs[0].mensagem : `${rs.length} cadastros unidos em “${principal.nome}”.`);
      void qc.invalidateQueries({ queryKey: CHAVE });
      invalidar("empresas", "pessoas");
      onFechar();
    },
    onSettled: () => void qc.invalidateQueries({ queryKey: CHAVE }),
  });

  // campos comparáveis: união dos rótulos de todos os lados
  const rotulos = [...new Set(grupo.registros.flatMap((r) => Object.keys(r.campos ?? {})))];

  return (
    <>
      <p className="mb-3 text-sm">Escolha o cadastro principal:</p>
      <div className="flex flex-col gap-3 sm:flex-row" role="radiogroup" aria-label="Cadastro principal">
        {grupo.registros.map((r) => {
          const on = r.id === principalId;
          return (
            <button
              key={r.id}
              type="button"
              role="radio"
              aria-checked={on}
              onClick={() => setPrincipalId(r.id)}
              className={cn("flex-1 rounded-[10px] border p-4 text-left transition", on ? "border-primary bg-tint" : "border-line bg-surface hover:border-primary")}
            >
              <div className="eyebrow mb-1">{on ? "PRINCIPAL" : "SERÁ UNIDO AO PRINCIPAL"}</div>
              <strong className="text-sm">{r.nome}</strong>
              <p className="mt-1 text-xs text-muted">
                {plural(r.oportunidades, "oportunidade", "oportunidades")} · {plural(r.contatos, "contato", "contatos")} ·{" "}
                {plural(r.recebiveis, "recebível", "recebíveis")}
              </p>
            </button>
          );
        })}
      </div>

      {rotulos.length > 0 && (
        <div className="mt-6 overflow-x-auto rounded-[10px] border border-line">
          <table className="w-full text-sm">
            <thead className="border-b border-line bg-subtle text-left text-[10px] tracking-wider text-muted uppercase">
              <tr>
                <th className="px-3 py-2 font-medium">Campo</th>
                {grupo.registros.map((r) => (
                  <th key={r.id} className={cn("px-3 py-2 font-medium", r.id === principalId && "text-primary")}>
                    {r.id === principalId ? "Principal" : r.nome}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rotulos.map((rot) => {
                const vazioNoPrincipal = !principal.campos?.[rot];
                const vemDeOutro = completar && vazioNoPrincipal ? absorvidos.find((a) => a.campos?.[rot])?.campos?.[rot] : null;
                return (
                  <tr key={rot}>
                    <td className="px-3 py-2 text-muted">{rot}</td>
                    {grupo.registros.map((r) => (
                      <td key={r.id} className="px-3 py-2">
                        {r.id === principalId && vemDeOutro ? (
                          <span className="text-primary" title="Completado pelo outro cadastro">
                            {vemDeOutro} <span className="text-xs">(completado)</span>
                          </span>
                        ) : (
                          (r.campos?.[rot] ?? <span className="text-muted">—</span>)
                        )}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <label className="mt-5 flex items-center gap-2 text-sm">
        <Checkbox checked={completar} onCheckedChange={(v) => setCompletar(v === true)} />
        Completar os campos vazios do principal com os do outro cadastro
      </label>
      <p className="mt-4 text-xs leading-relaxed text-muted">
        Todos os vínculos (oportunidades, contatos, atividades, comunicações, propostas, títulos e recorrências) passam para o principal. O outro cadastro fica inativo e
        some das listas e buscas. Valores financeiros e histórico são preservados.
      </p>
      <div className="mt-6 flex flex-wrap gap-2">
        <Button onClick={() => setConfirmar(true)} disabled={unir.isPending}>
          Unir cadastros
        </Button>
        <Button variant="outline" onClick={onFechar}>
          Cancelar
        </Button>
      </div>
      <ConfirmDialog
        open={confirmar}
        onOpenChange={setConfirmar}
        titulo="Unir cadastros?"
        descricao={`Os vínculos de ${absorvidos.map((a) => `“${a.nome}”`).join(", ")} passam para “${principal.nome}”. A união não pode ser desfeita pela tela.`}
        confirmar="Unir"
        carregando={unir.isPending}
        onConfirm={() => unir.mutate()}
      />
    </>
  );
}

// ------------------------------------------------------------------------------------------------ incompletos
function AbaIncompletos() {
  const { data, isPending } = useQualidade<DadoIncompleto[]>("incompletos");
  const [abrir, setAbrir] = useState<{ tipo: TipoCadastroQualidade; id: number } | null>(null);
  const colunas: Coluna<DadoIncompleto>[] = [
    { id: "registro", titulo: "Registro", celula: (d) => <strong>{d.nome}</strong> },
    { id: "falta", titulo: "O que falta", celula: (d) => d.falta },
    { id: "impacto", titulo: "Impacto", celula: (d) => d.impacto },
    {
      id: "acao",
      titulo: "Ação",
      celula: (d) => (
        <Button size="sm" variant="outline" onClick={() => setAbrir({ tipo: d.tipo, id: d.id })}>
          Completar cadastro
        </Button>
      ),
    },
  ];
  return (
    <Painel titulo="Informações que exigem complemento">
      <DataTable
        semCartao
        colunas={colunas}
        linhas={data}
        chave={(d) => `${d.tipo}-${d.id}-${d.falta}`}
        carregando={isPending}
        vazio={{ icone: CheckCircle2, titulo: "Nenhum cadastro incompleto.", descricao: "Os cadastros têm o que as ações precisam." }}
      />
      <DrawerEmpresa aberto={abrir?.tipo === "empresa"} onFechar={() => setAbrir(null)} empresaId={abrir?.tipo === "empresa" ? abrir.id : null} />
      <DrawerPessoa aberto={abrir?.tipo === "pessoa"} onFechar={() => setAbrir(null)} pessoaId={abrir?.tipo === "pessoa" ? abrir.id : null} />
    </Painel>
  );
}

// ------------------------------------------------------------------------------------------------ vínculos
function AbaVinculos() {
  const router = useRouter();
  const { data, isPending } = useQualidade<VinculoRevisar[]>("vinculos");
  return (
    <Painel titulo="Conferir o relacionamento correto">
      {isPending ? (
        <p className="text-sm text-muted">Verificando…</p>
      ) : !data?.length ? (
        <EmptyState icone={Link2} titulo="Nenhum vínculo a revisar." descricao="Comunicações, atividades e contatos estão no contexto certo." />
      ) : (
        <ul className="divide-y divide-line border-t border-line">
          {data.map((v) => (
            <li key={`${v.tipo}-${v.id}`} className="flex flex-wrap items-start gap-3 py-4">
              <div className="min-w-0 flex-1">
                <strong className="text-sm">{v.titulo}</strong>
                <p className="mt-1.5 text-sm text-muted">
                  <TextoMarcado texto={v.texto} />
                </p>
                <p className="mt-1.5 text-sm text-muted">Corrigir o vínculo organiza o histórico da empresa e o contexto da IA.</p>
              </div>
              {v.abrir_href && (
                <Button size="sm" variant="outline" onClick={() => router.push(v.abrir_href!)}>
                  Revisar vínculo
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </Painel>
  );
}

// ------------------------------------------------------------------------------------------------ uniões
function AbaUnioes() {
  const { data, isPending } = useQualidade<UniaoRevisada[]>("unioes");
  const colunas: Coluna<UniaoRevisada>[] = [
    { id: "quando", titulo: "Quando", celula: (u) => <span className="font-mono text-xs">{dataHora(u.criado_em)}</span> },
    { id: "quem", titulo: "Quem", celula: (u) => u.usuario_nome ?? "—" },
    { id: "tipo", titulo: "Cadastro", celula: (u) => rotuloTipo(u.tipo) },
    { id: "principal", titulo: "Principal", celula: (u) => <strong>{u.principal_nome ?? `#${u.principal_id}`}</strong> },
    { id: "absorvido", titulo: "Unido", celula: (u) => u.absorvido_nome },
    { id: "vinculos", titulo: "Vínculos movidos", celula: (u) => <span className="text-sm">{resumoTexto(u.resumo)}</span> },
  ];
  return (
    <Painel titulo="Histórico das uniões">
      {!isPending && !data?.length ? (
        <p className="text-sm text-muted">As uniões confirmadas aparecerão aqui com os vínculos preservados.</p>
      ) : (
        <DataTable semCartao colunas={colunas} linhas={data} chave={(u) => u.id} carregando={isPending} vazio={{ icone: History, titulo: "Nenhuma união ainda." }} />
      )}
    </Painel>
  );
}

// ------------------------------------------------------------------------------------------------ tela
export function TelaQualidadeDados() {
  const { pode } = useAuth();
  const [aba, setAba] = useState<Aba>("duplicidades");
  const resumo = useQualidade<ResumoQualidade>("resumo");
  const r = resumo.data;

  return (
    <>
      <Link href="/nucleo/administracao" className="mb-3 inline-flex items-center gap-1.5 text-sm text-muted transition hover:text-primary">
        <ArrowLeft className="size-4" />
        Administração
      </Link>
      <PageHeader titulo="Qualidade de dados" descricao="Encontre duplicidades, complete informações e mantenha os vínculos corretos." />
      <Metricas colunas={3}>
        <KpiCard rotulo="Duplicidades" valor={r ? plural(r.duplicidades, "grupo", "grupos") : "—"} detalhe="Revisão antes de unir" carregando={resumo.isPending} />
        <KpiCard rotulo="Dados incompletos" valor={r ? plural(r.incompletos, "cadastro", "cadastros") : "—"} detalhe="Complemento conforme a ação" carregando={resumo.isPending} />
        <KpiCard rotulo="Vínculos a revisar" valor={r ? plural(r.vinculos, "registro", "registros") : "—"} detalhe="Contexto correto entre as áreas" carregando={resumo.isPending} />
      </Metricas>
      <div role="tablist" aria-label="Qualidade de dados" className="mb-5 flex flex-wrap gap-2">
        {ABAS.map((a) => (
          <button
            key={a.id}
            role="tab"
            type="button"
            aria-selected={aba === a.id}
            onClick={() => setAba(a.id)}
            className={cn(
              "rounded-[7px] border px-4 py-2 text-sm transition",
              aba === a.id ? "border-primary bg-primary font-semibold text-primary-foreground" : "border-line bg-surface hover:border-primary",
            )}
          >
            {a.rotulo}
          </button>
        ))}
      </div>
      <div role="tabpanel">
        {aba === "duplicidades" && <AbaDuplicidades podeEditar={pode("nucleo.cadastros.editar")} />}
        {aba === "incompletos" && <AbaIncompletos />}
        {aba === "vinculos" && <AbaVinculos />}
        {aba === "unioes" && <AbaUnioes />}
      </div>
    </>
  );
}
