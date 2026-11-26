"use client";

/**
 * Drawers do funil: "Criar funil de vendas" (protótipo `newFunnel`, já com a lista de etapas editável) e
 * "Etapas · {funil}" (`editFunnel`). Cada etapa: Nome, Objetivo (até 200), Descrição (até 1500), probabilidade,
 * limite de dias e critérios; objetivo e descrição têm "✧ Escrever com IA".
 * Ganha e Perdida são resultados finais, não etapas. Probabilidade é parâmetro configurado, não previsão de IA.
 *
 * Backend: `POST /comercial/funis` `{nome, etapas: EtapaEntrada[]}` · `PUT /comercial/funis/{id}/etapas` ·
 * `POST /comercial/funis/etapas/escrever` (IA desligada → mensagem pronta do servidor no toast).
 */
import { useMutation } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Loader2, Plus, Trash2 } from "lucide-react";
import { useId, useState } from "react";

import { CampoDrawer, Drawer, LinhaCampos } from "@/components/flic/drawer";
import { notificar } from "@/components/flic/toast";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import {
  type EscreverEtapaIn,
  type EscreverEtapaOut,
  type EtapaEntrada,
  type Funil,
  LIMITE_DESCRICAO_ETAPA,
  LIMITE_OBJETIVO_ETAPA,
} from "@/lib/tipos-comercial";

import { useInvalidarComercial } from "./dados";

const MSG_ETAPAS = "Defina pelo menos duas etapas únicas, sem Ganha ou Perdida";
const DICA_DESCRICAO = "As informações da etapa ficarão visíveis em detalhes da negociação.";

function etapasValidas(nomes: string[]) {
  const chaves = nomes.map((n) => n.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase());
  return nomes.length >= 2 && new Set(chaves).size === chaves.length && !chaves.some((c) => ["ganha", "perdida", "ganho", "perdido"].includes(c));
}

interface EtapaEdicao {
  chave: string;
  id: number | null;
  nome: string;
  probabilidade: string;
  limite_dias: string;
  objetivo: string;
  descricao: string;
  criterios: string;
}

let seq = 0;
const novaChave = () => `nova-${++seq}`;

function etapaVazia(nome = "", probabilidade = "50"): EtapaEdicao {
  return { chave: novaChave(), id: null, nome, probabilidade, limite_dias: "7", objetivo: "", descricao: "", criterios: "" };
}

const ETAPAS_SUGERIDAS: [string, string][] = [
  ["Entrada", "10"],
  ["Qualificação", "25"],
  ["Discovery", "40"],
  ["Proposta", "60"],
  ["Negociação", "80"],
];

function paraEntrada(e: EtapaEdicao): EtapaEntrada {
  return {
    ...(e.id != null ? { id: e.id } : {}),
    nome: e.nome.trim(),
    probabilidade: Number(e.probabilidade),
    limite_dias: e.limite_dias === "" ? null : Number(e.limite_dias),
    objetivo: e.objetivo.trim() || null,
    descricao: e.descricao.trim() || null,
    criterios: e.criterios.trim() || null,
  };
}

/** Confere a lista antes de enviar; devolve a mensagem do problema ou null. */
function problemaEtapas(etapas: EtapaEdicao[]): string | null {
  if (etapas.some((e) => !e.nome.trim()) || !etapasValidas(etapas.map((e) => e.nome.trim()))) return MSG_ETAPAS;
  if (etapas.some((e) => e.probabilidade === "" || Number(e.probabilidade) < 0 || Number(e.probabilidade) > 100)) {
    return "Informe a probabilidade de cada etapa, de 0 a 100%.";
  }
  if (etapas.some((e) => e.limite_dias === "" || !(Number.isInteger(Number(e.limite_dias)) && Number(e.limite_dias) >= 1))) {
    return "Informe o limite de permanência (dias) de cada etapa.";
  }
  if (etapas.some((e) => e.objetivo.length > LIMITE_OBJETIVO_ETAPA || e.descricao.length > LIMITE_DESCRICAO_ETAPA)) {
    return "Objetivo até 200 caracteres e descrição até 1.500.";
  }
  return null;
}

// ------------------------------------------------------------------------------------------------ criar funil
export function NovoFunilDrawer({ aberto, onFechar, aoCriar }: { aberto: boolean; onFechar: () => void; aoCriar?: (f: Funil) => void }) {
  return (
    <Drawer aberto={aberto} onFechar={onFechar} largura="metade" titulo="Criar funil de vendas" descricao="Nome do funil e as etapas, na ordem do processo.">
      {aberto && <NovoFunilCorpo onFechar={onFechar} aoCriar={aoCriar} />}
    </Drawer>
  );
}

