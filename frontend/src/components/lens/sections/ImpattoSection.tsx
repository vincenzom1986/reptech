import { autoInsights } from "@/lib/lens/insights";
import { Button } from "@/components/ui/button";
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
          Il collegamento diretto a Google Analytics 4 e Adobe Analytics è in arrivo; per ora si può preparare un export giornaliero delle sessioni (data e numero di sessioni, idealmente anche per canale di acquisizione).
          Finché non arriva, questa sezione non mostra numeri o grafici.
        </p>
        <Button className="mt-3" variant="outline" size="sm" onClick={() => ctx.go("collegamenti")}>Vai a Collegamenti</Button>
      </LensCard>
    </div>
  );
}
