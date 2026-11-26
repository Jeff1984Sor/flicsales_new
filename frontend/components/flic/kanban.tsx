"use client";

/**
 * Kanban genérico em estilo quadro (protótipo `.kanban` / `.column` / `.deal`): colunas lado a lado ocupando a
 * largura, rolagem horizontal quando não cabem, cabeçalho com nome, quantidade e resumo; cartões compactos.
 *
 * Props:
 *  - `colunas: { id: string; titulo: string; subtitulo?: string; resumo?: ReactNode; itens: T[] }[]`
 *        subtitulo ex.: "50% · limite de 10 dias"; resumo ex.: <Dinheiro valor={soma} /> (soma da etapa)
 *  - `chave: (item: T) => string | number`
 *  - `cartao: (item: T) => ReactNode`          conteúdo do cartão (use <CartaoKanban> abaixo ou o seu)
 *  - `onCartao?: (item: T) => void`            clique (abre o drawer do registro)
 *  - `onMover?: (item: T, colunaId: string) => void`   arrastar e soltar entre colunas (HTML5). Quem decide se pode
 *                                                       mover (ex.: "Ganha" abre o fechamento) é a tela.
 *  - `vazioColuna?: string`                     texto da coluna sem cartões
 *
 * Ex.:
 *   <Kanban colunas={etapas.map(e => ({ id: String(e.id), titulo: e.nome, subtitulo: `${e.probabilidade}% · limite de ${e.limite_dias} dias`, itens: porEtapa[e.id] ?? [] }))}
 *           chave={(o) => o.id} onCartao={abrir} onMover={mover}
 *           cartao={(o) => <CartaoKanban etiqueta={<Etiqueta tom="green">Alto interesse</Etiqueta>} titulo={o.titulo} subtitulo={o.empresa_nome} valor={<Dinheiro valor={o.valor_unico} />} rodape={`◷ Próxima ação · ${o.responsavel_nome}`} />} />
 */
import { useState } from "react";

import { cn } from "@/lib/utils";

export interface ColunaKanban<T> {
  id: string;
  titulo: string;
  subtitulo?: string;
  /** Resumo no cabeçalho (ex.: soma do valor da etapa). */
  resumo?: React.ReactNode;
  itens: T[];
}

export function Kanban<T>({
  colunas,
  chave,
  cartao,
  onCartao,
  onMover,
  vazioColuna = "Nenhum registro nesta etapa.",
  className,
}: {
  colunas: ColunaKanban<T>[];
  chave: (item: T) => string | number;
  cartao: (item: T) => React.ReactNode;
  onCartao?: (item: T) => void;
  onMover?: (item: T, colunaId: string) => void;
  vazioColuna?: string;
  className?: string;
}) {
  const [arrastando, setArrastando] = useState<{ item: T; de: string } | null>(null);
  const [sobre, setSobre] = useState<string | null>(null);

  return (
    <div className={cn("-mx-1 flex snap-x gap-3 overflow-x-auto px-1 pb-3", className)}>
      {colunas.map((c) => (
        <section
          key={c.id}
          aria-label={c.titulo}
          onDragOver={
            onMover
              ? (e) => {
                  e.preventDefault();
                  setSobre(c.id);
                }
              : undefined
          }
          onDragLeave={onMover ? () => setSobre((s) => (s === c.id ? null : s)) : undefined}
          onDrop={
            onMover
              ? (e) => {
                  e.preventDefault();
                  setSobre(null);
                  if (arrastando && arrastando.de !== c.id) onMover(arrastando.item, c.id);
                  setArrastando(null);
                }
              : undefined
          }
          className={cn(
            "flex min-h-[420px] min-w-[250px] flex-1 basis-0 snap-start flex-col rounded-[9px] border border-line bg-subtle",
            sobre === c.id && "ring-2 ring-accent",
          )}
        >
          <header className="border-b border-line px-3 pt-3 pb-2.5">
            <h3 className="flex items-center justify-between gap-2 text-xs font-bold">
              <span className="truncate" title={c.titulo}>
                {c.titulo}
              </span>
              <span className="num shrink-0 rounded-full bg-surface px-2 py-0.5 text-[11px] text-muted" aria-label={`${c.itens.length} registro(s)`}>
                {c.itens.length}
              </span>
            </h3>
            {c.resumo != null && <div className="mt-1 text-sm font-bold">{c.resumo}</div>}
            {c.subtitulo && <p className="mt-0.5 text-[11px] text-muted">{c.subtitulo}</p>}
          </header>
          <div className="flex flex-1 flex-col gap-2 p-2">
          {c.itens.length === 0 && <p className="mt-6 text-center text-[11px] text-muted">{vazioColuna}</p>}
          {c.itens.map((item) => (
            <article
              key={chave(item)}
              draggable={!!onMover}
              onDragStart={onMover ? () => setArrastando({ item, de: c.id }) : undefined}
              onDragEnd={onMover ? () => setArrastando(null) : undefined}
              onClick={onCartao ? () => onCartao(item) : undefined}
              onKeyDown={
                onCartao
                  ? (e) => {
                      if (e.key === "Enter") onCartao(item);
                    }
                  : undefined
              }
              tabIndex={onCartao ? 0 : undefined}
              className={cn(
                "rounded-[8px] border border-line bg-surface p-2.5 shadow-xs transition hover:border-primary",
                onCartao && "cursor-pointer",
              )}
            >
              {cartao(item)}
            </article>
          ))}
          </div>
        </section>
      ))}
    </div>
  );
}

/** Conteúdo padrão do cartão (`.deal`): etiqueta, título, subtítulo, valor e rodapé. */
export function CartaoKanban({
  etiqueta,
  titulo,
  subtitulo,
  valor,
  rodape,
}: {
  etiqueta?: React.ReactNode;
  titulo: React.ReactNode;
  subtitulo?: React.ReactNode;
  valor?: React.ReactNode;
  rodape?: React.ReactNode;
}) {
  return (
    <>
      {etiqueta}
      <strong className="mt-1.5 block text-[13px] leading-snug">{titulo}</strong>
      {subtitulo && <p className="mt-0.5 truncate text-[11px] text-muted">{subtitulo}</p>}
      {valor && <h4 className="mt-2 text-[13px] font-bold">{valor}</h4>}
      {rodape && <p className="mt-1 line-clamp-2 text-[11px] text-muted">{rodape}</p>}
    </>
  );
}
