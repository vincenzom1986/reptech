import { Fragment } from "react";
import { Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import { AnnualEntity, ReptechAnnual as AnnualData, ReptechFilters, getReptechAnnual } from "@/api";
import { correlationLabel, formatAmount, formatRate } from "@/lib/reptechFormat";
import { Kpi, n, Panel } from "./widgets";
import { useReptech } from "./useReptech";
import { ChartA11y } from "./ChartA11y";

const AXIS = { fontSize: 11, tickLine: false, axisLine: false, stroke: "hsl(var(--muted-foreground))" } as const;
const TIP = { contentStyle: { borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 } };
// anno scelto pieno, anni precedenti via via più tenui (stessa tinta: si legge come serie storica)
const YEAR_COLORS = ["hsl(var(--chart) / 0.3)", "hsl(var(--chart) / 0.6)", "hsl(var(--chart))"];
const CONFLICT: { key: "reclami" | "esposti" | "ricorsi_abf"; label: string; lower: string }[] = [
  { key: "reclami", label: "Reclami", lower: "reclami" }, { key: "esposti", label: "Esposti", lower: "esposti" },
  { key: "ricorsi_abf", label: "Ricorsi ABF", lower: "ricorsi ABF" },
];
const MEDIANS: { key: string; label: string; amount?: boolean }[] = [
  { key: "reclami", label: "Reclami" }, { key: "esposti", label: "Esposti" }, { key: "ricorsi_abf", label: "Ricorsi ABF" },
  { key: "interlocutions", label: "Interlocuzioni" }, { key: "finanziamenti", label: "Finanziamenti", amount: true },
  { key: "raccolta", label: "Raccolta", amount: true },
];

/** Vista annuale (RF-WEB-DASH-VIS-OBB-001…004): post e interlocuzioni a confronto con i dati di
 *  conflittualità forniti dalla Banca, per 100.000 rapporti, con i due anni precedenti. */
export function ReptechAnnual({ projectId, filters }: { projectId: number; filters: ReptechFilters }) {
  const year = filters.period && filters.period.length === 4 ? Number(filters.period) : undefined;
  const { data: d, error } = useReptech<AnnualData>(() => getReptechAnnual(projectId, filters, year), [projectId, filters, year]);
  if (error) return <p className="text-sm text-destructive">Errore: {error}</p>;
  if (!d) return <p className="text-sm text-muted-foreground">Caricamento…</p>;
  if (d.year === null) return <p className="text-sm text-muted-foreground">Nessun dato: servono contenuti arricchiti o statistiche degli enti nel Dizionario Enti.</p>;
  const cur = d.by_year[String(d.year)];
  const withStats = cur.entities.filter((e) => e.has_stats);
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Anno {d.year}, a confronto con {d.years[0]} e {d.years[1]}. Scegli l'anno dal filtro Periodo; reclami, esposti, ricorsi,
        rapporti, finanziamenti e raccolta sono i dati forniti dalla Banca nel Dizionario Enti.
      </p>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi label={`Post degli utenti ${d.year}`} value={n(cur.totals.posts)} />
        <Kpi label={`Interlocuzioni ${d.year}`} value={n(cur.totals.interlocutions)} />
        <Kpi label="Enti con dati della Banca" value={n(cur.totals.entities_with_stats)} sub={`su ${n(cur.entities.length)} enti`} />
        <Kpi label="Mediana interlocuzioni per 100.000 rapporti" value={formatRate(cur.medians.interlocutions?.per_100k)} />
      </div>

      <Panel title="Post, interlocuzioni e rapporti per ente" hint="RF-WEB-DASH-VIS-OBB-001: numero di post e di interlocuzioni dell'anno (asse sinistro) a confronto con i rapporti aperti presso l'ente (asse destro, dato della Banca).">
        {cur.entities.length === 0 ? <p className="text-sm text-muted-foreground">nessun ente</p> : (
          <ChartA11y label={`Post, interlocuzioni e rapporti per ente, ${d.year}`} data={cur.entities as unknown as Record<string, unknown>[]} x="name" xName="Ente" series={[{ key: "posts", name: "Post" }, { key: "interlocutions", name: "Interlocuzioni" }, { key: "rapporti", name: "Rapporti" }]}><ResponsiveContainer width="100%" height={280}>
            <ComposedChart data={cur.entities} margin={{ left: -10, right: 0, top: 4 }}>
              <CartesianGrid vertical={false} stroke="hsl(var(--border))" />
              <XAxis dataKey="name" {...AXIS} interval={0} angle={-20} textAnchor="end" height={56} />
              <YAxis yAxisId="c" allowDecimals={false} {...AXIS} />
              <YAxis yAxisId="r" orientation="right" {...AXIS} tickFormatter={(v: number) => v.toLocaleString("it-IT", { notation: "compact" })} />
              <Tooltip {...TIP} formatter={(v: number, name: string) => [n(v), name]} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar yAxisId="c" dataKey="posts" name="Post" fill="hsl(var(--chart) / 0.45)" radius={[4, 4, 0, 0]} />
              <Bar yAxisId="c" dataKey="interlocutions" name="Interlocuzioni" fill="hsl(var(--chart))" radius={[4, 4, 0, 0]} />
              <Line yAxisId="r" dataKey="rapporti" name="Rapporti (asse destro)" stroke="hsl(var(--muted-foreground))" strokeWidth={2} dot />
            </ComposedChart>
          </ResponsiveContainer></ChartA11y>
        )}
      </Panel>

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Mediane tra gli enti" hint="RF-WEB-DASH-VIS-OBB-002: mediana tra gli enti vigilati, come numero puro e ogni 100.000 rapporti, per l'anno scelto e i due precedenti.">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-muted-foreground">
                <tr><th className="py-1 font-medium" rowSpan={2} />
                  {d.years.map((y) => <th key={y} className="text-center font-medium" colSpan={2}>{y}</th>)}</tr>
                <tr>{d.years.map((y) => <Fragment key={y}><th className="font-normal">valore</th><th className="font-normal">per 100k</th></Fragment>)}</tr>
              </thead>
              <tbody className="divide-y">
                {MEDIANS.map((m) => (
                  <tr key={m.key}>
                    <td className="py-1.5">{m.label}</td>
                    {d.years.map((y) => {
                      const v = d.by_year[String(y)]?.medians[m.key];
                      return <Fragment key={y}><td className="tabular-nums">{m.amount ? formatAmount(v?.raw) : formatRate(v?.raw)}</td>
                        <td className="tabular-nums text-muted-foreground">{m.amount ? formatAmount(v?.per_100k) : formatRate(v?.per_100k)}</td></Fragment>;
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
        <Panel title="Conflittualità ogni 100.000 rapporti" hint="RF-WEB-DASH-VIS-OBB-003: reclami, esposti, ricorsi e interlocuzioni dell'anno scelto, scalati sui rapporti aperti presso ciascun ente.">
          {withStats.length === 0 ? <p className="text-sm text-muted-foreground">nessun ente con i dati della Banca per {d.year}</p> : (
            <ChartA11y label={`Conflittualità ogni 100.000 rapporti, ${d.year}`} data={withStats as unknown as Record<string, unknown>[]} x="name" xName="Ente" series={[{ key: "reclami_100k", name: "Reclami" }, { key: "esposti_100k", name: "Esposti" }, { key: "ricorsi_abf_100k", name: "Ricorsi ABF" }, { key: "interlocutions_100k", name: "Interlocuzioni" }]}><ResponsiveContainer width="100%" height={260}>
              <BarChart data={withStats} margin={{ left: -10, right: 8, top: 4 }}>
                <CartesianGrid vertical={false} stroke="hsl(var(--border))" />
                <XAxis dataKey="name" {...AXIS} interval={0} angle={-20} textAnchor="end" height={56} />
                <YAxis {...AXIS} />
                <Tooltip {...TIP} formatter={(v: number, name: string) => [formatRate(v), name]} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="reclami_100k" name="Reclami" fill="hsl(var(--neg) / 0.8)" />
                <Bar dataKey="esposti_100k" name="Esposti" fill="hsl(var(--neg) / 0.5)" />
                <Bar dataKey="ricorsi_abf_100k" name="Ricorsi ABF" fill="hsl(var(--neg) / 0.3)" />
                <Bar dataKey="interlocutions_100k" name="Interlocuzioni" fill="hsl(var(--chart))" />
              </BarChart>
            </ResponsiveContainer></ChartA11y>
          )}
        </Panel>
      </div>

      <Panel title="Interlocuzioni e conflittualità a confronto" hint="RF-WEB-DASH-VIS-OBB-004: ogni punto è un ente (valori per 100.000 rapporti); i tre colori sono l'anno scelto e i due precedenti. La correlazione di rango (Spearman) misura quanto gli enti con più interlocuzioni sono anche quelli con più reclami, esposti o ricorsi.">
        <div className="grid gap-4 lg:grid-cols-3">
          {CONFLICT.map((c) => (
            <div key={c.key}>
              <h4 className="text-sm font-medium">Interlocuzioni vs {c.lower}</h4>
              <p className="mb-1 text-xs text-muted-foreground">{d.year}: {correlationLabel(cur.correlations[c.key]?.spearman)}</p>
              <ChartA11y label={`Interlocuzioni e ${c.lower} ogni 100.000 rapporti, per ente e anno`} data={scatterRows(d, c.key)} x="label" xName="Ente e anno" series={[{ key: "x", name: "Interlocuzioni /100k" }, { key: "y", name: `${c.label} /100k` }]}><ResponsiveContainer width="100%" height={220}>
                <ScatterChart margin={{ left: -10, right: 8, top: 8, bottom: 8 }}>
                  <CartesianGrid stroke="hsl(var(--border))" />
                  <XAxis type="number" dataKey="x" name="Interlocuzioni /100k" {...AXIS} />
                  <YAxis type="number" dataKey="y" name={`${c.label} /100k`} {...AXIS} />
                  <ZAxis range={[60, 60]} />
                  <Tooltip {...TIP} cursor={{ strokeDasharray: "3 3" }}
                    content={({ payload }) => {
                      const p = payload?.[0]?.payload as { name: string; x: number; y: number; year: number } | undefined;
                      return p ? <div className="rounded-lg border bg-popover p-2 text-xs shadow">
                        <b>{p.name}</b> · {p.year}<br />Interlocuzioni: {formatRate(p.x)} /100k<br />{c.label}: {formatRate(p.y)} /100k</div> : null;
                    }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  {d.years.map((y, i) => (
                    <Scatter key={y} name={String(y)} fill={YEAR_COLORS[i]}
                      data={(d.by_year[String(y)]?.entities ?? []).filter((e) => e.interlocutions_100k !== null && e[`${c.key}_100k`] !== null)
                        .map((e) => ({ name: e.name, year: y, x: e.interlocutions_100k, y: e[`${c.key}_100k` as keyof AnnualEntity] }))} />
                  ))}
                </ScatterChart>
              </ResponsiveContainer></ChartA11y>
            </div>
          ))}
        </div>
        <OctileTable data={d} />
      </Panel>
    </div>
  );
}

export const NOT_IN_PERIMETER_TITLE = "non nel perimetro del Dizionario Enti in quell'anno";

/** Tabella per ente: ottile sulle interlocuzioni (1 = meno, 8 = più interlocuzioni per 100.000
 *  rapporti, rango centrato) e valori per 100.000 rapporti nei tre anni. Righe: gli enti dell'anno
 *  scelto, poi quelli presenti solo negli anni precedenti (per nome); «n.p.» = ente fuori dal
 *  perimetro del Dizionario Enti in vigore al 31/12 di quell'anno. */
export function OctileTable({ data: d }: { data: AnnualData }) {
  const byYear = d.years.map((y) => new Map((d.by_year[String(y)]?.entities ?? []).map((e) => [e.entity, e])));
  const outside = d.years.map((y) => new Set(d.by_year[String(y)]?.perimeter?.not_in_perimeter ?? []));
  const current = d.by_year[String(d.year)].entities;
  const known = new Set(current.map((e) => e.entity));
  const others = new Map<string, AnnualEntity>();
  for (const m of [...byYear].reverse()) {
    for (const [k, e] of m) if (!known.has(k) && !others.has(k)) others.set(k, e);
  }
  const rows = [...current, ...[...others.values()].sort((a, b) => a.name.localeCompare(b.name, "it"))];
  const anyOutside = outside.some((s) => s.size > 0);
  const cols: { key: keyof AnnualEntity; label: string }[] = [
    { key: "interlocutions_100k", label: "Interlocuzioni" }, { key: "reclami_100k", label: "Reclami" },
    { key: "esposti_100k", label: "Esposti" }, { key: "ricorsi_abf_100k", label: "Ricorsi ABF" },
  ];
  const np = <span className="text-muted-foreground" title={NOT_IN_PERIMETER_TITLE}>n.p.</span>;
  return (
    <div className="mt-4 overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-left text-xs text-muted-foreground">
          <tr>
            <th className="py-1 font-medium" rowSpan={2}>Ente</th>
            <th className="text-center font-medium" colSpan={3} title="1 = meno interlocuzioni per 100.000 rapporti, 8 = più interlocuzioni">Ottile interlocuzioni</th>
            {cols.map((c) => <th key={c.key} className="text-center font-medium" colSpan={3}>{c.label} /100k</th>)}
          </tr>
          <tr>{[0, ...cols.map((_, i) => i + 1)].map((g) => d.years.map((y) => <th key={`${g}-${y}`} className="font-normal">{y}</th>))}</tr>
        </thead>
        <tbody className="divide-y">
          {rows.map((e) => (
            <tr key={e.entity}>
              <td className="py-1.5 pr-2">{e.name}</td>
              {byYear.map((m, i) => {
                if (outside[i].has(e.entity)) return <td key={`o${i}`} className="tabular-nums">{np}</td>;
                const o = m.get(e.entity)?.octile;
                return <td key={`o${i}`} className="tabular-nums">{o ? <span className={`rounded px-1.5 ${o >= 7 ? "bg-neg/15 text-neg" : o <= 2 ? "bg-pos/15 text-pos" : "bg-muted"}`}>{o}</span> : "—"}</td>;
              })}
              {cols.map((c) => byYear.map((m, i) => (
                <td key={`${c.key}${i}`} className={`tabular-nums ${i === 2 ? "" : "text-muted-foreground"}`}>
                  {outside[i].has(e.entity) ? np : formatRate(m.get(e.entity)?.[c.key] as number | null)}</td>
              )))}
            </tr>
          ))}
        </tbody>
      </table>
      {anyOutside && <p className="mt-2 text-xs text-muted-foreground">n.p. = ente non nel perimetro del Dizionario Enti in vigore al 31/12 di quell'anno</p>}
    </div>
  );
}

/** Punti dei grafici a dispersione anche come righe di tabella (screen reader). */
function scatterRows(d: AnnualData, key: string): Record<string, unknown>[] {
  return d.years.flatMap((y) => (d.by_year[String(y)]?.entities ?? [])
    .filter((e) => e.interlocutions_100k !== null && e[`${key}_100k` as keyof AnnualEntity] !== null)
    .map((e) => ({ label: `${e.name} · ${y}`, x: e.interlocutions_100k, y: e[`${key}_100k` as keyof AnnualEntity] })));
}
