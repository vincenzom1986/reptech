import { useMemo } from "react";
import { sc } from "@/lib/lens/core";
import { autoInsights } from "@/lib/lens/insights";
import type { Sentiment } from "@/lib/lens/types";
import { BalanceBar } from "../BalanceBar";
import { Bars } from "../Bars";
import type { LensTarget, SectionCtx } from "../ctx";
import { InsightBox } from "../InsightBox";
import { KpiGrid } from "../KpiGrid";
import { LensCard } from "../LensCard";
import { LineChart } from "../LineChart";
import { StackBars } from "../StackBars";
import { sintesiKpis } from "./kpis";

/** a balance segment opens Sentiment on that tab, through the old page ids (shortcuts) */
const TAB_TARGET: Record<Sentiment, LensTarget> = { negative: "negativo", neutral: "neutro", positive: "positivo" };

export function SintesiSection(ctx: SectionCtx) {
  const { rows, prev, filters, payload, drill, go } = ctx;
  const ins = useMemo(() => autoInsights(rows, prev, filters, payload.days, payload.parents).sintesi, [rows, prev, filters, payload.days, payload.parents]);
  const kpis = useMemo(() => sintesiKpis(rows, prev), [rows, prev]);
  const counts = useMemo(() => sc(rows), [rows]);
  const prevCounts = useMemo(() => (prev.has ? sc(prev.rows) : null), [prev]);
  const hasBrands = payload.brands.length > 0;
  const hasThemes = payload.themes.length > 0;
  return (
    <div>
      <InsightBox insights={ins} filters={filters} drill={drill} />
      <KpiGrid cols={4} items={kpis} drill={drill} />
      <LensCard className="mb-4" title="Bilancia del sentiment" note="Clicca un segmento per aprire la pagina Sentiment">
        <BalanceBar counts={counts} prev={prevCounts} onSelect={(s) => go(TAB_TARGET[s])} />
      </LensCard>
      <LensCard className="mb-4" title="Andamento giornaliero per sentiment">
        <LineChart rows={rows} filters={filters} days={payload.days} series={["positive", "neutral", "negative"]} title="Andamento giornaliero" drill={drill} />
      </LensCard>
      <div className="mb-4 grid gap-4 lg:grid-cols-2">
        {hasThemes ? (
          <LensCard title="Sentiment per tema" note="Una mention può appartenere a più temi">
            <StackBars rows={rows} by="t" title="Tema" drill={drill} />
          </LensCard>
        ) : (
          <LensCard title="Sentiment per tema">
            <p className="mb-2 text-sm text-muted-foreground">Genera i temi per vederli qui.</p>
            <button type="button" onClick={() => go("temi")} className="rounded-lg border border-border px-3 py-1.5 text-xs font-semibold hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">Vai ai temi</button>
          </LensCard>
        )}
        <LensCard title="Mention per canale"><StackBars rows={rows} by="p" title="Canale" drill={drill} /></LensCard>
      </div>
      {hasBrands && (
        <div className="mb-4 grid gap-4 lg:grid-cols-2">
          <LensCard title="Sentiment per prodotto" note="Prodotto = brand tracciati (Collegamenti → Brand tracciati)">
            <StackBars rows={rows} by="pr" title="Prodotto" drill={drill} />
          </LensCard>
          <LensCard title="Mention per prodotto"><Bars rows={rows} by="pr" title="Prodotto" drill={drill} /></LensCard>
        </div>
      )}
    </div>
  );
}