function NovoFunilCorpo({ onFechar, aoCriar }: { onFechar: () => void; aoCriar?: (f: Funil) => void }) {
  const invalidar = useInvalidarComercial();
  const [nome, setNome] = useState("");
  const [etapas, setEtapas] = useState<EtapaEdicao[]>(() => ETAPAS_SUGERIDAS.map(([n, p]) => etapaVazia(n, p)));
  const criar = useMutation({
    mutationFn: () => api.post<Funil>("/comercial/funis", { nome: nome.trim(), etapas: etapas.map(paraEntrada) }),
    onSuccess: (f) => {
      invalidar();
      notificar("Funil criado com as etapas");
      aoCriar?.(f);
      onFechar();
    },
  });

  function enviar(ev: React.FormEvent) {
    ev.preventDefault();
    const problema = problemaEtapas(etapas);
    if (problema) {
      notificar(problema);
      return;
    }
    criar.mutate();
  }

  return (
    <form onSubmit={enviar}>
      <CampoDrawer rotulo="Nome do funil" obrigatorio>
        <Input value={nome} onChange={(e) => setNome(e.target.value)} required placeholder="Ex.: Novos negócios" maxLength={120} />
      </CampoDrawer>
      <h3 className="mt-6 mb-3 text-sm font-bold">Etapas</h3>
      <EditorEtapas etapas={etapas} onChange={setEtapas} funilNome={nome} />
      <p className="mt-3 text-xs text-muted">Ganha e Perdida são resultados finais. As etapas são exclusivas deste funil.</p>
      <div className="mt-5 flex gap-2">
        <Button type="submit" disabled={criar.isPending}>
          {criar.isPending && <Loader2 className="animate-spin" />}
          Criar funil
        </Button>
        <Button type="button" variant="outline" onClick={onFechar}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}

// ------------------------------------------------------------------------------------------------ configurar etapas
export function EtapasDrawer({ funil, aberto, onFechar }: { funil: Funil | null; aberto: boolean; onFechar: () => void }) {
  return (
    <Drawer aberto={aberto && !!funil} onFechar={onFechar} largura="metade" titulo={funil ? `Etapas · ${funil.nome}` : "Etapas"}>
      {aberto && funil && <EtapasCorpo key={funil.id} funil={funil} onFechar={onFechar} />}
    </Drawer>
  );
}

function EtapasCorpo({ funil, onFechar }: { funil: Funil; onFechar: () => void }) {
  const invalidar = useInvalidarComercial();
  const [etapas, setEtapas] = useState<EtapaEdicao[]>(() =>
    funil.etapas.map((e) => ({
      chave: String(e.id),
      id: e.id,
      nome: e.nome,
      probabilidade: String(e.probabilidade),
      limite_dias: e.limite_dias == null ? "" : String(e.limite_dias),
      objetivo: e.objetivo ?? "",
      descricao: e.descricao ?? "",
      criterios: e.criterios ?? "",
    })),
  );
  const salvar = useMutation({
    mutationFn: () => api.put<Funil>(`/comercial/funis/${funil.id}/etapas`, { etapas: etapas.map(paraEntrada) }),
    onSuccess: () => {
      invalidar();
      notificar("Etapas do funil atualizadas");
      onFechar();
    },
  });

  function enviar(ev: React.FormEvent) {
    ev.preventDefault();
    const problema = problemaEtapas(etapas);
    if (problema) {
      notificar(problema);
      return;
    }
    salvar.mutate();
  }

  return (
    <form onSubmit={enviar}>
      <EditorEtapas etapas={etapas} onChange={setEtapas} funilNome={funil.nome} />
      <p className="mt-3 text-xs text-muted">
        Probabilidades são parâmetros configurados, não previsões de IA. Etapas com oportunidades não podem ser removidas.
      </p>
      <div className="mt-5 flex gap-2">
        <Button type="submit" disabled={salvar.isPending}>
          {salvar.isPending && <Loader2 className="animate-spin" />}
          Salvar configuração
        </Button>
        <Button type="button" variant="outline" onClick={onFechar}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}

// ------------------------------------------------------------------------------------------------ editor
function EditorEtapas({ etapas, onChange, funilNome }: { etapas: EtapaEdicao[]; onChange: (l: EtapaEdicao[]) => void; funilNome: string }) {
  const alterar = (i: number, campo: keyof EtapaEdicao, valor: string) => onChange(etapas.map((e, j) => (j === i ? { ...e, [campo]: valor } : e)));
  const mover = (i: number, d: -1 | 1) => {
    const j = i + d;
    if (j < 0 || j >= etapas.length) return;
    const l = [...etapas];
    [l[i], l[j]] = [l[j], l[i]];
    onChange(l);
  };
  const nomes = etapas.map((e) => e.nome.trim()).filter(Boolean);

  return (
    <>
      {etapas.map((e, i) => (
        <section key={e.chave} className="card-surface mb-3 p-4" aria-label={`Etapa ${i + 1}`}>
          <div className="flex items-end gap-2">
            <span className="num mb-2 text-xs text-muted">{i + 1}.</span>
            <div className="min-w-0 flex-1">
              <CampoDrawer rotulo="Nome da etapa" obrigatorio>
                <Input value={e.nome} onChange={(x) => alterar(i, "nome", x.target.value)} className="font-semibold" maxLength={80} required />
              </CampoDrawer>
            </div>
            <Button type="button" variant="outline" size="icon" aria-label="Subir etapa" onClick={() => mover(i, -1)} disabled={i === 0}>
              <ArrowUp />
            </Button>
            <Button type="button" variant="outline" size="icon" aria-label="Descer etapa" onClick={() => mover(i, 1)} disabled={i === etapas.length - 1}>
              <ArrowDown />
            </Button>
            <Button type="button" variant="outline" size="icon" aria-label="Remover etapa" onClick={() => onChange(etapas.filter((_, j) => j !== i))}>
              <Trash2 />
            </Button>
          </div>
          <TextoEtapa
            campo="objetivo"
            rotulo="Objetivo da etapa"
            limite={LIMITE_OBJETIVO_ETAPA}
            valor={e.objetivo}
            onChange={(v) => alterar(i, "objetivo", v)}
            pedido={{ funil_nome: funilNome.trim() || null, etapa_nome: e.nome.trim(), etapas_do_funil: nomes }}
          />
          <TextoEtapa
            campo="descricao"
            rotulo="Descrição da etapa"
            limite={LIMITE_DESCRICAO_ETAPA}
            valor={e.descricao}
            onChange={(v) => alterar(i, "descricao", v)}
            dica={DICA_DESCRICAO}
            pedido={{ funil_nome: funilNome.trim() || null, etapa_nome: e.nome.trim(), etapas_do_funil: nomes }}
          />
          <LinhaCampos>
            <CampoDrawer rotulo="Probabilidade configurada (%)" obrigatorio>
              <Input type="number" min={0} max={100} required value={e.probabilidade} onChange={(x) => alterar(i, "probabilidade", x.target.value)} />
            </CampoDrawer>
            <CampoDrawer rotulo="Limite de permanência (dias)" obrigatorio>
              <Input type="number" min={1} required value={e.limite_dias} onChange={(x) => alterar(i, "limite_dias", x.target.value)} />
            </CampoDrawer>
          </LinhaCampos>
          <CampoDrawer rotulo="Critérios e campos exigidos">
            <Input value={e.criterios} onChange={(x) => alterar(i, "criterios", x.target.value)} />
          </CampoDrawer>
        </section>
      ))}
      <Button type="button" variant="outline" size="sm" onClick={() => onChange([...etapas, etapaVazia()])}>
        <Plus /> Etapa
      </Button>
    </>
  );
}

/** Texto da etapa com contador de caracteres e "✧ Escrever com IA". */
function TextoEtapa({
  campo,
  rotulo,
  limite,
  valor,
  onChange,
  dica,
  pedido,
}: {
  campo: EscreverEtapaIn["campo"];
  rotulo: string;
  limite: number;
  valor: string;
  onChange: (v: string) => void;
  dica?: string;
  pedido: Omit<EscreverEtapaIn, "campo" | "texto_atual">;
}) {
  const idCampo = useId();
  const escrever = useMutation({
    mutationFn: () => api.post<EscreverEtapaOut>("/comercial/funis/etapas/escrever", { ...pedido, campo, texto_atual: valor.trim() || null }),
    onSuccess: (r) => onChange(r.texto.slice(0, limite)),
  });
  return (
    <div className="mt-[17px]">
      <div className="mb-[7px] flex items-center justify-between gap-2">
        <label htmlFor={idCampo} className="text-xs">
          {rotulo}
        </label>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          disabled={escrever.isPending}
          onClick={() => {
            if (!pedido.etapa_nome) {
              notificar("Dê um nome à etapa antes de pedir o texto à IA.");
              return;
            }
            escrever.mutate();
          }}
        >
          {escrever.isPending ? <Loader2 className="animate-spin" /> : <span className="text-accent">✧</span>} Escrever com IA
        </Button>
      </div>
      <Textarea id={idCampo} value={valor} maxLength={limite} rows={campo === "descricao" ? 4 : 2} onChange={(e) => onChange(e.target.value)} />
      <div className="mt-1 flex justify-between gap-2 text-xs text-muted">
        <span>{dica}</span>
        <span className="num shrink-0">
          {valor.length}/{limite}
        </span>
      </div>
    </div>
  );
}
