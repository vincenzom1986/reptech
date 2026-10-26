import { isValidElement } from "react";
import type { ReactNode } from "react";
import type { LensRow } from "@/lib/lens/types";
import { formatInt } from "@/lib/formatNumber";
import { CLICK_CLS, clickableProps } from "./clickable";

/** A clickable cell: shows `v`, opens the drawer with `rows` (title defaults to the table title). */
export interface ClickCell { v: ReactNode; rows: LensRow[]; title?: string }
export type Cell = ReactNode | ClickCell;

function isClickCell(c: Cell): c is ClickCell {
  return typeof c === "object" && c !== null && !isValidElement(c) && "rows" in c && "v" in c;
}

/** Usage: <DataTable title="Top autori" head={["Autore","Mention"]} rows={[[ {v:"@mario", rows, title:"Mario"}, 12 ]]} numCols={[1]} drill={ctx.drill} />
 *  Sticky header, 460px scroll container. numCols are right-aligned. rowDrill[i] = [title, rows] makes row i clickable. */
export function DataTable({ head, rows, numCols = [], rowDrill, drill, title = "", empty = "Nessun dato con questi filtri: allarga il periodo o azzerali." }: {
  head: string[]; rows: Cell[][]; numCols?: number[]; rowDrill?: ([string, LensRow[]] | null | undefined)[];
  drill: (title: string, rows: LensRow[]) => void; title?: string; empty?: string;
}) {
  if (!rows.length) return <p className="text-xs text-muted-foreground">{empty}</p>;
  return (
    <div className="max-h-[460px] overflow-auto rounded-[10px]">
      <table className="w-full border-separate border-spacing-0 text-[12.5px]">
        <thead>
          <tr>{head.map((h, i) => (
            <th key={i} scope="col" className={`sticky top-0 z-[1] border-b border-border bg-muted px-2.5 py-2 text-[10.5px] font-bold uppercase tracking-[0.06em] text-muted-foreground ${numCols.includes(i) ? "text-right" : "text-left"}`}>{h}</th>
          ))}</tr>
        </thead>
        <tbody>
          {rows.map((r, ri) => {
            const rd = rowDrill?.[ri];
            // a row that has clickable cells is not itself a control: the cells are the targets (no nested interactive elements)
            const hasCellDrill = r.some((c) => isClickCell(c) && c.rows.length > 0);
            const rowProps = rd && rd[1].length && !hasCellDrill ? clickableProps(`${rd[0]}: ${formatInt(rd[1].length)} mention`, () => drill(rd[0], rd[1])) : null;
            return (
              <tr key={ri} {...(rowProps ?? {})} className={`${rowProps ? CLICK_CLS : ""} hover:bg-muted/60`}>
                {r.map((c, i) => {
                  const cc = isClickCell(c) ? c : null;
                  const props = cc && cc.rows.length ? clickableProps(`${cc.title ?? title}: ${formatInt(cc.rows.length)} mention`, () => drill(cc.title ?? title, cc.rows)) : null;
                  return (
                    <td key={i} {...(props ?? {})}
                      className={`border-b border-border px-2.5 py-2 align-top ${numCols.includes(i) ? "whitespace-nowrap text-right tabular-nums" : ""} ${props ? `${CLICK_CLS} font-semibold text-[hsl(var(--primary-2))] hover:underline` : ""}`}>
                      {cc ? cc.v : (c as ReactNode)}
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
