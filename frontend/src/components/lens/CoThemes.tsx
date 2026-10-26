import { useId, useMemo, useState } from "react";
import { formatInt } from "@/lib/formatNumber";
import { SENT } from "@/lib/lens/core";
import { MATRIX_NEG_THRESHOLD, cellIntensity, coThemes, themeMatrix } from "@/lib/lens/themeMap";
import type { CoTheme, ThemeMatrix } from "@/lib/lens/themeMap";
import type { LensRow } from "@/lib/lens/types";
import { Button } from "@/components/ui/button";
import { SENT_COLOR } from "./colors";
import { SentimentLegend } from "./SentimentLegend";

type Drill = (title: string, rows: LensRow[]) => void;
export type CoView = "list" | "matrix";

const VIEWS: { id: CoView; label: string }[] = [{ id: "list", label: "Elenco" }, { id: "matrix", label: "Matrice" }];
export const CO_LIST_MAX = 10;
export const MATRIX_MAX = 14;

/** «il 12% delle mention su A parla anche di B» (below 1% says so, never 0%) */
export function coSentence(c: CoTheme, theme: string): string {
  const p = c.shareOfTheme * 100;
  const v = p > 0 && p < 1 ? "meno dell'1%" : `il ${formatInt(Math.round(p))}%`;
  return `${v} delle mention su ${theme} parla anche di ${c.theme}`;
}

function CoList({ theme, list, drill }: { theme: string; list: CoTheme[]; drill: Drill }) {
  if (!list.length) return <p className="text-sm text-muted-foreground">Nessun altro tema compare nelle mention su {theme}.</p>;
  const shown = list.slice(0, CO_LIST_MAX);
  const max = Math.max(1, ...shown.map((c) => c.shared));
  return (
    <div>
      <SentimentLegend />
      <ul className="space-y-1">
        {shown.map((c) => (
          <li key={c.theme}>
            <button type="button" onClick={() => drill(`${theme} + ${c.theme}`, c.rows)}
              aria-label={`${c.theme}: ${formatInt(c.shared)} mention in comune con ${theme} (${formatInt(c.pos)} positive, ${formatInt(c.neu)} neutre, ${formatInt(c.neg)} negative), apri`}
              className="w-full rounded-lg px-1.5 py-1 text-left hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
              <span className="flex items-center gap-2.5 text-[12.5px]">
                <span className="w-32 shrink-0 truncate font-semibold sm:w-48" title={c.theme}>{c.theme}</span>
                <span className="flex h-3 flex-1 overflow-hidden rounded-md bg-muted" style={{ maxWidth: `${(100 * c.shared) / max}%`, minWidth: "8%" }}>
                  {(["pos", "neu", "neg"] as const).map((k, i) => c[k] > 0 && (
                    <span key={k} className="h-full" style={{ width: `${(100 * c[k]) / c.shared}%`, background: SENT_COLOR[SENT[i]] }} />
                  ))}
                </span>
                <span className="w-14 text-right tabular-nums text-muted-foreground">{formatInt(c.shared)}</span>
              </span>
              <span className="mt-0.5 block text-xs text-muted-foreground">{coSentence(c, theme)}</span>
            </button>
          </li>
        ))}
      </ul>
      {list.length > shown.length && (
        <p className="mt-2 text-xs text-muted-foreground">Mostrati i {CO_LIST_MAX} temi con più mention in comune (altri {formatInt(list.length - shown.length)}).</p>
      )}
    </div>
  );
}

/** cell colour: red when ≥40% of the shared mentions are negative, grey otherwise; stronger = more shared mentions */
export function cellStyle(count: number, negShare: number, maxOffDiagonal: number): { background: string; color: string } {
  const a = cellIntensity(count, maxOffDiagonal);
  if (count === 0) return { background: "transparent", color: "hsl(var(--muted-foreground))" };
  if (negShare >= MATRIX_NEG_THRESHOLD) {
    const alpha = 0.12 + 0.73 * a;
    return { background: `hsl(var(--neg) / ${alpha.toFixed(2)})`, color: alpha > 0.55 ? "#fff" : "hsl(var(--foreground))" };
  }
  return { background: `hsl(var(--foreground) / ${(0.05 + 0.35 * a).toFixed(2)})`, color: "hsl(var(--foreground))" };
}

