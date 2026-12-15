"use client";

/**
 * TelaModelos — "Modelos de e-mail" (Comercial e Núcleo › Governança de ajustes):
 * o mesmo componente, filtrado pela classificação do modelo (comercial · financeiro · geral).
 *
 * Props:
 *  - `embutida?: boolean`                         sem cabeçalho de página (vive dentro de uma aba)
 *  - `classificacoes?: ClassificacaoModelo[]`     classificações listadas (padrão: todas). Comercial = comercial + geral.
 *  - `classificacaoPadrao?: ClassificacaoModelo`  classificação de um modelo novo (padrão: a primeira da lista)
 *
 * Backend: `GET /comercial/modelos?classificacao=a,b` (filtro opcional; sem ele, todas). O filtro também é aplicado aqui,
 * para a tela já sair certa enquanto o servidor não publicar a coluna (modelo sem classificação = comercial).
 * Sem status: todo modelo salvo fica pronto para uso. O botão "Variáveis" abre o painel `PainelVariaveis`
 * (`GET /comercial/modelos/variaveis`): Geral, Oportunidade, Empresa, Pessoas (Contatos) e Produtos e serviços, cada um com
 * campos padrões e personalizados; clicar copia a variável.
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { Braces, Copy, Loader2, Mail } from "lucide-react";
import { useState } from "react";

import { Anexos } from "@/components/flic/anexos";
import { BarraFiltros } from "@/components/flic/barra-filtros";
import { DataTable, type Coluna } from "@/components/flic/data-table";
import { CampoDrawer, Drawer } from "@/components/flic/drawer";
import { Etiqueta, type TomEtiqueta } from "@/components/flic/etiqueta";
import { useAtalhoNovo } from "@/components/flic/eventos";
import { NativeSelect } from "@/components/flic/form";
import { PageHeader } from "@/components/flic/page-header";
import { notificar } from "@/components/flic/toast";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  CANAIS_MODELO,
  CLASSIFICACOES_MODELO,
  type CanalModelo,
  type ClassificacaoModelo,
  FINALIDADES_MODELO,
  type FinalidadeModelo,
  type ModeloComunicacao,
  type PreviaModelo,
  type VariaveisModelos,
} from "@/lib/tipos-comercial";

import { lerForm, nulo, useInvalidarComercial, useOpcoes } from "./dados";

/** Sem a rota de variáveis no servidor: as variáveis básicas que o renderizador sempre aceitou. */
const VARIAVEIS_BASICAS: VariaveisModelos = {
  grupos: [
    {
      nome: "Geral",
      secoes: [
        {
          nome: "Campos padrões",
          variaveis: [
            { chave: "usuario.nome", rotulo: "Usuário" },
            { chave: "responsavel.nome", rotulo: "Responsável da oportunidade" },
          ],
        },
      ],
    },
    { nome: "Oportunidade", secoes: [{ nome: "Campos padrões", variaveis: [{ chave: "oportunidade.titulo", rotulo: "Título" }] }] },
    { nome: "Empresa", secoes: [{ nome: "Campos padrões", variaveis: [{ chave: "empresa.nome", rotulo: "Nome" }] }] },
    { nome: "Pessoas (Contatos)", secoes: [{ nome: "Campos padrões", variaveis: [{ chave: "contato.nome", rotulo: "Nome" }] }] },
  ],
};
const rotuloCanal = (c: string) => CANAIS_MODELO.find((x) => x.valor === c)?.rotulo ?? c;
const rotuloFinalidade = (c: string) => FINALIDADES_MODELO.find((x) => x.valor === c)?.rotulo ?? c;
const classificacaoDe = (m: ModeloComunicacao): ClassificacaoModelo => m.classificacao ?? "comercial";
const rotuloClassificacao = (c: ClassificacaoModelo) => CLASSIFICACOES_MODELO.find((x) => x.valor === c)?.rotulo ?? c;
const TOM_CLASSIFICACAO: Record<ClassificacaoModelo, TomEtiqueta> = { comercial: "azul", financeiro: "amber", geral: "neutra" };

