import { autoInsights } from "@/lib/lens/insights";
import { InsightBox } from "../InsightBox";
import { LensCard } from "../LensCard";
import type { SectionCtx } from "../ctx";

export function ImpattoSection(ctx: SectionCtx) {
  const ins = autoInsights(ctx.rows, ctx.prev, ctx.filters, ctx.payload.days, ctx.payload.parents).impatto;
  return (
    <div className="space-y-4">
      <InsightBox insights={ins} filters={ctx.filters} drill={ctx.drill} />
      <LensCard title="Conversazioni social e traffico del sito">
        <p className="text-sm font-semibold">I dati di traffico del sito (sessioni GA4) non sono ancora collegati.</p>
        <p className="mt-2 text-sm text-muted-foreground">
          Per confrontare l'andamento delle conversazioni social con il traffico del sito serve un export giornaliero delle sessioni del sito (data e numero di sessioni, idealmente anche per canale di acquisizione).
          Finché non è importato, questa sezione non mostra numeri o grafici.
        </p>
      </LensCard>
    </div>
  );
}