function Matrix({ m, drill }: { m: ThemeMatrix; drill: Drill }) {
  const pctTxt = (v: number) => `${formatInt(Math.round(v * 100))}%`;
  return (
    <div>
      <div className="max-w-full overflow-x-auto">
        <table className="border-separate border-spacing-0.5 text-[11.5px]">
          <caption className="sr-only">Mention in comune tra i temi: righe e colonne sono gli stessi temi</caption>
          <thead>
            <tr>
              <td />
              {m.themes.map((t, j) => (
                <th key={t} scope="col" title={t} className="w-9 px-1 pb-1 text-center font-semibold text-muted-foreground">
                  <span aria-hidden="true">{j + 1}</span><span className="sr-only">{t}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {m.themes.map((t, i) => (
              <tr key={t}>
                <th scope="row" title={t} className="max-w-[11rem] truncate pr-2 text-left font-semibold text-foreground">
                  <span aria-hidden="true" className="mr-1 text-muted-foreground">{i + 1}</span>{t}
                </th>
                {m.themes.map((u, j) => {
                  const c = m.cells[i][j];
                  if (i === j) {
                    return <td key={u} title={`${t}: ${formatInt(c.count)} mention in tutto`}
                      className="h-9 w-9 rounded-md bg-muted text-center tabular-nums text-muted-foreground">{formatInt(c.count)}</td>;
                  }
                  const st = cellStyle(c.count, c.negShare, m.maxOffDiagonal);
                  const tip = `${t} e ${u}: ${formatInt(c.count)} mention in comune, ${pctTxt(c.negShare)} negative`;
                  return (
                    <td key={u} className="h-9 w-9 rounded-md p-0 text-center tabular-nums" style={{ background: st.background, color: st.color }}>
                      {c.count > 0
                        ? <button type="button" title={tip} aria-label={`${tip}, apri`} onClick={() => drill(`${t} + ${u}`, c.rows)}
                            className="h-full w-full rounded-md hover:ring-2 hover:ring-[hsl(var(--primary-2))] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">{formatInt(c.count)}</button>
                        : <span title={tip}>·</span>}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-xs text-muted-foreground">
        Ogni cella = mention che parlano di entrambi i temi; più scura = più mention in comune. Rossa quando almeno il {formatInt(MATRIX_NEG_THRESHOLD * 100)}% di quelle mention è negativo.
        Sulla diagonale il totale del tema. Clicca una cella per leggerle.
        {m.hidden > 0 && ` Mostrati i ${MATRIX_MAX} temi con più mention (altri ${formatInt(m.hidden)} esclusi).`}
      </p>
    </div>
  );
}

/** Usage: <CoThemes rows={ctx.rows} themes={themesBySize} drill={ctx.drill} />
 *  «Quando si parla di…»: a theme (default the largest) and the others by shared mentions; or the theme × theme matrix. */
export function CoThemes({ rows, themes, drill, initialView = "list" }: { rows: LensRow[]; themes: string[]; drill: Drill; initialView?: CoView }) {
  const [view, setView] = useState<CoView>(initialView);
  const [choice, setChoice] = useState<string | null>(null);
  const id = useId();
  const theme = choice && themes.includes(choice) ? choice : themes[0] ?? "";
  const list = useMemo(() => (view === "list" && theme ? coThemes(rows, theme) : []), [rows, theme, view]);
  const matrix = useMemo(() => (view === "matrix" ? themeMatrix(rows, themes, MATRIX_MAX) : null), [rows, themes, view]);
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2" role="group" aria-label="Vista dei temi che viaggiano insieme">
        {VIEWS.map((v) => (
          <Button key={v.id} type="button" size="sm" variant={view === v.id ? "secondary" : "outline"}
            className={view === v.id ? "ring-1 ring-[hsl(var(--primary-2))]" : undefined} aria-pressed={view === v.id ? "true" : "false"} onClick={() => setView(v.id)}>
            {v.label}
          </Button>
        ))}
      </div>
      {view === "list" ? (
        <>
          <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
            <label htmlFor={id} className="text-muted-foreground">Quando si parla di</label>
            <select id={id} value={theme} onChange={(e) => setChoice(e.target.value)}
              className="h-8 max-w-full rounded-md border border-input bg-background px-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
              {themes.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
            <span className="text-muted-foreground">si parla anche di:</span>
          </div>
          <CoList theme={theme} list={list} drill={drill} />
        </>
      ) : matrix && <Matrix m={matrix} drill={drill} />}
    </div>
  );
}
