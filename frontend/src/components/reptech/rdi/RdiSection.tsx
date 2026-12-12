import { useEffect, useState } from "react";
import { RdiStatus, getRdiStatus } from "@/api";
import { Button } from "@/components/ui/button";
import { takeNavIntent } from "@/lib/navIntent";
import { RdiActiveConfig } from "./RdiActiveConfig";
import { RdiRehearsal } from "./RdiRehearsal";
import { RdiRunView, RdiRuns } from "./RdiRunView";
import { RdiWizard } from "./RdiWizard";

type Tab = "new" | "runs" | "rehearsal" | "config";
const TABS: { id: Tab; label: string }[] = [
  { id: "new", label: "Nuova valutazione" },
  { id: "runs", label: "Giri" },
  { id: "rehearsal", label: "Prova generale" },
  { id: "config", label: "Configurazione" },
];

function Light({ ok, warn, label, detail }: { ok: boolean; warn?: boolean; label: string; detail: string }) {
  const color = ok ? "bg-emerald-500" : warn ? "bg-amber-500" : "bg-red-500";
  return (
    <div className="flex items-start gap-2 rounded-md border px-3 py-2">
      <span className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${color}`} aria-hidden="true" />
      <div><div className="text-sm font-medium">{label}</div><div className="text-xs text-muted-foreground">{detail}</div></div>
    </div>
  );
}

/** Pronti per la prova? Worker ML, LLM, modello di embedding: verde prima di aprire i file. */
export function RdiReadiness({ reloadKey }: { reloadKey?: number }) {
  const [s, setS] = useState<RdiStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    let stop = false;
    const load = () => getRdiStatus().then((x) => { if (!stop) { setS(x); setErr(null); } }).catch((e) => !stop && setErr(String(e.message ?? e)));
    load();
    const t = setInterval(load, 15000);
    return () => { stop = true; clearInterval(t); };
  }, [reloadKey]);
  if (err) return <p className="text-sm text-destructive">Stato non disponibile: {err}</p>;
  if (!s) return null;
  const workerOk = s.worker.online || s.inline;
  const emb = s.embedding_model;
  const cached = emb ? s.worker.info?.embedding_in_cache?.[emb] : undefined;
  return (
    <div className="grid gap-2 md:grid-cols-3" aria-label="Stato del sistema">
      <Light ok={workerOk} label="Worker ML"
        detail={s.inline ? "Esecuzione nel server web (sviluppo)"
          : s.worker.online ? `Acceso · ultimo segnale ${s.worker.age_seconds ?? 0} s fa · in coda ${s.queue.queued}, in corso ${s.queue.running}`
          : s.worker.seen_at ? `Nessun segnale da ${Math.round((s.worker.age_seconds ?? 0) / 60)} min: i giri restano in coda` : "Mai visto: i giri resteranno in coda"} />
      <Light ok={!!s.llm.model && s.llm.key_configured} warn={!s.llm.model}
        label="Modello linguistico"
        detail={!s.llm.model ? "Non impostato: solo motori locali" : s.llm.key_configured ? `${s.llm.model} · chiave presente (usa «Prova connessione»)` : `${s.llm.model} · manca la chiave del provider`} />
      <Light ok={!emb || cached !== false} warn={cached === undefined && !!emb}
        label="Modello di embedding"
        detail={!emb ? "Nessuno: solo TF-IDF" : cached ? `${emb} · già nel worker` : cached === false ? `${emb} · da scaricare (serve rete dal worker)` : `${emb} · stato non noto`} />
    </div>
  );
}

/** Classificazione testi (prova RDI): esecuzione dei tre task su file forniti al momento. */
export function RdiSection({ onNavigate }: { onNavigate?: (section: "ai", tab?: string) => void }) {
  const [tab, setTab] = useState<Tab>(() => {
    const t = takeNavIntent("rt-rdi");
    return TABS.some((x) => x.id === t) ? (t as Tab) : "new";
  });
  const [open, setOpen] = useState<number | null>(null);
  const [tick, setTick] = useState(0);
  return (
    // pagina a tutta altezza (App): scorre solo questo contenuto
    <div className="min-h-0 flex-1 overflow-y-auto p-6">
    <div className="space-y-4">
      <RdiReadiness reloadKey={tick} />
      <div className="flex flex-wrap gap-1" role="group" aria-label="Parti della valutazione su dataset">
        {TABS.map((t) => (
          <Button key={t.id} size="sm" className="h-8" variant={t.id === tab ? "default" : "outline"} aria-pressed={t.id === tab}
            onClick={() => { setTab(t.id); if (t.id !== "runs") setOpen(null); }}>{t.label}</Button>
        ))}
      </div>
      {tab === "new" && <RdiWizard onStarted={(id) => { setOpen(id); setTab("runs"); setTick((x) => x + 1); }} />}
      {tab === "runs" && (open !== null
        ? <div className="space-y-2">
            <Button size="sm" variant="outline" className="h-8" onClick={() => setOpen(null)}>← Tutti i giri</Button>
            <RdiRunView runId={open} onDeleted={() => { setOpen(null); setTick((x) => x + 1); }} />
          </div>
        : <RdiRuns onOpen={setOpen} reloadKey={tick} />)}
      {tab === "rehearsal" && <RdiRehearsal onOpen={(id) => { setOpen(id); setTab("runs"); }} />}
      {tab === "config" && <RdiActiveConfig onOpenSettings={onNavigate ? () => onNavigate("ai") : undefined} />}
    </div>
    </div>
  );
}
