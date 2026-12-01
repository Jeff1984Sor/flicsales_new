"use client";

/**
 * E-mails da oportunidade — aba "E-mails" do detalhe.
 *
 *  - `<EmailsOportunidade oportunidade editar onCriar />` lista os e-mails registrados na oportunidade
 *        (GET /comercial/oportunidades/{id}/emails) com o botão "+ Criar e-mail".
 *  - `<CriarEmailDrawer>` e-mail avulso: De (usuário, somente leitura), Para (só contatos associados à oportunidade,
 *        vários), CC e BCC livres, Assunto, "Selecionar modelo de e-mail" (modal com a lista e "Configurar modelos")
 *        que preenche assunto e corpo já renderizados (POST /comercial/modelos/{id}/previa). Envia por
 *        POST /comercial/oportunidades/{id}/enviar-email; vira comunicação e evento no histórico. Opt-out bloqueia.
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { Loader2, Mail, Send } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { CampoDrawer, Drawer } from "@/components/flic/drawer";
import { EmailChips, emailsValidos } from "@/components/flic/email-chips";
import { EmptyState } from "@/components/flic/empty-state";
import { Etiqueta } from "@/components/flic/etiqueta";
import { NativeSelect } from "@/components/flic/form";
import { FormDialog } from "@/components/flic/form-dialog";
import { notificar } from "@/components/flic/toast";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { data, dataHora } from "@/lib/format";
import type { Comunicacao, EmailOportunidadeIn, ModeloComunicacao, Oportunidade, PreviaModelo } from "@/lib/tipos-comercial";
import type { EnvioEmailOut, StatusEnvio } from "@/lib/types";
import { cn } from "@/lib/utils";

import { useContatosOportunidade } from "./contatos-oportunidade";
import { CHAVE, useInvalidarComercial } from "./dados";

export function EmailsOportunidade({ oportunidade: o, podeEnviar, onCriar }: { oportunidade: Oportunidade; podeEnviar: boolean; onCriar: () => void }) {
  const { data: emails, isPending } = useQuery({
    queryKey: [CHAVE, "oportunidade", o.id, "emails"],
    queryFn: () => api.get<Comunicacao[]>(`/comercial/oportunidades/${o.id}/emails`),
    meta: { silencioso: true },
  });
  const [aberto, setAberto] = useState<number | null>(null);

  return (
    <section aria-label="E-mails">
      <div className="mb-3 flex items-center justify-between gap-2">
        <p className="text-sm text-muted">E-mails enviados e registrados nesta oportunidade.</p>
        {podeEnviar && (
          <Button size="sm" onClick={onCriar}>
            + Criar e-mail
          </Button>
        )}
      </div>
      {isPending ? (
        <p className="text-sm text-muted">Carregando e-mails…</p>
      ) : (emails ?? []).length === 0 ? (
        <EmptyState icone={Mail} titulo="Nenhum e-mail ainda." descricao="E-mails criados aqui ficam no histórico da oportunidade." className="py-8" />
      ) : (
        <ul className="space-y-2">
          {(emails ?? []).map((c) => (
            <li key={c.id} className="rounded-[8px] border border-line">
              <button type="button" className="flex w-full items-start justify-between gap-3 p-3 text-left" onClick={() => setAberto(aberto === c.id ? null : c.id)}>
                <span className="min-w-0">
                  <strong className="block truncate text-sm">{c.titulo ?? "(sem assunto)"}</strong>
                  <span className="line-clamp-1 text-xs text-muted">{c.conteudo}</span>
                </span>
                <span className="shrink-0 text-xs text-muted">{c.data ? data(c.data) : dataHora(c.criado_em)}</span>
              </button>
              {aberto === c.id && <p className="border-t border-line p-3 text-sm whitespace-pre-line">{c.conteudo}</p>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function CriarEmailDrawer({ aberto, onFechar, oportunidade }: { aberto: boolean; onFechar: () => void; oportunidade: Oportunidade | null }) {
  return (
    <Drawer aberto={aberto && !!oportunidade} onFechar={onFechar} rotulo="OPORTUNIDADE / E-MAIL" titulo="Criar e-mail" descricao={oportunidade ? `${oportunidade.empresa_nome ?? "Sem empresa"} · ${oportunidade.titulo}` : undefined}>
      {aberto && oportunidade && <CorpoEmail key={oportunidade.id} oportunidade={oportunidade} onFechar={onFechar} />}
    </Drawer>
  );
}

function CorpoEmail({ oportunidade: o, onFechar }: { oportunidade: Oportunidade; onFechar: () => void }) {
  const invalidar = useInvalidarComercial();
  const contatos = useContatosOportunidade(o.id);
  const status = useQuery({
    queryKey: ["auth", "me", "envio"],
    queryFn: () => api.get<StatusEnvio>("/auth/me/envio"),
    retry: false,
    meta: { silencioso: true },
  });
  const [para, setPara] = useState<number[]>([]);
  const [mostrarCc, setMostrarCc] = useState(false);
  const [mostrarBcc, setMostrarBcc] = useState(false);
  const [cc, setCc] = useState<string[]>([]);
  const [bcc, setBcc] = useState<string[]>([]);
  const [assunto, setAssunto] = useState("");
  const [corpo, setCorpo] = useState("");
  const [modeloId, setModeloId] = useState<number | null>(null);
  const [faltando, setFaltando] = useState<string[]>([]);
  const [modal, setModal] = useState(false);

  const comEmail = (contatos.data ?? []).filter((c) => !!c.email);
  const podeEnviar = status.data?.pode_enviar === true;

  const enviar = useMutation({
    mutationFn: (dados: EmailOportunidadeIn) => api.post<EnvioEmailOut>(`/comercial/oportunidades/${o.id}/enviar-email`, dados),
    onSuccess: (r) => {
      invalidar();
      notificar.sucesso(`E-mail enviado para ${r.enviado_para.join(", ")}`);
      if (r.registro) notificar.info(r.registro);
      onFechar();
    },
  });

  function aplicarModelo(m: ModeloComunicacao, p: PreviaModelo | null) {
    setModeloId(m.id);
    setAssunto(p?.assunto ?? m.assunto ?? assunto);
    setCorpo(p?.conteudo ?? m.conteudo);
    setFaltando(p ? p.faltando : m.variaveis);
  }

  function validar(): string | null {
    if (!para.length) return "Escolha ao menos um contato em Para.";
    if (!emailsValidos(cc) || !emailsValidos(bcc)) return "Há e-mail inválido em CC ou BCC.";
    if (!assunto.trim()) return "Informe o assunto.";
    if (!corpo.trim()) return "Escreva a mensagem.";
    return null;
  }

  return (
    <>
    <form
      onSubmit={(e) => {
        e.preventDefault();
        const erro = validar();
        if (erro) {
          notificar.erro(erro);
          return;
        }
        enviar.mutate({ para_pessoa_ids: para, cc, bcc, assunto: assunto.trim(), corpo, modelo_id: modeloId });
      }}
    >
      <CampoDrawer rotulo="De" obrigatorio>
        <Input value={status.data?.remetente ?? (status.isPending ? "Carregando…" : "Sem e-mail de envio configurado")} disabled readOnly />
      </CampoDrawer>
      <CampoDrawer rotulo="Para" obrigatorio dica="Somente contatos associados à negociação estão disponíveis para seleção.">
        {contatos.isPending ? (
          <p className="text-xs text-muted">Carregando contatos…</p>
        ) : comEmail.length === 0 ? (
          <p className="rounded-[8px] border border-line bg-subtle p-2.5 text-xs text-muted">Nenhum contato com e-mail associado. Associe contatos na oportunidade.</p>
        ) : (
          <ul className="divide-y divide-line rounded-[8px] border border-line">
            {comEmail.map((c) => {
              const marcado = para.includes(c.pessoa_id);
              return (
                <li key={c.pessoa_id} className={cn("flex items-center gap-2 px-3 py-2 text-sm", c.opt_out && "opacity-60")}>
                  <input
                    type="checkbox"
                    className="size-4 accent-primary"
                    aria-label={`Enviar para ${c.nome}`}
                    checked={marcado}
                    disabled={c.opt_out}
                    onChange={(e) => setPara((v) => (e.target.checked ? [...v, c.pessoa_id] : v.filter((x) => x !== c.pessoa_id)))}
                  />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium">{c.nome}</span>
                    <span className="block truncate text-xs text-muted">{c.email}</span>
                  </span>
                  {c.opt_out && <Etiqueta tom="amber">Não quer contato</Etiqueta>}
                </li>
              );
            })}
          </ul>
        )}
        <div className="mt-2 flex gap-3 text-xs">
          {!mostrarCc && (
            <button type="button" className="font-semibold text-primary" onClick={() => setMostrarCc(true)}>
              CC
            </button>
          )}
          {!mostrarBcc && (
            <button type="button" className="font-semibold text-primary" onClick={() => setMostrarBcc(true)}>
              BCC
            </button>
          )}
        </div>
      </CampoDrawer>
      {mostrarCc && (
        <CampoDrawer rotulo="CC">
          <EmailChips value={cc} onChange={setCc} placeholder="Cópia — Enter para adicionar" />
        </CampoDrawer>
      )}
      {mostrarBcc && (
        <CampoDrawer rotulo="BCC">
          <EmailChips value={bcc} onChange={setBcc} placeholder="Cópia oculta — Enter para adicionar" />
        </CampoDrawer>
      )}
      <CampoDrawer rotulo="Assunto" obrigatorio>
        <Input value={assunto} onChange={(e) => setAssunto(e.target.value)} maxLength={200} required />
      </CampoDrawer>
      <Button type="button" variant="outline" className="mt-3 w-full" onClick={() => setModal(true)}>
        Selecionar modelo de e-mail
      </Button>
      <CampoDrawer rotulo="Mensagem" obrigatorio>
        <Textarea value={corpo} onChange={(e) => setCorpo(e.target.value)} rows={12} required />
      </CampoDrawer>
      {faltando.length > 0 && (
        <p className="mt-2 rounded-[8px] bg-amber/15 p-2.5 text-xs text-amber-ink">Sem dado para: {faltando.join(", ")}. Revise antes de enviar.</p>
      )}
      <p className="mt-3 text-xs text-muted">O e-mail sai pela sua conta e fica registrado como comunicação da oportunidade.</p>
      <div className="mt-5 flex flex-wrap items-center gap-2">
        <Button type="submit" disabled={!podeEnviar || enviar.isPending}>
          {enviar.isPending ? <Loader2 className="animate-spin" /> : <Send />}
          Enviar
        </Button>
        <Button type="button" variant="outline" onClick={onFechar}>
          Cancelar
        </Button>
        {status.data && !podeEnviar && (
          <Button variant="link" size="sm" render={<Link href="/minha-conta" />}>
            Configurar e-mail de envio
          </Button>
        )}
      </div>
    </form>
    <ModelosEmailModal aberto={modal} onFechar={() => setModal(false)} oportunidadeId={o.id} aoEscolher={aplicarModelo} />
    </>
  );
}

/** Modal "Modelos de e-mail": escolhe um modelo de e-mail ativo; a prévia renderiza com os dados da oportunidade. */
function ModelosEmailModal({
  aberto,
  onFechar,
  oportunidadeId,
  aoEscolher,
}: {
  aberto: boolean;
  onFechar: () => void;
  oportunidadeId: number;
  aoEscolher: (m: ModeloComunicacao, p: PreviaModelo | null) => void;
}) {
  const [escolhido, setEscolhido] = useState("");
  const modelos = useQuery({
    queryKey: [CHAVE, "modelos", "email"],
    queryFn: () => api.get<ModeloComunicacao[]>("/comercial/modelos", { canal: "email" }),
    enabled: aberto,
  });
  const lista = (modelos.data ?? []).filter((m) => m.ativo && m.canal === "email");
  const previa = useMutation({
    mutationFn: (m: ModeloComunicacao) => api.post<PreviaModelo>(`/comercial/modelos/${m.id}/previa`, { oportunidade_id: oportunidadeId }),
    meta: { silencioso: true },
    onSuccess: (p, m) => {
      aoEscolher(m, p);
      fechar();
    },
    onError: (_e, m) => {
      aoEscolher(m, null);
      notificar("Não foi possível preencher o modelo. As variáveis ficaram no texto para você revisar.");
      fechar();
    },
  });
  function fechar() {
    setEscolhido("");
    onFechar();
  }

  return (
    <FormDialog
      open={aberto}
      onOpenChange={(v) => !v && fechar()}
      titulo="Modelos de e-mail"
      rotuloSalvar="Selecionar"
      salvando={previa.isPending}
      rodapeExtra={
        <Button variant="outline" render={<Link href="/comercial/modelos" />}>
          Configurar modelos
        </Button>
      }
      onSubmit={(e) => {
        e.preventDefault();
        e.stopPropagation();
        const m = lista.find((x) => String(x.id) === escolhido);
        if (!m) {
          notificar("Escolha um modelo.");
          return;
        }
        previa.mutate(m);
      }}
    >
      <CampoDrawer rotulo="Modelos">
        <NativeSelect value={escolhido} onChange={(e) => setEscolhido(e.target.value)} disabled={modelos.isPending}>
          <option value="">{modelos.isPending ? "Carregando…" : lista.length ? "Selecione" : "Nenhum modelo de e-mail ativo"}</option>
          {lista.map((m) => (
            <option key={m.id} value={m.id}>
              {m.nome}
            </option>
          ))}
        </NativeSelect>
      </CampoDrawer>
      {(() => {
        const m = lista.find((x) => String(x.id) === escolhido);
        return m ? (
          <div className="mt-3 rounded-[8px] border border-line bg-subtle p-3 text-xs">
            {m.assunto && <p className="font-semibold">{m.assunto}</p>}
            <p className="mt-1 line-clamp-6 whitespace-pre-line text-muted">{m.conteudo}</p>
          </div>
        ) : null;
      })()}
    </FormDialog>
  );
}
