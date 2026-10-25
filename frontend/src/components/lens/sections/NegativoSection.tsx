import { useMemo, useState } from "react";
import { autoInsights } from "@/lib/lens/insights";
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
import { matchesQuery, negativoKpis, topByImpact } from "./kpis";

export function NegativoSection(ctx: SectionCtx) {
  const { rows, prev, filters, payload, drill } = ctx;
  const [q, setQ] = useState("");
  const ins = useMemo(() => autoInsights(rows, prev, filters, payload.days, payload.parents).negativo, [rows, prev, filters, payload.days, payload.parents]);
  const neg = useMemo(() => rows.filter((r) => r.s === "negative"), [rows]);
  const kpis = useMemo(() => negativoKpis(rows), [rows]);
  const list = useMemo(() => topByImpact(neg.filter((r) => matchesQuery(r, q)), 200), [neg, q]);
  const color = SENT_COLOR.negative;
  return (
    <div>
      <InsightBox insights={ins} filters={filters} drill={drill} />
      <KpiGrid cols={3} items={kpis} drill={drill} />
      <div className={`mb-4 grid gap-4 ${payload.brands.length > 0 ? "lg:grid-cols-3" : "lg:grid-cols-2"}`}>
        <LensCard title="Temi nel negativo"><Bars rows={neg} by="t" color={color} title="Tema (negativo)" drill={drill} /></LensCard>
        {payload.brands.length > 0 && <LensCard title="Prodotti nel negativo"><Bars rows={neg} by="pr" color={color} title="Prodotto (negativo)" drill={drill} /></LensCard>}
        <LensCard title="Canali nel negativo"><Bars rows={neg} by="p" color={color} title="Canale (negativo)" drill={drill} /></LensCard>
      </div>
      <LensCard className="mb-4" title="Negative per giorno" note="Clicca un giorno per i post">
        <LineChart rows={neg} scaleRows={rows} filters={filters} days={payload.days} series={["negative"]} title="Negative per giorno" drill={drill} />
      </LensCard>
      <LensCard title="Tutte le mention negative" note="Prime 200 per interazioni · cerca per autore, canale, tema o prodotto · clicca una riga per leggere il post">
        <div className="mb-3 flex"><SearchBox value={q} onChange={setQ} placeholder="Cerca autore, canale, tema, prodotto…" ariaLabel="Cerca nelle mention negative" /></div>
        <DataTable title="Mention negative" head={MENTION_HEAD} numCols={MENTION_NUM} drill={drill} rows={list.map(mentionCells)} rowDrill={list.map(mentionDrill)} />
      </LensCard>
    </div>
  );
}
