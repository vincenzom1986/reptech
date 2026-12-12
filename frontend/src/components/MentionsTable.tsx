import { useEffect, useState } from "react";
import { Mention, listMentions } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { sentimentTone } from "@/lib/sentimentTone";

const TONE: Record<string, string> = {
  pos: "bg-pos/15 text-pos",
  neg: "bg-neg/15 text-neg",
  neu: "bg-muted text-muted-foreground",
  na: "text-muted-foreground",
};

const PAGE_SIZE = 50;

export function MentionsTable({ projectId, reloadKey, title = "Contenuti", hint }: {
  projectId: number; reloadKey: number;
  /** nello spazio RepTech è il controllo dell'import: il lettore dei contenuti è in Dashboard */
  title?: string; hint?: string;
}) {
  const [mentions, setMentions] = useState<Mention[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
        <div>
          <CardTitle className="text-sm">{title} ({total})</CardTitle>
          {hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
        </div>
        {total > 0 && (
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <span>{pageStart}-{pageEnd} di {total}</span>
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
          <p className="text-sm text-muted-foreground">Caricamento mentions...</p>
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
                    <tr key={m.id} className="border-b border-border/60">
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
    </Card>
  );
}
