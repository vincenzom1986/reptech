import { useEffect, useState } from "react";
import { Mention, listMentions } from "../api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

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
    <Card className="overflow-x-auto">
      <CardHeader>
        <CardTitle className="text-sm">Mentions ({mentions.length})</CardTitle>
      </CardHeader>
      <CardContent>
        {error && <p className="text-destructive mb-2">{error}</p>}
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left border-b border-border">
              <th className="py-1 pr-3 text-muted-foreground">Autore</th>
              <th className="py-1 pr-3 text-muted-foreground">Testo</th>
              <th className="py-1 pr-3 text-muted-foreground">Sentiment</th>
              <th className="py-1 pr-3 text-muted-foreground">Like</th>
              <th className="py-1 pr-3 text-muted-foreground">Data</th>
            </tr>
          </thead>
          <tbody>
            {mentions.map((m) => (
              <tr key={m.id} className="border-b border-border">
                <td className="py-1 pr-3">{m.author_handle}</td>
                <td className="py-1 pr-3">{m.text}</td>
                <td className="py-1 pr-3">{m.sentiment ?? ""}</td>
                <td className="py-1 pr-3">{m.likes ?? ""}</td>
                <td className="py-1 pr-3">{m.published_at?.slice(0, 10) ?? ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}
