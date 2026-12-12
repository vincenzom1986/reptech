import { useEffect, useState } from "react";
import { RdiStatus, getRdiStatus } from "@/api";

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
  if (err) return <p role="alert" className="text-sm text-destructive">Stato non disponibile: {err}</p>;
  if (!s) return null;
  const workerOk = s.worker.online || s.inline;
  const emb = s.embedding_model;
  const cached = emb ? s.worker.info?.embedding_in_cache?.[emb] : undefined;
  return (
    <div role="group" className="grid gap-2 md:grid-cols-3" aria-label="Stato del sistema">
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
