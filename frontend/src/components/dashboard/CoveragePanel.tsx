import { CoverageBreakdown } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoHint } from "./InfoHint";
import { RankedBarList } from "./RankedBarList";

export function CoveragePanel({ title, hint, breakdown, threshold = 15 }: {
  title: string; hint: string; breakdown: CoverageBreakdown; threshold?: number;
}) {
  const { items, known, total } = breakdown;
  const pct = total ? Math.round((known / total) * 100) : 0;
  if (pct < threshold) {
    return (
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center gap-1.5 text-lg font-semibold">{title}<InfoHint text={hint} /></CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-muted-foreground">Dato insufficiente: solo {pct}% dei post ha il dato.</p>
        </CardContent>
      </Card>
    );
  }
  return <RankedBarList title={title} hint={hint} items={items} caption={`Copertura: ${pct}% dei post · "(sconosciuto)" escluso`} />;
}