const TODAS: ClassificacaoModelo[] = CLASSIFICACOES_MODELO.map((c) => c.valor);

export function TelaModelos({
  embutida,
  classificacoes = TODAS,
  classificacaoPadrao,
}: {
  embutida?: boolean;
  classificacoes?: ClassificacaoModelo[];
  classificacaoPadrao?: ClassificacaoModelo;
}) {
  const { pode } = useAuth();
  const editar = pode("comercial.recursos.editar");
  const [q, setQ] = useState("");
  const [canal, setCanal] = useState("todos");
  const [classe, setClasse] = useState<ClassificacaoModelo | "todas">("todas");
  const [form, setForm] = useState<{ aberto: boolean; m: ModeloComunicacao | null }>({ aberto: false, m: null });
  const [previa, setPrevia] = useState<ModeloComunicacao | null>(null);
  const [variaveis, setVariaveis] = useState(false);
  useAtalhoNovo(() => editar && setForm({ aberto: true, m: null }));

  const { data, isPending } = useQuery({
    queryKey: ["comercial", "modelos", q, canal, classe, classificacoes.join(",")],
    queryFn: () =>
      api.get<ModeloComunicacao[]>("/comercial/modelos", {
        q,
        canal: canal === "todos" ? undefined : canal,
        classificacao: classe !== "todas" ? classe : classificacoes.length < TODAS.length ? classificacoes.join(",") : undefined,
        incluir_inativos: true,
      }),
  });
  const lista = (data ?? []).filter((m) => {
    const c = classificacaoDe(m);
    return classificacoes.includes(c) && (classe === "todas" || c === classe);
  });

  const colunas: Coluna<ModeloComunicacao>[] = [
    {
      id: "nome",
      titulo: "Nome",
      celula: (m) => (
        <>
          <strong>{m.nome}</strong>
          {!m.ativo && (
            <Etiqueta className="ml-1.5" tom="amber">
              Inativo
            </Etiqueta>
          )}
          <p className="text-muted">{m.assunto ?? "Sem assunto"}</p>
        </>
      ),
    },
    { id: "canal", titulo: "Canal", celula: (m) => rotuloCanal(m.canal) },
    { id: "fin", titulo: "Finalidade", celula: (m) => rotuloFinalidade(m.finalidade) },
    {
      id: "classe",
      titulo: "Classificação",
      celula: (m) => <Etiqueta tom={TOM_CLASSIFICACAO[classificacaoDe(m)]}>{rotuloClassificacao(classificacaoDe(m))}</Etiqueta>,
    },
    {
      id: "cmd",
      titulo: "Comandos",
      celula: (m) => (
        <Button
          size="sm"
          variant="outline"
          onClick={(e) => {
            e.stopPropagation();
            setPrevia(m);
          }}
        >
          Pré-visualizar
        </Button>
      ),
    },
  ];

  const botaoNovo = editar ? <Button onClick={() => setForm({ aberto: true, m: null })}>+ Novo registro</Button> : undefined;
  const botaoVariaveis = (
    <Button variant="outline" onClick={() => setVariaveis(true)}>
      <Braces /> Variáveis
    </Button>
  );

  return (
    <>
      {embutida ? (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-muted">Mensagens com variáveis do registro. Nada é enviado daqui.</p>
          <div className="flex flex-wrap gap-2">
            {botaoVariaveis}
            {botaoNovo}
          </div>
        </div>
      ) : (
        <PageHeader
          titulo="Modelos de e-mail"
          descricao="Roteiros e mensagens com variáveis do registro. Nada é enviado daqui."
          acoes={botaoVariaveis}
          acao={botaoNovo}
        />
      )}
      <BarraFiltros
        busca={{ valor: q, onChange: setQ, placeholder: "Filtrar registros desta tela" }}
        chips={{ opcoes: [{ valor: "todos", rotulo: "Todos" }, ...CANAIS_MODELO.map((c) => ({ valor: c.valor, rotulo: c.rotulo }))], valor: canal, onChange: setCanal }}
        exportar={{
          nome: "modelos-email",
          linhas: lista,
          colunas: [
            { titulo: "Nome", valor: (m: ModeloComunicacao) => m.nome },
            { titulo: "Canal", valor: (m: ModeloComunicacao) => rotuloCanal(m.canal) },
            { titulo: "Finalidade", valor: (m: ModeloComunicacao) => rotuloFinalidade(m.finalidade) },
            { titulo: "Classificação", valor: (m: ModeloComunicacao) => rotuloClassificacao(classificacaoDe(m)) },
            { titulo: "Assunto", valor: (m: ModeloComunicacao) => m.assunto ?? "" },
            { titulo: "Ativo", valor: (m: ModeloComunicacao) => (m.ativo ? "Sim" : "Não") },
          ],
        }}
      >
        {classificacoes.length > 1 && (
          <NativeSelect
            aria-label="Classificação"
            className="w-auto min-w-[190px]"
            value={classe}
            onChange={(e) => setClasse(e.target.value as ClassificacaoModelo | "todas")}
          >
            <option value="todas">Todas as classificações</option>
            {classificacoes.map((c) => (
              <option key={c} value={c}>
                {rotuloClassificacao(c)}
              </option>
            ))}
          </NativeSelect>
        )}
      </BarraFiltros>
      <DataTable
        colunas={colunas}
        linhas={isPending ? undefined : lista}
        chave={(m) => m.id}
        onLinha={(m) => setForm({ aberto: true, m })}
        carregando={isPending}
        vazio={{ icone: Mail, titulo: "Nenhum modelo ainda.", descricao: "Use “Novo registro” para começar." }}
      />
      <Drawer
        aberto={form.aberto}
        onFechar={() => setForm({ aberto: false, m: null })}
        titulo={form.m ? "Editar · Modelos de e-mail" : "Novo registro · Modelos de e-mail"}
      >
        {form.aberto && (
          <FormModelo
            key={form.m?.id ?? "novo"}
            m={form.m}
            editar={editar}
            classificacoes={classificacoes}
            classificacaoPadrao={classificacaoPadrao ?? classificacoes[0] ?? "comercial"}
            onFechar={() => setForm({ aberto: false, m: null })}
            onVariaveis={() => setVariaveis(true)}
          />
        )}
        {form.aberto && <Anexos objeto="modelo" id={form.m?.id} className="mt-6" />}
      </Drawer>
      <Drawer aberto={!!previa} onFechar={() => setPrevia(null)} titulo={previa ? `Prévia · ${previa.nome}` : undefined}>
        {previa && <Previa key={previa.id} m={previa} />}
      </Drawer>
      <PainelVariaveis aberto={variaveis} onFechar={() => setVariaveis(false)} />
    </>
  );
}

