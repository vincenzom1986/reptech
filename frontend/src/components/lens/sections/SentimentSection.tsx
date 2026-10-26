import { useId, useMemo, useState } from "react";
import { sc } from "@/lib/lens/core";
import { autoInsights } from "@/lib/lens/insights";
import type { Sentiment } from "@/lib/lens/types";
import { BalanceBar } from "../BalanceBar";
import { Bars } from "../Bars";
import { DataTable } from "../DataTable";
import type { SectionCtx } from "../ctx";
import { InsightBox } from "../InsightBox";
import { KpiGrid } from "../KpiGrid";
import { LensCard } from "../LensCard";
import { LineChart } from "../LineChart";
import { SearchBox } from "../SearchBox";
import { SENT_COLOR } from "../colors";
import { MENTION_HEAD, MENTION_NUM, mentionCells, mentionDrill } from "./common";
import { matchesQuery, sentimentTabKpis, topByImpact } from "./kpis";

/** wording per sentiment: insight key, plural adjective ("negative"), "nel negativo" */
const META = {
  positive: { ins: "positivo", adj: "positive", Adj: "Positive", nel: "nel positivo", par: "positivo" },
  neutral: { ins: "neutro", adj: "neutre", Adj: "Neutre", nel: "nel neutro", par: "neutro" },
  negative: { ins: "negativo", adj: "negative", Adj: "Negative", nel: "nel negativo", par: "negativo" },
} as const satisfies Record<Sentiment, { ins: string; adj: string; Adj: string; nel: string; par: string }>;

/** One page for the three sentiments: the balance bar on top is the switch, the content below is written once.
 *  The «Domande degli utenti» table lives in Conversazioni · Risposte (the Neutro tab keeps the questions tile). */
export function SentimentSection(ctx: SectionCtx) {
  const { rows, prev, filters, payload, drill, tabs, setTab } = ctx;
  const s = tabs.sentiment;
  const m = META[s];
  // one search box per sentiment, so switching back keeps what was typed
  const [queries, setQueries] = useState<Record<Sentiment, string>>({ positive: "", neutral: "", negative: "" });
  const q = queries[s];
  const all = useMemo(() => autoInsights(rows, prev, filters, payload.days, payload.parents), [rows, prev, filters, payload.days, payload.parents]);
  const counts = useMemo(() => sc(rows), [rows]);
  const prevCounts = useMemo(() => (prev.has ? sc(prev.rows) : null), [prev]);
  const regionId = useId();
  const sub = useMemo(() => rows.filter((r) => r.s === s), [rows, s]);
  const kpis = useMemo(() => sentimentTabKpis(rows, s, prev), [rows, s, prev]);
  const list = useMemo(() => topByImpact(sub.filter((r) => matchesQuery(r, q)), 200), [sub, q]);
  const color = SENT_COLOR[s];
  const hasBrands = payload.brands.length > 0;
  return (
    <div>
      <div className="mb-4 rounded-2xl border border-border bg-card p-3">
        <BalanceBar counts={counts} prev={prevCounts} selected={s} onSelect={(t) => setTab("sentiment", t)} controls={regionId} label="Scegli il sentiment" />
      </div>
      <div id={regionId} role="region" aria-label={`Mention ${m.adj}`}>
        <InsightBox insights={all[m.ins]} filters={filters} drill={drill} />
        <KpiGrid cols={3} items={kpis} drill={drill} />
        <div className={`mb-4 grid gap-4 ${hasBrands ? "lg:grid-cols-3" : "lg:grid-cols-2"}`}>
          <LensCard title={`Temi ${m.nel}`}><Bars rows={sub} by="t" color={color} title={`Tema (${m.par})`} drill={drill} /></LensCard>
          {hasBrands && <LensCard title={`Prodotti ${m.nel}`}><Bars rows={sub} by="pr" color={color} title={`Prodotto (${m.par})`} drill={drill} /></LensCard>}
          <LensCard title={`Canali ${m.nel}`}><Bars rows={sub} by="p" color={color} title={`Canale (${m.par})`} drill={drill} /></LensCard>
        </div>
        <LensCard className="mb-4" title={`${m.Adj} per giorno`}>
          <LineChart rows={sub} filters={filters} days={payload.days} series={[s]} title={`${m.Adj} per giorno`} drill={drill} />
        </LensCard>
        <LensCard title={`Mention ${m.adj} a maggiore impatto`} note="Prime 200 per interazioni e reach · cerca per autore, canale, tema o prodotto · clicca una riga per leggere la mention">
          <div className="mb-3 flex">
            <SearchBox value={q} onChange={(v) => setQueries((cur) => ({ ...cur, [s]: v }))} placeholder="Cerca autore, canale, tema, prodotto…" ariaLabel={`Cerca nelle mention ${m.adj}`} />
          </div>
          <DataTable title={`Mention ${m.adj}`} head={MENTION_HEAD} numCols={MENTION_NUM} drill={drill} rows={list.map(mentionCells)} rowDrill={list.map(mentionDrill)} />
        </LensCard>
      </div>
    </div>
  );
}
