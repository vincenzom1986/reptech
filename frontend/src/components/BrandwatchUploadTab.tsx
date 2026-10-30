import { useEffect, useId, useState, type ReactNode } from "react";
import { bwPull, bwSyncConfig, bwTokenStatus, fetchBwProjects, fetchBwQueries } from "@/api";
import { Button } from "@/components/ui/button";

interface BwProject { id: number; name: string; }
interface BwQuery { id: number; name: string; }

const DEFAULT_NO_TOKEN_HINT = <>Configura il tuo token Brandwatch in <strong>Impostazioni</strong> per usare questa funzione.</>;

export function BrandwatchUploadTab({ projectId, noTokenHint = DEFAULT_NO_TOKEN_HINT, onChanged }: { projectId: number; noTokenHint?: ReactNode; onChanged?: () => void }) {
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
  const [syncSchedule, setSyncSchedule] = useState<string>("daily");
  const [syncSaved, setSyncSaved] = useState(false);
  const uid = useId();
  const fid = (k: string) => `${uid}-${k}`;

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
      onChanged?.();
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
        {noTokenHint}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-2">
        <div>
          <label htmlFor={fid("project")} className="text-xs text-muted-foreground">Progetto BW</label>
          <select id={fid("project")}
            className="mt-1 w-full rounded-md border border-input bg-background px-2 py-1.5 text-sm"
            value={selProject ?? ""}
            onChange={(e) => { setSelProject(e.target.value ? Number(e.target.value) : null); setSelQuery(null); }}
          >
            <option value="">— scegli —</option>
            {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor={fid("query")} className="text-xs text-muted-foreground">Query</label>
          <select id={fid("query")}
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
          <label htmlFor={fid("from")} className="text-xs text-muted-foreground">Dal</label>
          <input id={fid("from")} type="date" className="mt-1 w-full rounded-md border border-input bg-background px-2 py-1.5 text-sm"
            value={startDate} onChange={(e) => setStartDate(e.target.value)} />
        </div>
        <div>
          <label htmlFor={fid("to")} className="text-xs text-muted-foreground">Al</label>
          <input id={fid("to")} type="date" className="mt-1 w-full rounded-md border border-input bg-background px-2 py-1.5 text-sm"
            value={endDate} onChange={(e) => setEndDate(e.target.value)} />
        </div>
      </div>
      <Button size="sm" onClick={handlePull} disabled={loading}>
        {loading ? "Import in corso…" : "Importa"}
      </Button>
      {result && <p role="status" className="text-xs text-pos">{result}</p>}
      {error && <p role="alert" className="text-xs text-neg">{error}</p>}
      {result && !syncSaved && (
        <div className="mt-3 rounded-md border border-blue-200 bg-blue-50 px-4 py-3 space-y-2">
          <p className="text-sm font-medium text-blue-800">Attiva sync automatico</p>
          <div className="flex items-center gap-2">
            <label htmlFor={fid("freq")} className="text-xs text-muted-foreground">Frequenza</label>
            <select id={fid("freq")}
              className="rounded-md border border-input bg-background px-2 py-1 text-sm"
              value={syncSchedule}
              onChange={(e) => setSyncSchedule(e.target.value)}
            >
              <option value="daily">Giornaliero</option>
              <option value="weekly">Settimanale</option>
            </select>
            <Button
              size="sm"
              onClick={async () => {
                try {
                  await bwSyncConfig(projectId, {
                    enabled: true,
                    schedule: syncSchedule,
                    bw_project_id: selProject!,
                    bw_query_id: selQuery!,
                  });
                  setSyncSaved(true);
                  onChanged?.();
                } catch (e) {
                  setError(String(e));
                }
              }}
            >
              Attiva sync
            </Button>
          </div>
        </div>
      )}
      {syncSaved && <p role="status" className="text-xs text-pos">Sync attivato!</p>}
    </div>
  );
}
