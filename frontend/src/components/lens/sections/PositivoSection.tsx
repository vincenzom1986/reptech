import { useMemo } from "react";
import { autoInsights } from "@/lib/lens/insights";
import { Bars } from "../Bars";
import { DataTable } from "../DataTable";
import type { SectionCtx } from "../ctx";
import { InsightBox } from "../InsightBox";
import { KpiGrid } from "../KpiGrid";
import { LensCard } from "../LensCard";
import { LineChart } from "../LineChart";
import { SENT_COLOR } from "../colors";
import { MENTION_HEAD, MENTION_NUM, mentionCells, mentionDrill } from "./common";
import { sentimentKpis, topByImpact } from "./kpis";

export function PositivoSection(ctx: SectionCtx) {
  const { rows, prev, filters, payload, drill } = ctx;
  const ins = useMemo(() => autoInsights(rows, prev, filters, payload.days, payload.parents).positivo, [rows, prev, filters, payload.days, payload.parents]);
  const pos = useMemo(() => rows.filter((r) => r.s === "positive"), [rows]);
  const kpis = useMemo(() => sentimentKpis(rows, "positive"), [rows]);
  const top = useMemo(() => topByImpact(pos, 60), [pos]);
  const color = SENT_COLOR.positive;
  return (
    <div>
      <InsightBox insights={ins} filters={filters} drill={drill} />
      <KpiGrid cols={3} items={kpis} drill={drill} />
      <div className={`mb-4 grid gap-4 ${payload.brands.length > 0 ? "lg:grid-cols-3" : "lg:grid-cols-2"}`}>
        <LensCard title="Temi nel positivo"><Bars rows={pos} by="t" color={color} title="Tema (positivo)" drill={drill} /></LensCard>
        {payload.brands.length > 0 && <LensCard title="Prodotti nel positivo"><Bars rows={pos} by="pr" color={color} title="Prodotto (positivo)" drill={drill} /></LensCard>}
        <LensCard title="Canali nel positivo"><Bars rows={pos} by="p" color={color} title="Canale (positivo)" drill={drill} /></LensCard>
      </div>
      <LensCard className="mb-4" title="Positive per giorno">
        <LineChart rows={pos} filters={filters} days={payload.days} series={["positive"]} title="Positive per giorno" drill={drill} />
      </LensCard>
      <LensCard title="Mention positive a maggiore impatto" note="Ordinate per interazioni e reach · clicca una riga per leggere la mention">
        <DataTable title="Mention positive" head={MENTION_HEAD} numCols={MENTION_NUM} drill={drill}
          rows={top.map(mentionCells)} rowDrill={top.map(mentionDrill)} />
      </LensCard>
    </div>
  );
}
