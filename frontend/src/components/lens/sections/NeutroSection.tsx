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
import { formatInt } from "@/lib/formatNumber";
import { pct } from "@/lib/lens/core";
import { MENTION_HEAD, MENTION_NUM, mentionCells, mentionDrill } from "./common";
import { hasQuestions, sentimentKpis, topByImpact } from "./kpis";

export function NeutroSection(ctx: SectionCtx) {
  const { rows, prev, filters, payload, drill } = ctx;
  const ins = useMemo(() => autoInsights(rows, prev, filters, payload.days, payload.parents).neutro, [rows, prev, filters, payload.days, payload.parents]);
  const neu = useMemo(() => rows.filter((r) => r.s === "neutral"), [rows]);
  const questions = useMemo(() => neu.filter((r) => r.q === true), [neu]);
  const showQ = useMemo(() => hasQuestions(rows), [rows]);
  const kpis = useMemo(() => {
    const k = sentimentKpis(rows, "neutral");
    if (showQ) k.push({ label: "Domande / richieste info", value: formatInt(questions.length), count: questions.length, sub: `${pct(questions.length, neu.length)} delle neutre`, rows: questions });
    return k;
  }, [rows, showQ, questions, neu.length]);
  const top = useMemo(() => topByImpact(neu, 60), [neu]);
  const qTop = useMemo(() => topByImpact(questions, 60), [questions]);
  const color = SENT_COLOR.neutral;
  return (
    <div>
      <InsightBox insights={ins} filters={filters} drill={drill} />
      <KpiGrid cols={3} items={kpis} drill={drill} />
      <div className={`mb-4 grid gap-4 ${payload.brands.length > 0 ? "lg:grid-cols-3" : "lg:grid-cols-2"}`}>
        <LensCard title="Canali nel neutro"><Bars rows={neu} by="p" color={color} title="Canale (neutro)" drill={drill} /></LensCard>
        <LensCard title="Temi nel neutro"><Bars rows={neu} by="t" color={color} title="Tema (neutro)" drill={drill} /></LensCard>
        {payload.brands.length > 0 && <LensCard title="Prodotti nel neutro"><Bars rows={neu} by="pr" color={color} title="Prodotto (neutro)" drill={drill} /></LensCard>}
      </div>
      <LensCard className="mb-4" title="Neutre per giorno">
        <LineChart rows={neu} filters={filters} days={payload.days} series={["neutral"]} title="Neutre per giorno" drill={drill} />
      </LensCard>
      {showQ && (
        <LensCard className="mb-4" title="Domande degli utenti" note="Mention neutre con un punto interrogativo">
          <DataTable title="Domande" head={MENTION_HEAD} numCols={MENTION_NUM} drill={drill} rows={qTop.map(mentionCells)} rowDrill={qTop.map(mentionDrill)} />
        </LensCard>
      )}
      <LensCard title="Mention neutre a maggiore impatto" note="Ordinate per interazioni e reach · clicca una riga per leggere la mention">
        <DataTable title="Mention neutre" head={MENTION_HEAD} numCols={MENTION_NUM} drill={drill} rows={top.map(mentionCells)} rowDrill={top.map(mentionDrill)} />
      </LensCard>
    </div>
  );
}
