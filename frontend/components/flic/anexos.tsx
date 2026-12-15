"use client";

/**
 * Anexos — seção "ANEXOS" de qualquer registro: listar, enviar (um ou vários), baixar e arquivar.
 *
 *   <Anexos objeto="oportunidade" id={o.id} className="mt-6" />
 *
 * - `objeto`: tipo do registro (rotas `/bff/nucleo/anexos/<objeto>/{id}`); a permissão é a do próprio registro.
 * - `id` nulo (registro ainda não salvo): mostra o aviso para salvar antes.
 * Empresa e fornecedor usam `<AnexosEmpresa>` (têm tipo de documento e o comprovante de CNPJ).
 * Nada se apaga: arquivar tira da lista. Fica FORA de <form> (os botões não enviam formulário).
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, Download, Loader2, Paperclip } from "lucide-react";
import { useRef, useState } from "react";

import { ConfirmDialog } from "@/components/flic/confirm-dialog";
import { notificar } from "@/components/flic/toast";
import { Button } from "@/components/ui/button";
import { ApiError, api, baixar } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dataHora, tamanhoArquivo } from "@/lib/format";
import { cn } from "@/lib/utils";

const RECURSO = {
  oportunidade: "comercial.oportunidades",
  atividade: "comercial.atividades",
  comunicacao: "comercial.comunicacoes",
  proposta: "comercial.propostas",
  "modelo-proposta": "comercial.propostas",
  meta: "comercial.metas",
  playbook: "comercial.recursos",
  modelo: "comercial.recursos",
  pessoa: "nucleo.cadastros",
  produto: "nucleo.cadastros",
  titulo: "financeiro.titulos",
  tarefa: "financeiro.titulos",
  cobranca: "financeiro.cobrancas",
  recorrencia: "financeiro.recorrencias",
  transferencia: "financeiro.caixa",
  categoria: "financeiro.cadastros",
  "centro-custo": "financeiro.cadastros",
  conta: "financeiro.cadastros",
} as const;

export type ObjetoAnexo = keyof typeof RECURSO;

interface AnexoRegistro {
  id: number;
  nome: string;
  tamanho: number;
  enviado_por_nome: string | null;
  criado_em: string;
  url: string;
}

const LIMITE = 10 * 1024 * 1024;
const texto = (e: unknown) => (e instanceof ApiError ? e.message : "Não foi possível concluir. Tente de novo.");

export function Anexos({ objeto, id, className }: { objeto: ObjetoAnexo; id: number | null | undefined; className?: string }) {
  const { pode } = useAuth();
  const podeVer = pode(`${RECURSO[objeto]}.ver`);
  const podeEditar = pode(`${RECURSO[objeto]}.editar`);
  const qc = useQueryClient();
  const entrada = useRef<HTMLInputElement>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [arquivar, setArquivar] = useState<AnexoRegistro | null>(null);
  const [baixando, setBaixando] = useState<number | null>(null);
  const base = `/nucleo/anexos/${objeto}/${id}`;
  const chave = ["anexos", objeto, id];

  const anexos = useQuery({
    queryKey: chave,
    queryFn: () => api.get<AnexoRegistro[]>(base),
    enabled: id != null && podeVer,
    meta: { silencioso: true },
  });
  const enviar = useMutation({
    mutationFn: async (arquivos: File[]) => {
      // um por vez: se um for recusado, os outros entram e a mensagem diz qual falhou
      const falhas: string[] = [];
      for (const f of arquivos) {
        if (f.size > LIMITE) {
          falhas.push(`${f.name}: maior que 10 MB.`);
          continue;
        }
        const fd = new FormData();
        fd.append("arquivo", f);
        try {
          await api.post(base, fd);
        } catch (e) {
          falhas.push(`${f.name}: ${texto(e)}`);
        }
      }
      return { falhas, enviados: arquivos.length - falhas.length };
    },
    meta: { silencioso: true },
    onMutate: () => setErro(null),
    onSuccess: ({ falhas, enviados }) => {
      qc.invalidateQueries({ queryKey: chave });
      if (enviados) notificar.sucesso(enviados === 1 ? "Anexo enviado" : `${enviados} anexos enviados`);
      setErro(falhas.length ? falhas.join(" ") : null);
    },
  });
  const arquivarM = useMutation({
    mutationFn: (a: AnexoRegistro) => api.del(`${base}/${a.id}`),
    meta: { silencioso: true },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: chave });
      notificar("Anexo arquivado. O registro continua no histórico.");
    },
    onError: (e) => setErro(texto(e)),
    onSettled: () => setArquivar(null),
  });

  async function baixarAnexo(a: AnexoRegistro) {
    setBaixando(a.id);
    setErro(null);
    try {
      await baixar(a.url, {}, a.nome);
    } catch (e) {
      setErro(texto(e));
    } finally {
      setBaixando(null);
    }
  }

  if (!podeVer || (id == null && !podeEditar)) return null;
  const lista = anexos.data ?? [];

  return (
    <section aria-label="Anexos" className={cn("flex flex-col gap-2", className)}>
      <div className="flex items-center justify-between gap-2">
        <span className="eyebrow">Anexos{lista.length > 0 ? ` (${lista.length})` : ""}</span>
        {podeEditar && id != null && !anexos.isError && (
          <>
            <input
              ref={entrada}
              type="file"
              multiple
              className="sr-only"
              tabIndex={-1}
              aria-label="Arquivos para anexar"
              accept=".pdf,.png,.jpg,.jpeg,.webp,.docx,.xlsx"
              onChange={(e) => {
                const arquivos = Array.from(e.target.files ?? []);
                e.target.value = "";
                if (arquivos.length) enviar.mutate(arquivos);
              }}
            />
            <Button type="button" size="sm" variant="outline" disabled={enviar.isPending} onClick={() => entrada.current?.click()}>
              {enviar.isPending ? <Loader2 className="animate-spin" /> : <Paperclip />}
              Anexar
            </Button>
          </>
        )}
      </div>
      {id == null ? (
        <p className="text-xs text-muted">Salve o registro para anexar arquivos.</p>
      ) : anexos.isError ? (
        <p className="text-sm text-muted">{texto(anexos.error)}</p>
      ) : anexos.isPending ? (
        <p className="text-sm text-muted">Carregando…</p>
      ) : lista.length === 0 ? (
        <p className="text-sm text-muted">Nenhum anexo.</p>
      ) : (
        <ul className="divide-y divide-line rounded-[10px] border border-line">
          {lista.map((a) => (
            <li key={a.id} className="flex items-center gap-2 px-3 py-2">
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium" title={a.nome}>
                  {a.nome}
                </p>
                <p className="text-xs text-muted">{[tamanhoArquivo(a.tamanho), a.enviado_por_nome, dataHora(a.criado_em)].filter(Boolean).join(" · ")}</p>
              </div>
              <Button type="button" size="icon-sm" variant="outline" aria-label={`Baixar ${a.nome}`} disabled={baixando === a.id} onClick={() => baixarAnexo(a)}>
                {baixando === a.id ? <Loader2 className="animate-spin" /> : <Download />}
              </Button>
              {podeEditar && (
                <Button type="button" size="icon-sm" variant="outline" aria-label={`Arquivar ${a.nome}`} onClick={() => setArquivar(a)}>
                  <Archive />
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {podeEditar && id != null && <p className="text-xs text-muted">PDF, imagem, .docx ou .xlsx, até 10 MB cada.</p>}
      {erro && (
        <p role="alert" className="text-xs text-danger-ink">
          {erro}
        </p>
      )}
      <ConfirmDialog
        open={!!arquivar}
        onOpenChange={(v) => !v && setArquivar(null)}
        titulo="Arquivar anexo?"
        descricao="Ele sai da lista, mas nada é apagado: o arquivo e o registro ficam no histórico."
        confirmar="Arquivar"
        carregando={arquivarM.isPending}
        onConfirm={() => arquivar && arquivarM.mutate(arquivar)}
      />
    </section>
  );
}
