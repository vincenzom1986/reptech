import { useId, useState } from "react";
import { ChevronDown } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { SentimentEnrichCard } from "@/components/SentimentEnrichCard";
import { AgeEstimateCard } from "@/components/AgeEstimateCard";
import { AgeRefineCard } from "@/components/AgeRefineCard";

/** One panel for the data enrichment jobs: sentiment, age estimate, and (advanced) AI age refinement. */
export function EnrichDataPanel({ projectId, reloadKey = 0 }: { projectId: number; reloadKey?: number }) {
  const [advanced, setAdvanced] = useState(false);
  const advancedId = useId();
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-base font-medium">Arricchisci i dati</CardTitle></CardHeader>
      <CardContent className="divide-y">
        <SentimentEnrichCard projectId={projectId} reloadKey={reloadKey} bare />
        <AgeEstimateCard projectId={projectId} reloadKey={reloadKey} bare />
        <div className="pt-3">
          <button
            type="button"
            aria-expanded={advanced}
            aria-controls={advancedId}
            onClick={() => setAdvanced((v) => !v)}
            className="flex items-center gap-1 rounded text-xs font-medium text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
          >
            <ChevronDown className={`h-3.5 w-3.5 transition-transform ${advanced ? "rotate-180" : ""}`} aria-hidden="true" />
            Opzioni avanzate
          </button>
          <div id={advancedId} hidden={!advanced} className="mt-2">
            {advanced && <AgeRefineCard projectId={projectId} reloadKey={reloadKey} bare />}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