function FormModelo({
  m,
  editar,
  classificacoes,
  classificacaoPadrao,
  onFechar,
  onVariaveis,
}: {
  m: ModeloComunicacao | null;
  editar: boolean;
  classificacoes: ClassificacaoModelo[];
  classificacaoPadrao: ClassificacaoModelo;
  onFechar: () => void;
  onVariaveis: () => void;
}) {
  const invalidar = useInvalidarComercial();
  const atual = m ? classificacaoDe(m) : classificacaoPadrao;
  // a classificação atual sempre aparece, mesmo fora das que esta tela lista
  const opcoesClasse = classificacoes.includes(atual) ? classificacoes : [atual, ...classificacoes];
  const salvar = useMutation({
    mutationFn: (corpo: Record<string, unknown>) =>
      m ? api.patch<ModeloComunicacao>(`/comercial/modelos/${m.id}`, corpo) : api.post<ModeloComunicacao>("/comercial/modelos", corpo),
    onSuccess: () => {
      invalidar();
      notificar("Modelo salvo");
      onFechar();
    },
  });
  const ativar = useMutation({
    mutationFn: (ativo: boolean) => api.patch<ModeloComunicacao>(`/comercial/modelos/${m?.id}`, { ativo }),
    onSuccess: (r) => {
      invalidar();
      notificar(r.ativo ? "Modelo reativado" : "Modelo inativado");
      onFechar();
    },
  });
  return (
    <form
      id="form-modelo"
      onSubmit={(e) => {
        e.preventDefault();
        const f = lerForm(e.currentTarget);
        salvar.mutate({
          nome: f.nome.trim(),
          canal: f.canal as CanalModelo,
          finalidade: f.finalidade as FinalidadeModelo,
          classificacao: f.classificacao as ClassificacaoModelo,
          assunto: nulo(f.assunto),
          conteudo: f.conteudo,
        });
      }}
    >
      <fieldset disabled={!editar}>
        <CampoDrawer rotulo="Nome" obrigatorio>
          <Input name="nome" required defaultValue={m?.nome ?? ""} maxLength={150} />
        </CampoDrawer>
        <CampoDrawer rotulo="Canal" obrigatorio>
          <NativeSelect name="canal" defaultValue={m?.canal ?? "email"}>
            {CANAIS_MODELO.map((c) => (
              <option key={c.valor} value={c.valor}>
                {c.rotulo}
              </option>
            ))}
          </NativeSelect>
        </CampoDrawer>
        <CampoDrawer rotulo="Finalidade" obrigatorio>
          <NativeSelect name="finalidade" defaultValue={m?.finalidade ?? "prospeccao"}>
            {FINALIDADES_MODELO.map((c) => (
              <option key={c.valor} value={c.valor}>
                {c.rotulo}
              </option>
            ))}
          </NativeSelect>
        </CampoDrawer>
        <CampoDrawer rotulo="Classificação" obrigatorio dica="Comercial aparece no Comercial; Financeiro, nas cobranças; Geral, nos dois.">
          <NativeSelect name="classificacao" defaultValue={atual}>
            {opcoesClasse.map((c) => (
              <option key={c} value={c}>
                {rotuloClassificacao(c)}
              </option>
            ))}
          </NativeSelect>
        </CampoDrawer>
        <CampoDrawer rotulo="Assunto">
          <Input name="assunto" defaultValue={m?.assunto ?? ""} maxLength={200} />
        </CampoDrawer>
        <CampoDrawer
          rotulo="Conteúdo / roteiro"
          obrigatorio
          dica={
            <>
              Use variáveis como {"{{contato.nome}}"} ou {"{{empresa.nome}}"}.{" "}
              <button type="button" className="font-semibold text-primary hover:underline" onClick={onVariaveis}>
                Ver todas as variáveis
              </button>
            </>
          }
        >
          <Textarea name="conteudo" required rows={7} defaultValue={m?.conteudo ?? "Olá, {{contato.nome}}! "} />
        </CampoDrawer>
      </fieldset>
      {m && m.variaveis.length > 0 && <p className="mt-3 text-xs text-muted">Variáveis usadas: {m.variaveis.map((v) => `{{${v}}}`).join(", ")}</p>}
      {editar && (
        <div className="mt-5 flex flex-wrap gap-2">
          <Button type="submit" disabled={salvar.isPending}>
            {salvar.isPending && <Loader2 className="animate-spin" />}
            Salvar registro
          </Button>
          {m && (
            <Button type="button" variant="outline" disabled={ativar.isPending} onClick={() => ativar.mutate(!m.ativo)}>
              {m.ativo ? "Inativar" : "Reativar"}
            </Button>
          )}
          <Button type="button" variant="ghost" onClick={onFechar}>
            Cancelar
          </Button>
        </div>
      )}
      <p className="mt-4 text-xs text-muted">Modelo não envia nada: envio exige canal conectado e autorizado em Integrações.</p>
    </form>
  );
}

