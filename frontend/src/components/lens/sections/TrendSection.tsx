import { formatMonthIt, formatMonthShortIt } from "@/lib/dateIt";
import { autoInsights } from "@/lib/lens/insights";
import { net, pct, sc, sumReach } from "@/lib/lens/core";
import { byMonth, monthsOf } from "@/lib/lens/series";
import type { LensRow } from "@/lib/lens/types";
import { formatInt } from "@/lib/formatNumber";
import { useAuthContext } from "@/auth";
import { Button } from "@/components/ui/button";
import { Bars } from "../Bars";
import { brandsCardState } from "./trendBrands";
import { DataTable } from "../DataTable";
import type { Cell } from "../DataTable";
import { InsightBox } from "../InsightBox";
import { LensCard } from "../LensCard";
import type { SectionCtx } from "../ctx";
import { crossTab } from "./crossTab";
import type { CrossTab } from "./crossTab";

function CrossCard({ title, x, drill }: { title: string; x: CrossTab; drill: SectionCtx["drill"] }) {
  const rows: Cell[][] = x.labels.map((l, li) => [
    l, ...x.months.map((m, mi): Cell => {
      const rs: LensRow[] = x.cells[li][mi];
      return { v: formatInt(rs.length), rows: rs, title: `${l} · ${formatMonthIt(m)}` };
    }),
  ]);
  return (
    <LensCard title={title}>
      <DataTable title={title} drill={drill} head={["", ...x.months.map(formatMonthShortIt)]} numCols={x.months.map((_, i) => i + 1)} rows={rows} />
    </LensCard>
  );
}

export function TrendSection(ctx: SectionCtx) {
  const { rows, prev, filters, payload, drill, go } = ctx;
  const { me } = useAuthContext();
  const isAdmin = me?.user.role === "owner" || me?.user.role === "admin";
  const brandsState = brandsCardState(payload.brands, payload.rows);
  const ins = autoInsights(rows, prev, filters, payload.days, payload.parents).trend;
  const months = monthsOf(rows);
  const bm = byMonth(rows);
  const monthRows: Cell[][] = months.map((m) => {
    const rs = bm.get(m) ?? [];
    const c = sc(rs);
    return [
      formatMonthShortIt(m),
      { v: formatInt(rs.length), rows: rs, title: `Mention · ${formatMonthIt(m)}` },
      { v: formatInt(c.positive), rows: rs.filter((r) => r.s === "positive"), title: `Positive · ${formatMonthIt(m)}` },
      { v: formatInt(c.neutral), rows: rs.filter((r) => r.s === "neutral"), title: `Neutre · ${formatMonthIt(m)}` },
      { v: formatInt(c.negative), rows: rs.filter((r) => r.s === "negative"), title: `Negative · ${formatMonthIt(m)}` },
      { v: net(c.positive, c.negative), rows: rs.filter((r) => r.s === "positive" || r.s === "negative"), title: `Positive e negative · ${formatMonthIt(m)}` },
      { v: pct(c.negative, rs.length), rows: rs.filter((r) => r.s === "negative"), title: `Negative · ${formatMonthIt(m)}` },
      { v: formatInt(sumReach(rs)), rows: rs.filter((r) => r.r > 0), title: `Mention con reach · ${formatMonthIt(m)}` },
    ];
  });
  const themes = payload.themes.length ? crossTab(rows, "t", months, 15) : null;
  const prods = payload.brands.length ? crossTab(rows, "pr", months, 15) : null;
  return (
    <div className="space-y-4">
      <InsightBox insights={ins} filters={filters} drill={drill} />
      <LensCard title="Brand più citati" note={brandsState === "ready" ? "Clicca una barra per le mention" : undefined}>
        {brandsState !== "ready" && (
          <div className="flex flex-wrap items-center gap-3">
            <p className="text-sm text-muted-foreground">
              {brandsState === "none" ? "Nessun brand configurato." : "Nessuna mention cita i brand configurati. Controlla le parole chiave."}
              {!isAdmin && " Chiedi a un amministratore di configurarli."}
            </p>
            {isAdmin && <Button variant="outline" size="sm" onClick={() => go("brands")}>Configura i brand</Button>}
          </div>
        )}
        {brandsState === "ready" && <Bars rows={rows} by="pr" title="Brand" drill={drill} top={10} />}
      </LensCard>
      <LensCard title="Andamento per mese">
        <DataTable title="Andamento per mese" drill={drill} numCols={[1, 2, 3, 4, 5, 6, 7]}
          head={["Mese", "Mention", "Positive", "Neutre", "Negative", "Sentiment netto", "% negative", "Reach"]} rows={monthRows} />
      </LensCard>
      {themes && themes.labels.length > 0 && <CrossCard title="Temi per mese (n. mention)" x={themes} drill={drill} />}
      {prods && prods.labels.length > 0 && <CrossCard title="Prodotti per mese" x={prods} drill={drill} />}
    </div>
  );
}
