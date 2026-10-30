import { isValidElement } from "react";
import type { ReactNode } from "react";
import type { LensRow } from "@/lib/lens/types";
import { formatInt } from "@/lib/formatNumber";
import { CLICK_CLS, mouseClickProps } from "./clickable";

/** A clickable cell: shows `v`, opens the drawer with `rows` (title defaults to the table title). */
export interface ClickCell { v: ReactNode; rows: LensRow[]; title?: string }
export type Cell = ReactNode | ClickCell;

function isClickCell(c: Cell): c is ClickCell {
  return typeof c === "object" && c !== null && !isValidElement(c) && "rows" in c && "v" in c;
}

/** a real button inside a cell: the cell keeps its table role (a td with role=button would hide it from table navigation) */
function CellButton({ label, onActivate, className = "", children }: { label: string; onActivate: () => void; className?: string; children: ReactNode }) {
  return (
    <button type="button" aria-label={label} title={label} className={`${CLICK_CLS} rounded-sm text-left ${className}`}
      onClick={(e) => { e.stopPropagation(); onActivate(); }}>
      {children}
    </button>
  );
}

/** Usage: <DataTable title="Top autori" head={["Autore","Mention"]} rows={[[ {v:"@mario", rows, title:"Mario"}, 12 ]]} numCols={[1]} drill={ctx.drill} />
 *  Sticky header, 460px scroll container. numCols are right-aligned. rowDrill[i] = [title, rows] makes row i clickable:
 *  the whole row with the mouse, and a button in its first cell for keyboard and screen readers (the row stays a row,
 *  so a link in another cell is not nested inside a control). */
export function DataTable({ head, rows, numCols = [], rowDrill, drill, title = "", empty = "Nessun dato con questi filtri: allarga il periodo o azzerali." }: {
  head: string[]; rows: Cell[][]; numCols?: number[]; rowDrill?: ([string, LensRow[]] | null | undefined)[];
  drill: (title: string, rows: LensRow[]) => void; title?: string; empty?: string;
}) {
  if (!rows.length) return <p className="text-xs text-muted-foreground">{empty}</p>;
  return (
    <div className="max-h-[460px] overflow-auto rounded-[10px]">
      {/* the table title is its name: a screen reader listing the tables of the page hears «Promoter», «Detractor»… */}
      <table aria-label={title || undefined} className="w-full border-separate border-spacing-0 text-[12.5px]">
        <thead>
          <tr>{head.map((h, i) => (
            <th key={i} scope="col" className={`sticky top-0 z-[1] border-b border-border bg-muted px-2.5 py-2 text-[10.5px] font-bold uppercase tracking-[0.06em] text-muted-foreground ${numCols.includes(i) ? "text-right" : "text-left"}`}>{h}</th>
          ))}</tr>
        </thead>
        <tbody>
          {rows.map((r, ri) => {
            const rd = rowDrill?.[ri];
            // a row that has clickable cells is not itself a target: the cells are
            const hasCellDrill = r.some((c) => isClickCell(c) && c.rows.length > 0);
            const rowOpen = rd && rd[1].length && !hasCellDrill ? { label: `${rd[0]}: ${formatInt(rd[1].length)} mention, apri`, run: () => drill(rd[0], rd[1]) } : null;
            return (
              <tr key={ri} {...(rowOpen ? mouseClickProps(rowOpen.label, rowOpen.run) : {})} className={`${rowOpen ? "cursor-pointer" : ""} hover:bg-muted/60`}>
                {r.map((c, i) => {
                  const cc = isClickCell(c) ? c : null;
                  const cellOpen = cc && cc.rows.length ? { label: `${cc.title ?? title}: ${formatInt(cc.rows.length)} mention`, run: () => drill(cc.title ?? title, cc.rows) } : null;
                  const content = cc ? cc.v : (c as ReactNode);
                  return (
                    <td key={i}
                      className={`border-b border-border px-2.5 py-2 align-top ${numCols.includes(i) ? "whitespace-nowrap text-right tabular-nums" : ""} ${cellOpen ? "font-semibold text-[hsl(var(--primary-2))]" : ""}`}>
                      {cellOpen ? <CellButton label={cellOpen.label} onActivate={cellOpen.run} className="hover:underline">{content}</CellButton>
                        : rowOpen && i === 0 ? <CellButton label={rowOpen.label} onActivate={rowOpen.run}>{content}</CellButton>
                        : content}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