function Previa({ m }: { m: ModeloComunicacao }) {
  const { data: opcoes } = useOpcoes();
  const [opId, setOpId] = useState("");
  const gerar = useMutation({
    mutationFn: () => api.post<PreviaModelo>(`/comercial/modelos/${m.id}/previa`, { oportunidade_id: opId ? Number(opId) : null }),
  });
  return (
    <>
      <CampoDrawer rotulo="Oportunidade para preencher as variáveis">
        <NativeSelect value={opId} onChange={(e) => setOpId(e.target.value)}>
          <option value="">Sem oportunidade (variáveis ficam visíveis)</option>
          {(opcoes?.oportunidades ?? []).map((o) => (
            <option key={o.id} value={o.id}>
              {o.nome}
            </option>
          ))}
        </NativeSelect>
      </CampoDrawer>
      <Button className="mt-4" disabled={gerar.isPending} onClick={() => gerar.mutate()}>
        Pré-visualizar
      </Button>
      {gerar.data && (
        <div className="mt-4 rounded-[10px] border border-line bg-subtle p-4 text-sm">
          {gerar.data.assunto && (
            <p className="mb-2">
              <strong>Assunto:</strong> {gerar.data.assunto}
            </p>
          )}
          <p className="whitespace-pre-wrap">{gerar.data.conteudo}</p>
          {gerar.data.faltando.length > 0 && (
            <p className="mt-3 text-xs text-amber-ink">Sem valor no registro: {gerar.data.faltando.map((v) => `{{${v}}}`).join(", ")}</p>
          )}
        </div>
      )}
      <p className="mt-4 text-xs text-muted">Prévia para revisão. Nenhuma mensagem é enviada.</p>
    </>
  );
}

