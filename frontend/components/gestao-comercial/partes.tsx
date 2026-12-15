/**
 * Peças pequenas da Gestão comercial.
 *  - `Barra`            barra de progresso acessível (role="img" + descrição); um ou mais segmentos em %
 *  - `Alertas`          etiquetas de alerta do negócio (ou "Em dia")
 *  - `NomeNegocio`      nome que abre a oportunidade (texto simples quando o perfil não pode abrir)
 *  - `mesPorExtenso`    "2026-11" → "novembro de 2026" (da string, sem Date)
 */
import { Etiqueta } from "@/components/flic/etiqueta";
import type { AlertaNegocio } from "@/lib/tipos-gestao-comercial";
import { cn } from "@/lib/utils";

const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];

export function mesPorExtenso(mes: string) {
  const [ano, m] = mes.split("-");
  return `${MESES[Number(m) - 1] ?? m} de ${ano}`;
}

export const negociosTexto = (n: number) => `${n} ${n === 1 ? "negócio" : "negócios"}`;

const CORES = { primary: "bg-primary", accent: "bg-accent", electric: "bg-electric" } as const;

export function Barra({
  descricao,
  segmentos,
  className,
}: {
  descricao: string;
  segmentos: { pct: number | null; cor: keyof typeof CORES }[];
  className?: string;
}) {
  return (
    <div role="img" aria-label={descricao} className={cn("flex h-3 overflow-hidden rounded-[8px] bg-line/40", className)}>
      {segmentos.map((s, i) => (
        <span key={i} className={cn("block h-full shrink-0", CORES[s.cor])} style={{ width: `${Math.max(0, Math.min(100, s.pct ?? 0))}%` }} />
      ))}
    </div>
  );
}

export function Alertas({ alertas }: { alertas: AlertaNegocio[] }) {
  return (
    <span className="flex flex-wrap gap-1.5">
      {alertas.length === 0 ? (
        <Etiqueta tom="green" className="text-xs">
          Em dia
        </Etiqueta>
      ) : (
        alertas.map((a) => (
          <Etiqueta key={a.tipo} tom="amber" className="text-xs">
            {a.rotulo}
          </Etiqueta>
        ))
      )}
    </span>
  );
}

export function NomeNegocio({ nome, onAbrir }: { nome: string; onAbrir?: () => void }) {
  if (!onAbrir) return <>{nome}</>;
  return (
    <button type="button" onClick={onAbrir} className="text-left underline-offset-4 hover:text-primary hover:underline focus-visible:text-primary focus-visible:underline">
      {nome}
    </button>
  );
}
