import { useMemo } from "react";
import { autoInsights } from "@/lib/lens/insights";
import { Bars } from "../Bars";
import { Donut } from "../Donut";
import type { SectionCtx } from "../ctx";
import { InsightBox } from "../InsightBox";
import { KpiGrid } from "../KpiGrid";
import { LensCard } from "../LensCard";
import { LineChart } from "../LineChart";
import { StackBars } from "../StackBars";
import { sintesiKpis } from "./kpis";

export function SintesiSection(ctx: SectionCtx) {
  const { rows, prev, filters, payload, drill, go } = ctx;
  const ins = useMemo(() => autoInsights(rows, prev, filters, payload.days, payload.parents).sintesi, [rows, prev, filters, payload.days, payload.parents]);
  const kpis = useMemo(() => sintesiKpis(rows, prev), [rows, prev]);
  const hasBrands = payload.brands.length > 0;
  const hasThemes = payload.themes.length > 0;
  return (
    <div>
      <InsightBox insights={ins} filters={filters} drill={drill} />
      <KpiGrid cols={6} items={kpis} drill={drill} />
      <div className="mb-4 grid gap-4 lg:grid-cols-[2fr_1fr]">
        <LensCard title="Andamento giornaliero per sentiment" note="Clicca un giorno per i post">
          <LineChart rows={rows} filters={filters} days={payload.days} series={["positive", "neutral", "negative"]} title="Andamento giornaliero" drill={drill} />
        </LensCard>
        <LensCard title="Distribuzione del sentiment"><Donut rows={rows} drill={drill} /></LensCard>
      </div>
      <div className={`mb-4 grid gap-4 ${hasBrands ? "lg:grid-cols-2" : "lg:grid-cols-1"}`}>
        {hasBrands && (
          <LensCard title="Sentiment per prodotto" note="Prodotto = brand tracciati (Impostazioni)">
            <StackBars rows={rows} by="pr" title="Prodotto" drill={drill} />
          </LensCard>
        )}
        {hasThemes ? (
          <LensCard title="Sentiment per topic" note="Una mention può appartenere a più temi">
            <StackBars rows={rows} by="t" title="Topic" drill={drill} />
          </LensCard>
        ) : (
          <LensCard title="Sentiment per topic">
            <p className="mb-2 text-sm text-muted-foreground">Genera i temi per vedere i topic.</p>
            <button type="button" onClick={() => go("temi")} className="rounded-lg border border-border px-3 py-1.5 text-xs font-semibold hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">Vai ai temi</button>
          </LensCard>
        )}
      </div>
      <div className={`mb-4 grid gap-4 ${hasBrands ? "lg:grid-cols-2" : "lg:grid-cols-1"}`}>
        <LensCard title="Mention per canale"><StackBars rows={rows} by="p" title="Canale" drill={drill} /></LensCard>
        {hasBrands && <LensCard title="Mention per prodotto"><Bars rows={rows} by="pr" title="Prodotto" drill={drill} /></LensCard>}
      </div>
    </div>
  );
}
