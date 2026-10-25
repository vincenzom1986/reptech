import { useEffect, useState } from "react";
import { Mention, listMentions } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { SlideDrawer } from "@/components/ui/slide-drawer";
import { sentimentTone } from "@/lib/sentimentTone";
import { formatInt } from "@/lib/formatNumber";

const TONE: Record<string, string> = {
  pos: "bg-pos/15 text-pos",
  neg: "bg-neg/15 text-neg",
  neu: "bg-muted text-muted-foreground",
  na: "text-muted-foreground",
};

const PAGE_SIZE = 50;

export function MentionsTable({ projectId, reloadKey }: { projectId: number; reloadKey: number }) {
  const [mentions, setMentions] = useState<Mention[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Mention | null>(null);

  useEffect(() => {
    setOffset(0);
  }, [projectId, reloadKey]);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    setLoading(true);
    listMentions(projectId, { limit: PAGE_SIZE, offset })
      .then((data) => {
        if (!cancelled) {
          setMentions(data.items);
          setTotal(data.total);
        }
      })
      .catch((e) => { if (!cancelled) setError(String(e)); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [projectId, reloadKey, offset]);

  const pageStart = total === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(offset + mentions.length, total);
  const canPrev = offset > 0;
  const canNext = offset + PAGE_SIZE < total;

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-3">
        <CardTitle className="text-base">Contenuti ({formatInt(total)})</CardTitle>
        {total > 0 && (
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <span>{formatInt(pageStart)}-{formatInt(pageEnd)} di {formatInt(total)}</span>
            <Button variant="outline" size="sm" disabled={!canPrev || loading} onClick={() => setOffset((v) => Math.max(0, v - PAGE_SIZE))}>
              Precedente
            </Button>
            <Button variant="outline" size="sm" disabled={!canNext || loading} onClick={() => setOffset((v) => v + PAGE_SIZE)}>
              Avanti
            </Button>
          </div>
        )}
      </CardHeader>
      <CardContent>
        {error && <p className="mb-2 text-sm text-destructive">{error}</p>}
        {loading && mentions.length === 0 ? (
          <div className="space-y-2">
            {Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-8 w-full rounded-md" />)}
          </div>
        ) : mentions.length === 0 && !error ? (
          <p className="text-sm text-muted-foreground">Nessuna mention ancora. Carica e importa un file.</p>
        ) : (
          <div className="max-h-[480px] overflow-auto" tabIndex={0} role="region" aria-label="Tabella delle menzioni (scorrevole)">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-muted/60 backdrop-blur">
                <tr className="text-left text-xs text-muted-foreground">
                  <th className="py-1.5 pr-3 font-medium">Autore</th>
                  <th className="py-1.5 pr-3 font-medium">Testo</th>
                  <th className="py-1.5 pr-3 font-medium">Sentiment</th>
                  <th className="py-1.5 pr-3 font-medium">Like</th>
                  <th className="py-1.5 font-medium">Data</th>
                </tr>
              </thead>
              <tbody>
                {mentions.map((m) => {
                  const s = sentimentTone(m.sentiment);
                  return (
                    <tr
                      key={m.id}
                      onClick={() => setSelected(m)}
                      className="cursor-pointer border-b border-border/60 hover:bg-muted/50 transition-colors"
                    >
                      <td className="max-w-[140px] truncate py-1.5 pr-3">{m.author_handle ?? "(n/d)"}</td>
                      <td className="max-w-[420px] truncate py-1.5 pr-3" title={m.text ?? ""}>{m.text}</td>
                      <td className="py-1.5 pr-3"><span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${TONE[s.tone]}`}>{s.label}</span></td>
                      <td className="py-1.5 pr-3">{m.likes ?? ""}</td>
                      <td className="whitespace-nowrap py-1.5">{m.published_at?.slice(0, 10) ?? ""}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>

      {selected && (() => {
        const s = sentimentTone(selected.sentiment);
        return (
          <SlideDrawer
            open={!!selected}
            onClose={() => setSelected(null)}
            title="Dettaglio contenuto"
          >
            <div className="space-y-4 text-sm">
              <div className="space-y-1">
                <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Autore</p>
                <p className="font-medium">{selected.author_handle ?? "(n/d)"}</p>
              </div>
              <div className="space-y-1">
                <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Sentiment</p>
                <span className={`inline-block rounded-full px-2 py-0.5 text-[11px] font-medium ${TONE[s.tone]}`}>{s.label}</span>
              </div>
              {selected.channel && (
                <div className="space-y-1">
                  <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Canale</p>
                  <p>{selected.channel}</p>
                </div>
              )}
              {selected.published_at && (
                <div className="space-y-1">
                  <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Data</p>
                  <p>{selected.published_at.slice(0, 10)}</p>
                </div>
              )}
              {selected.likes != null && (
                <div className="space-y-1">
                  <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Like</p>
                  <p>❤️ {formatInt(selected.likes)}</p>
                </div>
              )}
              {selected.text && (
                <div className="space-y-1">
                  <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Testo completo</p>
                  <p className="whitespace-pre-wrap leading-relaxed text-foreground">{selected.text}</p>
                </div>
              )}
            </div>
          </SlideDrawer>
        );
      })()}
    </Card>
  );
}
