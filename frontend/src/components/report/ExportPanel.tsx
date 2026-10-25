import { Download, Presentation } from "lucide-react";
import { AnalyticsFilters, exportUrl } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function ExportPanel({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  return (
    <Card>
      <CardHeader><CardTitle className="text-base">Esportazione</CardTitle></CardHeader>
      <CardContent className="space-y-3">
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
      </CardContent>
    </Card>
  );
}
