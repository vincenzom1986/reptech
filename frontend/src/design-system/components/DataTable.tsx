import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { typography } from "../tokens";

export interface DataTableColumn<T> {
  key: string;
  header: string;
  cell: (row: T) => ReactNode;
  align?: "left" | "right";
  className?: string;
}

/** Tabella compatta per elenchi (pagine «lista + modifica»): intestazioni maiuscole piccole, righe separate. */
export function DataTable<T>({ columns, rows, rowKey, caption, className }: {
  columns: DataTableColumn<T>[]; rows: T[]; rowKey: (row: T) => string; caption?: string; className?: string;
}) {
  return (
    <div className={cn("overflow-x-auto", className)}>
      <table className="w-full text-sm">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead>
          <tr className="border-b border-border">
            {columns.map((c) => (
              <th key={c.key} scope="col" className={cn(typography.label, "px-3 py-2 first:pl-5 last:pr-5", c.align === "right" ? "text-right" : "text-left")}>{c.header}</th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {rows.map((r) => (
            <tr key={rowKey(r)} className="align-top hover:bg-muted/40">
              {columns.map((c) => (
                <td key={c.key} className={cn("px-3 py-2 first:pl-5 last:pr-5", c.align === "right" && "text-right", c.className)}>{c.cell(r)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
