import { ReactNode } from "react";
import { A11ySeries, chartRows } from "@/lib/a11y";

/** Grafico accessibile (RNF-ACC-OBB-001/002, WCAG 1.1.1): il disegno è nascosto alle tecnologie
 *  assistive e al suo posto lo screen reader (JAWS) legge una tabella con gli stessi dati. */
export function ChartA11y({ label, data, x, xName, series, children }: {
  label: string; data: Record<string, unknown>[]; x: string; xName: string; series: A11ySeries[]; children: ReactNode;
}) {
  return (
    <figure className="m-0" aria-label={label}>
      <div aria-hidden="true">{children}</div>
      <table className="sr-only">
        <caption>{label}</caption>
        <thead><tr><th scope="col">{xName}</th>{series.map((s) => <th key={s.key} scope="col">{s.name}</th>)}</tr></thead>
        <tbody>{chartRows(data, x, series).map((r, i) => (
          <tr key={i}><th scope="row">{r[0]}</th>{r.slice(1).map((c, j) => <td key={j}>{c}</td>)}</tr>
        ))}</tbody>
      </table>
    </figure>
  );
}
