import { Download, Presentation } from "lucide-react";
import { AnalyticsFilters, exportUrl } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

/** Usage: <ExportPanel projectId={id} filters={f} />, or `embedded` inside a card that already has its title
 *  (Report completo): same text and buttons, without the own card and «Esportazione» title. */
export function ExportPanel({ projectId, filters, embedded = false }: { projectId: number; filters: AnalyticsFilters; embedded?: boolean }) {
  const body = (
    <div className="space-y-3">
        <p className="text-xs text-muted-foreground">I file rispettano tutti i filtri attivi (periodo, canale, spam, duplicati, brand). Excel include i fogli Mentions + Summary.</p>
        <div className="flex gap-2">
          <Button asChild>
            <a href={exportUrl(projectId, "xlsx", filters)}><Download className="mr-2 h-4 w-4" /> Esporta Excel</a>
          </Button>
          <Button asChild variant="outline">
            <a href={exportUrl(projectId, "csv", filters)}><Download className="mr-2 h-4 w-4" /> Esporta CSV</a>
          </Button>
          <Button asChild variant="outline">
            <a href={exportUrl(projectId, "pptx", filters)}><Presentation className="mr-2 h-4 w-4" /> Esporta PPTX</a>
          </Button>
        </div>
    </div>
  );
  if (embedded) return body;
  return (
    <Card>
      <CardHeader><CardTitle>Esportazione</CardTitle></CardHeader>
      <CardContent>{body}</CardContent>
    </Card>
  );
}
