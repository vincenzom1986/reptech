import { ColumnProposal, SchemaField } from "@/api";
import { confidenceTone } from "@/lib/confidence";

const TONE_CLASS: Record<string, string> = {
  high: "bg-pos/15 text-pos",
  mid: "bg-amber-500/15 text-amber-600",
  low: "bg-muted text-muted-foreground",
};

export function ColumnRow({
  proposal, sample, fields, value, onChange,
}: {
  proposal: ColumnProposal;
  sample: string;
  fields: SchemaField[];
  value: string;
  onChange: (field: string) => void;
}) {
  const conf = confidenceTone(proposal.confidence);
  const ignored = value === "";
  return (
    <tr className={`border-b border-border/60 ${ignored ? "opacity-60" : ""}`}>
      <td className="py-1.5 pr-3 align-top">
        <div className="font-mono text-xs">{proposal.column}</div>
        {sample && <div className="truncate max-w-[200px] text-[11px] text-muted-foreground" title={sample}>es: {sample}</div>}
      </td>
      <td className="py-1.5 pr-3 align-top">
        <select className="h-8 w-44 rounded-md border border-input bg-background px-2 text-sm"
          value={value} onChange={(e) => onChange(e.target.value)}>
          <option value="">(ignora)</option>
          {fields.map((f) => <option key={f.field} value={f.field}>{f.field}</option>)}
        </select>
      </td>
      <td className="py-1.5 pr-3 align-top">
        <span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${TONE_CLASS[conf.tone]}`}>{conf.label}</span>
      </td>
      <td className="py-1.5 align-top">
        <span className="rounded bg-muted px-1.5 py-0.5 text-[11px] text-muted-foreground">{proposal.source}</span>
      </td>
    </tr>
  );
}