/** Painel "Variáveis": lista organizada por objeto (campos padrões e personalizados); clicar copia a variável. */
export function PainelVariaveis({ aberto, onFechar }: { aberto: boolean; onFechar: () => void }) {
  const { data, isPending, isError } = useQuery({
    queryKey: ["comercial", "modelos", "variaveis"],
    queryFn: () => api.get<VariaveisModelos>("/comercial/modelos/variaveis"),
    enabled: aberto,
    staleTime: 5 * 60_000,
    retry: false,
    meta: { silencioso: true },
  });
  const v = data ?? (isError ? VARIAVEIS_BASICAS : null);

  async function copiar(chave: string) {
    const texto = `{{${chave}}}`;
    try {
      await navigator.clipboard.writeText(texto);
      notificar(`Copiado: ${texto}`);
    } catch {
      notificar(`Copie manualmente: ${texto}`);
    }
  }

  return (
    <Drawer aberto={aberto} onFechar={onFechar} largura="estreito" rotulo="MODELOS DE E-MAIL" titulo="Variáveis" descricao="Clique para copiar e cole no assunto ou no conteúdo.">
      {isPending && !v ? (
        <p className="text-sm text-muted">Carregando variáveis…</p>
      ) : (
        <div className="space-y-5">
          {(v?.grupos ?? []).map((g) => (
            <section key={g.nome}>
              <h3 className="text-sm font-bold">{g.nome}</h3>
              {g.secoes.map((sec) => (
                <div key={sec.nome} className="mt-2">
                  <p className="eyebrow">{sec.nome}</p>
                  {sec.variaveis.length === 0 ? (
                    <p className="mt-1 text-xs text-muted">Nenhum campo.</p>
                  ) : (
                    <ul className="mt-1 divide-y divide-line rounded-[8px] border border-line">
                      {sec.variaveis.map((x) => (
                        <li key={x.chave}>
                          <button
                            type="button"
                            onClick={() => copiar(x.chave)}
                            className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm hover:bg-subtle"
                            title="Copiar"
                          >
                            <span className="min-w-0">
                              <span className="block truncate">{x.rotulo}</span>
                              <code className="num block truncate text-xs text-muted">{`{{${x.chave}}}`}</code>
                            </span>
                            <Copy className="size-3.5 shrink-0 text-muted" aria-hidden />
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </section>
          ))}
          {(v?.observacoes?.length ? v.observacoes : ["Assinatura padrão: a da organização; se não houver, a do usuário.", "Produto: o primeiro item das condições comerciais da oportunidade."]).map((t) => (
            <p key={t} className="text-xs text-muted">
              {t}
            </p>
          ))}
        </div>
      )}
    </Drawer>
  );
}
