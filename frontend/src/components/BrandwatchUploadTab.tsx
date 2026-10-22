import { useEffect, useState } from "react";
import { bwPull, bwTokenStatus, fetchBwProjects, fetchBwQueries } from "@/api";
import { Button } from "@/components/ui/button";

interface BwProject { id: number; name: string; }
interface BwQuery { id: number; name: string; }

export function BrandwatchUploadTab({ projectId }: { projectId: number }) {
  const [hasToken, setHasToken] = useState<boolean | null>(null);
  const [projects, setProjects] = useState<BwProject[]>([]);
  const [queries, setQueries] = useState<BwQuery[]>([]);
  const [selProject, setSelProject] = useState<number | null>(null);
  const [selQuery, setSelQuery] = useState<number | null>(null);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    bwTokenStatus()
      .then((s) => {
        setHasToken(s.has_token);
        if (s.has_token) {
          fetchBwProjects()
            .then(setProjects)
            .catch(() => setError("Impossibile caricare i progetti BW. Verifica il token."));
        }
      })
      .catch(() => setHasToken(false));
  }, []);

  useEffect(() => {
    if (selProject == null) { setQueries([]); setSelQuery(null); return; }
    fetchBwQueries(selProject)
      .then(setQueries)
      .catch(() => setError("Impossibile caricare le query BW."));
  }, [selProject]);

  async function handlePull() {
    if (selProject == null || selQuery == null || !startDate || !endDate) {
      setError("Compila tutti i campi prima di importare."); return;
    }
    setLoading(true); setError(null); setResult(null);
    try {
      const res = await bwPull(projectId, {
        bw_project_id: selProject,
        bw_query_id: selQuery,
        start_date: startDate,
        end_date: endDate,
      });
      setResult(`Importate ${res.inserted} mention${res.skipped > 0 ? ` (${res.skipped} già presenti)` : ""} su ${res.total} totali.`);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  if (hasToken === null) return <p className="text-sm text-muted-foreground">Carico…</p>;

  if (!hasToken) {
    return (
      <div className="rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-800">
        Configura il tuo token Brandwatch in <strong>Impostazioni</strong> per usare questa funzione.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-2">
        <div>
          <label className="text-xs text-muted-foreground">Progetto BW</label>
          <select
            className="mt-1 w-full rounded-md border border-input bg-background px-2 py-1.5 text-sm"
            value={selProject ?? ""}
            onChange={(e) => { setSelProject(e.target.value ? Number(e.target.value) : null); setSelQuery(null); }}
          >
            <option value="">— scegli —</option>
            {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </div>
        <div>
          <label className="text-xs text-muted-foreground">Query</label>
          <select
            className="mt-1 w-full rounded-md border border-input bg-background px-2 py-1.5 text-sm"
            value={selQuery ?? ""}
            onChange={(e) => setSelQuery(e.target.value ? Number(e.target.value) : null)}
            disabled={!selProject}
          >
            <option value="">— scegli —</option>
            {queries.map((q) => <option key={q.id} value={q.id}>{q.name}</option>)}
          </select>
        </div>
        <div>
          <label className="text-xs text-muted-foreground">Dal</label>
          <input type="date" className="mt-1 w-full rounded-md border border-input bg-background px-2 py-1.5 text-sm"
            value={startDate} onChange={(e) => setStartDate(e.target.value)} />
        </div>
        <div>
          <label className="text-xs text-muted-foreground">Al</label>
          <input type="date" className="mt-1 w-full rounded-md border border-input bg-background px-2 py-1.5 text-sm"
            value={endDate} onChange={(e) => setEndDate(e.target.value)} />
        </div>
      </div>
      <Button size="sm" onClick={handlePull} disabled={loading}>
        {loading ? "Import in corso…" : "Importa"}
      </Button>
      {result && <p className="text-xs text-green-600">{result}</p>}
      {error && <p className="text-xs text-red-600">{error}</p>}
    </div>
  );
}
