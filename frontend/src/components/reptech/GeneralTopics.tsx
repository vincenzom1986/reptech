import { useState } from "react";
import { RefreshCw } from "lucide-react";
import { GeneralTopicRow, TopicModelStatus, getTopicModelStatus, requestTopicModel } from "@/api";
import { useAuthContext } from "@/auth";
import { Button } from "@/components/ui/button";
import { formatPct, formatScore, RUN_STATUS_LABEL } from "@/lib/reptechFormat";
import { n, SentimentBar, SentimentLegend } from "./widgets";
import { useReptech } from "./useReptech";

/** Topic generali scoperti dal topic modelling non supervisionato (RF-NEWS-OBB-003), con lo stato del
 *  modello e, per il Supervisor, il ricalcolo (eseguito dal worker ML). */
export function GeneralTopics({ projectId, items, selected, onPick, showStatus = true }: {
  projectId: number; items: GeneralTopicRow[]; selected?: number; onPick?: (topic: number) => void; showStatus?: boolean;
}) {
  const { me } = useAuthContext();
  const supervisor = me?.user.role === "admin" || me?.user.role === "owner";
  const [tick, setTick] = useState(0);
  const { data: st } = useReptech<TopicModelStatus>(() => getTopicModelStatus(projectId), [projectId, tick]);
  const latest = st?.latest, active = st?.active;
  const pending = latest && (latest.status === "queued" || latest.status === "running");
  return (
    <div className="space-y-3">
      {showStatus && <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        {active ? <span>Modello {active.model_version} · aggiornato il {active.finished_at ? new Date(active.finished_at).toLocaleString("it-IT") : "—"}</span>
          : <span>Nessun modello ancora addestrato.</span>}
        {latest && latest.id !== active?.id && (
          <span className={latest.status === "failed" ? "text-destructive" : ""}>
            Ultima richiesta: {RUN_STATUS_LABEL[latest.status] ?? latest.status}{latest.error ? ` (${latest.error})` : ""}
          </span>
        )}
        {supervisor && (
          <Button size="sm" variant="outline" className="ml-auto h-7" disabled={!!pending}
            onClick={() => requestTopicModel(projectId).finally(() => setTick((t) => t + 1))}>
            <RefreshCw className="mr-1 h-3 w-3" />{pending ? "Richiesta in coda" : "Ricalcola topic"}
          </Button>
        )}
      </div>}
      {items.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          {active ? "Nessun contenuto del periodo assegnato a un topic generale." : "I topic generali compaiono quando il worker ML ha elaborato i dati."}
        </p>
      ) : (
        <ul className="space-y-2 text-sm">
          {items.map((t) => (
            <li key={t.topic}>
              <button type="button" onClick={() => onPick?.(t.topic)}
                className={`w-full rounded-md p-1 text-left hover:bg-muted/50 ${selected === t.topic ? "bg-muted" : ""}`}
                title={`${t.count} contenuti, score medio ${formatScore(t.avg_score)}`}>
                <div className="flex items-baseline justify-between gap-2">
                  <span className="truncate font-medium">{t.label}</span>
                  <span className="shrink-0 text-xs tabular-nums text-muted-foreground">{n(t.count)} · {formatPct(t.pct)}</span>
                </div>
                <div className="mb-1 truncate text-xs text-muted-foreground">{t.keywords.slice(0, 8).join(", ")}</div>
                <SentimentBar split={t.sentiment} />
              </button>
            </li>
          ))}
        </ul>
      )}
      {items.length > 0 && <SentimentLegend />}
    </div>
  );
}
