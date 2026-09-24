import { useState } from "react";
import { ExternalLink, Reply } from "lucide-react";
import { ReptechFilters, ReptechMentionKind, listReptechMentions } from "@/api";
import { Button } from "@/components/ui/button";
import { formatMinutes, formatScore, MATCH_METHOD_LABEL, SENTIMENT_COLORS, SENTIMENT_SHORT, topicLabel } from "@/lib/reptechFormat";
import { Panel } from "./widgets";
import { useReptech } from "./useReptech";

const KINDS: { id: ReptechMentionKind; label: string }[] = [
  { id: "interlocutions", label: "Interlocuzioni" },
  { id: "posts", label: "Post degli utenti" },
  { id: "entity_posts", label: "Post degli enti" },
  { id: "articles", label: "Articoli" },
];
const PAGE = 20;

/** Lettura del testo completo dei contenuti che soddisfano i filtri (RF-WEB-DASH-SOC-OBB-010, NEWS-OBB-005). */
export function MentionReader({ projectId, filters, initialKind = "interlocutions", kinds = KINDS }: {
  projectId: number; filters: ReptechFilters; initialKind?: ReptechMentionKind; kinds?: typeof KINDS;
}) {
  const [kind, setKind] = useState<ReptechMentionKind>(initialKind);
  const [offset, setOffset] = useState(0);
  const { data, loading, error } = useReptech(() => listReptechMentions(projectId, filters, kind, PAGE, offset),
    [projectId, filters, kind, offset]);
  return (
    <Panel title="Contenuti" hint="Testo completo dei contenuti che soddisfano i filtri, con fonte, sentiment, topic (e parole chiave che lo hanno determinato) e la risposta dell'ente abbinata.">
      <div className="mb-3 flex flex-wrap gap-1">
        {kinds.map((k) => (
          <Button key={k.id} size="sm" variant={k.id === kind ? "default" : "outline"} className="h-7"
            onClick={() => { setKind(k.id); setOffset(0); }}>{k.label}</Button>
        ))}
      </div>
      {error && <p className="text-sm text-destructive">Errore: {error}</p>}
      {loading && !data && <p className="text-sm text-muted-foreground">Caricamento…</p>}
      {data && data.rows.length === 0 && <p className="text-sm text-muted-foreground">Nessun contenuto con questi filtri.</p>}
      <ul className="divide-y">
        {data?.rows.map((m) => (
          <li key={m.id} className="space-y-1.5 py-3 text-sm">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
              <span className="font-medium text-foreground">{m.author ?? "—"}</span>
              <span>{m.channel ?? "—"}</span>
              <span>{m.published_at ? new Date(m.published_at).toLocaleString("it-IT") : "—"}</span>
              {m.entity_name && <span className="rounded bg-muted px-1.5">{m.entity_name}{m.mention_kind ? ` · ${m.mention_kind === "explicit" ? "esplicita" : "implicita"}` : ""}</span>}
              {m.sentiment_class && (
                <span className="rounded px-1.5 text-white" style={{ background: SENTIMENT_COLORS[m.sentiment_class] }}
                  title={m.sentiment_rationale ?? undefined}>
                  {SENTIMENT_SHORT[m.sentiment_class]} {formatScore(m.sentiment_score)}
                </span>
              )}
              {m.topic && <span className="rounded border px-1.5 capitalize" title={m.topic_evidence.length ? `Parole chiave: ${m.topic_evidence.join(", ")}` : undefined}>{topicLabel(m.topic)}</span>}
              {m.url && <a href={m.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-primary hover:underline">fonte <ExternalLink className="h-3 w-3" /></a>}
            </div>
            {m.title && <p className="font-medium">{m.title}</p>}
            <p className="whitespace-pre-wrap">{m.text}</p>
            {m.topic_evidence.length > 0 && <p className="text-xs text-muted-foreground">Topic determinato da: {m.topic_evidence.join(", ")}</p>}
            {m.interlocution && (
              <div className="rounded-md border-l-2 border-primary/60 bg-muted/40 p-2 text-xs">
                {m.interlocution.response_text ? (
                  <>
                    <div className="flex items-center gap-1 font-medium"><Reply className="h-3 w-3" /> Risposta dell'ente dopo {formatMinutes(m.interlocution.response_minutes)}
                      <span className="font-normal text-muted-foreground">— {MATCH_METHOD_LABEL[m.interlocution.match_method] ?? m.interlocution.match_method}</span></div>
                    <p className="mt-1 whitespace-pre-wrap">{m.interlocution.response_text}</p>
                  </>
                ) : <span className="text-muted-foreground">Nessuna risposta dell'ente rilevata</span>}
                {m.interlocution.reiteration && <p className="mt-1 font-medium text-neg">Reiterazione: l'utente aveva già segnalato lo stesso tema nei 7 giorni precedenti</p>}
              </div>
            )}
          </li>
        ))}
      </ul>
      {data && data.total > PAGE && (
        <div className="mt-3 flex items-center justify-between text-xs text-muted-foreground">
          <span>{offset + 1}–{Math.min(offset + PAGE, data.total)} di {data.total.toLocaleString("it-IT")}</span>
          <div className="flex gap-1">
            <Button size="sm" variant="outline" className="h-7" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Precedenti</Button>
            <Button size="sm" variant="outline" className="h-7" disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>Successivi</Button>
          </div>
        </div>
      )}
    </Panel>
  );
}
