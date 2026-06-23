import { useEffect, useState } from "react";
import { Mention, listMentions } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { sentimentTone } from "@/lib/sentimentTone";

const TONE: Record<string, string> = {
  pos: "bg-pos/15 text-pos",
  neg: "bg-neg/15 text-neg",
  neu: "bg-muted text-muted-foreground",
  na: "text-muted-foreground",
};

export function MentionsTable({ projectId, reloadKey }: { projectId: number; reloadKey: number }) {
  const [mentions, setMentions] = useState<Mention[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    listMentions(projectId)
      .then((data) => { if (!cancelled) setMentions(data); })
      .catch((e) => { if (!cancelled) setError(String(e)); });
    return () => { cancelled = true; };
  }, [projectId, reloadKey]);

  return (
    <Card>
      <CardHeader><CardTitle className="text-sm">Mentions ({mentions.length})</CardTitle></CardHeader>
      <CardContent>
        {error && <p className="mb-2 text-sm text-destructive">{error}</p>}
        {mentions.length === 0 && !error ? (
          <p className="text-sm text-muted-foreground">Nessuna mention ancora. Carica e importa un file.</p>
        ) : (
          <div className="max-h-[480px] overflow-auto">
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
