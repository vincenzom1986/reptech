import { Card, CardContent, typography } from "@/design-system";

/** Indicatore con etichetta, valore grande e nota (Elaborazione, Consegna). */
export function Indicator({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <Card><CardContent className="space-y-1 py-4">
      <div className={typography.label}>{label}</div>
      <div className="text-2xl font-semibold tabular-nums">{value}</div>
      <div className={typography.caption}>{hint}</div>
    </CardContent></Card>
  );
}
