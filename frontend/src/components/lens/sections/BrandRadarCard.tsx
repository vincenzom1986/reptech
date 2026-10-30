import { useMemo, useState } from "react";
import { ROVING_HINT, useRoving } from "../roving";
import { brandLine, brandRadars, brandSummary } from "@/lib/lens/brandRadar";
import type { BrandRadar, RadarMode } from "@/lib/lens/brandRadar";
import type { LensRow, Sentiment } from "@/lib/lens/types";
import { formatInt } from "@/lib/formatNumber";
import { Button } from "@/components/ui/button";
import { LensCard } from "../LensCard";
import { Radar } from "../Radar";
import { SENT_COLOR } from "../colors";
import type { SectionCtx } from "../ctx";

/** more axes than this make the labels collide: the themes with fewest mentions are left out (and said so) */
export const RADAR_MAX_AXES = 12;
const TITLE = "Posizionamento dei brand sui temi";
const MODES: { id: RadarMode; label: string }[] = [{ id: "share", label: "% sulle mention del brand" }, { id: "count", label: "Numero di mention" }];
/** drawn in this order: all mentions (grey, light) underneath, then positive and negative */
const SERIES: { s: Sentiment | null; name: string; key: "totalValue" | "posValue" | "negValue"; word: string; fillOpacity?: number; strokeWidth?: number }[] = [
  { s: null, name: "Tutte le mention", key: "totalValue", word: "tutte le mention", fillOpacity: 0.1, strokeWidth: 1 },
  { s: "positive", name: "Positivo", key: "posValue", word: "positive" },
  { s: "negative", name: "Negativo", key: "negValue", word: "negative" },
];
const seriesColor = (s: Sentiment | null) => SENT_COLOR[s ?? "neutral"];

function RadarLegend() {
  return (
    <div className="mb-2.5 flex flex-wrap items-center gap-x-3 text-xs text-muted-foreground" aria-hidden="true">
      {SERIES.map((x) => (
        <span key={x.name} className="inline-flex items-center gap-1.5">
          <i className="inline-block h-2.5 w-2.5 rounded-[3px]" style={{ background: seriesColor(x.s) }} />{x.name}
        </span>
      ))}
    </div>
  );
}

