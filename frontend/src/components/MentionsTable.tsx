import { useEffect, useState } from "react";
import { Mention, listMentions } from "../api";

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
    <div className="p-4 border rounded-lg overflow-x-auto">
      <h2 className="font-semibold mb-2">Mentions ({mentions.length})</h2>
      {error && <p className="text-red-600 mb-2">{error}</p>}
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left border-b">
            <th className="py-1 pr-3">Autore</th>
            <th className="py-1 pr-3">Testo</th>
            <th className="py-1 pr-3">Sentiment</th>
            <th className="py-1 pr-3">Like</th>
            <th className="py-1 pr-3">Data</th>
          </tr>
        </thead>
        <tbody>
          {mentions.map((m) => (
            <tr key={m.id} className="border-b">
              <td className="py-1 pr-3">{m.author_handle}</td>
              <td className="py-1 pr-3">{m.text}</td>
              <td className="py-1 pr-3">{m.sentiment ?? ""}</td>
              <td className="py-1 pr-3">{m.likes ?? ""}</td>
              <td className="py-1 pr-3">{m.published_at?.slice(0, 10) ?? ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