function BrandBlock({ radar, rows, mode, max, ticks, drill }: {
  radar: BrandRadar; rows: LensRow[]; mode: RadarMode; max: number; ticks: number[]; drill: SectionCtx["drill"];
}) {
  const b = radar.brand;
  const fmt = (v: number) => (mode === "share" ? `${formatInt(Math.round(v))}%` : formatInt(v));
  const of = (theme: string, s?: Sentiment | null) => rows.filter((r) => r.pr.includes(b) && r.t.includes(theme) && (!s || r.s === s));
  const openTheme = (theme: string) => drill(`${b} · ${theme}`, of(theme));
  const openPoint = (theme: string, si: number) => (SERIES[si].s ? drill(`${b} · ${theme} · ${SERIES[si].word}`, of(theme, SERIES[si].s)) : openTheme(theme));
  const axes = radar.axes;
  const drawable = axes.length >= 3 && axes.some((a) => a.total > 0);
  const label = `${b}: tutte le mention, positive e negative su ${axes.length} temi. ${brandSummary(radar)}`;
  // every button of the table, in reading order (theme, positive, negative of each row): one Tab stop, arrows between them
  const keys = axes.flatMap((a) => [a.total > 0 ? `${a.theme}|t` : null, a.pos > 0 ? `${a.theme}|positive` : null, a.neg > 0 ? `${a.theme}|negative` : null])
    .filter((k): k is string => k !== null);
  const roving = useRoving(keys.length);
  return (
    <div className="relative min-w-0 overflow-hidden rounded-xl border border-border p-4">
      <h3 className="text-sm font-semibold text-foreground">
        {b} <span className="font-normal text-muted-foreground">· {formatInt(radar.total)} mention</span>
      </h3>
      {drawable ? (
        <>
          <div className="mt-2"><RadarLegend /></div>
          <Radar axes={axes.map((a) => a.theme)} max={max} ticks={ticks} format={fmt} label={label}
            series={SERIES.map((x) => ({ name: x.name, color: seriesColor(x.s), values: axes.map((a) => a[x.key]), fillOpacity: x.fillOpacity, strokeWidth: x.strokeWidth }))}
            pointTitle={(si, i) => `${b} · ${axes[i].theme} · ${SERIES[si].word}: ${fmt(axes[i][SERIES[si].key])} · clicca per leggerle`}
            axisTitle={(i) => `${axes[i].theme}: ${formatInt(axes[i].total)} mention di ${b} · clicca per leggerle`}
            onPoint={(si, i) => openPoint(axes[i].theme, si)} onAxis={(i) => openTheme(axes[i].theme)} axisEnabled={(i) => axes[i].total > 0} />
        </>
      ) : (
        <p className="mt-2 text-sm text-muted-foreground">{brandLine(radar)}</p>
      )}
      <p className="mt-2 text-sm text-foreground">{brandSummary(radar)}</p>
      <table className="sr-only focus-within:not-sr-only focus-within:mt-2 focus-within:text-xs">
        <caption>{`${b}: mention per tema`}<span className="sr-only">. {ROVING_HINT}</span></caption>
        <thead><tr><th>Tema</th><th>Positive</th><th>Negative</th><th>Neutre</th><th>Totale</th><th>{mode === "share" ? "% sulle mention del brand" : "Tutte le mention"}</th></tr></thead>
        <tbody>{axes.map((a) => (
          <tr key={a.theme}>
            <td>{a.total > 0
              ? <button type="button" {...roving.props(keys.indexOf(`${a.theme}|t`))} aria-label={`${b} · ${a.theme}: ${formatInt(a.total)} mention, apri`} onClick={() => openTheme(a.theme)}>{a.theme}</button>
              : a.theme}</td>
            {SERIES.map((x, si) => {
              if (!x.s) return null;
              const n = x.s === "positive" ? a.pos : a.neg;
              return <td key={x.s}>{n > 0
                ? <button type="button" {...roving.props(keys.indexOf(`${a.theme}|${x.s}`))} aria-label={`${b} · ${a.theme} · ${x.word}: ${formatInt(n)}, apri`} onClick={() => openPoint(a.theme, si)}>{formatInt(n)}</button>
                : 0}</td>;
            })}
            <td>{formatInt(a.neu)}</td>
            <td>{formatInt(a.total)}</td>
            <td>{fmt(a.totalValue)}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}

/** Usage: <BrandRadarCard rows={ctx.rows} brands={payload.brands} themes={payload.themes} drill={drill} />
 *  One radar per brand with mentions, same scale for all; toggle % of the brand's mentions / number of mentions. */
export function BrandRadarCard({ rows, brands, themes, drill, initialMode = "share" }: {
  rows: LensRow[]; brands: string[]; themes: string[]; drill: SectionCtx["drill"]; initialMode?: RadarMode;
}) {
  const [mode, setMode] = useState<RadarMode>(initialMode);
  const data = useMemo(() => brandRadars(rows, brands, themes, mode, RADAR_MAX_AXES), [rows, brands, themes, mode]);
  const one = data.radars.length === 1;
  return (
    <LensCard title={TITLE} note="Clicca un punto o un tema per le mention">
      <div className="mb-3 flex flex-wrap items-center gap-2" role="group" aria-label="Valori del radar">
        {MODES.map((m) => (
          <Button key={m.id} type="button" size="sm" variant={mode === m.id ? "secondary" : "outline"}
            className={mode === m.id ? "ring-1 ring-[hsl(var(--primary-2))]" : undefined} aria-pressed={mode === m.id ? "true" : "false"} onClick={() => setMode(m.id)}>
            {m.label}
          </Button>
        ))}
      </div>
      <p className="mb-3 text-xs text-muted-foreground">
        Stessa scala per tutti i brand. Una mention con più temi conta in ciascuno
        {mode === "share" ? ": nel grafico le % sono sulle mention del brand e la loro somma può superare il 100%." : "."}
        {" "}Nella frase sotto ogni radar le % sono sulle mention del brand su quel tema.
        {data.hidden > 0 && ` Mostrati i ${RADAR_MAX_AXES} temi con più mention (altri ${formatInt(data.hidden)} esclusi).`}
      </p>
      {data.radars.length === 0
        ? <p className="text-sm text-muted-foreground">Nessun brand ha mention nel periodo scelto.</p>
        : (
          <div className={one ? "mx-auto max-w-2xl" : "grid gap-4 lg:grid-cols-2"}>
            {data.radars.map((r) => <BrandBlock key={r.brand} radar={r} rows={rows} mode={mode} max={data.max} ticks={data.ticks} drill={drill} />)}
          </div>
        )}
      {data.noMentions.length > 0 && data.radars.length > 0 && (
        <p className="mt-3 text-xs text-muted-foreground">Nessuna mention nel periodo: {data.noMentions.join(", ")}.</p>
      )}
    </LensCard>
  );
}

/** Brands exist but the themes were not generated: say what to do. */
export function BrandRadarNoThemes({ onCreate }: { onCreate: () => void }) {
  return (
    <LensCard title={TITLE}>
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-sm text-muted-foreground">Per posizionare i brand servono i temi: creali dalla scheda Temi.</p>
        <Button variant="outline" size="sm" onClick={onCreate}>Vai ai temi</Button>
      </div>
    </LensCard>
  );
}
