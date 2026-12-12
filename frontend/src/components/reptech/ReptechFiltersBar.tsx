import { useEffect, useState } from "react";
import { RotateCcw } from "lucide-react";
import { ReptechFilters, ReptechFiltersMeta, SENTIMENT_CLASSES, getReptechFiltersMeta } from "@/api";
import { Button } from "@/components/ui/button";
import { languageLabel, periodLabel, SENTIMENT_SHORT, setTopicNames, topicLabel } from "@/lib/reptechFormat";
import { MultiSelect } from "./MultiSelect";
import { FieldMessage } from "./FieldMessage";
import { useFieldRules } from "./useFieldRules";

/** Filtri del capitolato (RF-WEB-DASH-GEN-OBB-001): periodo mensile/annuale, ente o categoria, topic,
 *  sentiment, fonte, lingua. `annualOnly`: la vista annuale accetta solo l'anno, senza topic/sentiment. */
export function ReptechFiltersBar({ projectId, value, onChange, reloadKey = 0, annualOnly = false, onNames }: {
  projectId: number; value: ReptechFilters; onChange: (f: ReptechFilters) => void; reloadKey?: number; annualOnly?: boolean;
  /** i nomi dei topic arrivano con i metadati: il chiamante ridisegna le sezioni già caricate */
  onNames?: () => void;
}) {
  const [meta, setMeta] = useState<ReptechFiltersMeta | null>(null);
  useEffect(() => {
    getReptechFiltersMeta(projectId).then((m) => { setTopicNames(m.topic_names); setMeta(m); onNames?.(); }).catch(() => setMeta(null));
  }, [projectId, reloadKey]);
  const set = (patch: Partial<ReptechFilters>) => onChange({ ...value, ...patch });
  const periods = annualOnly ? meta?.years ?? [] : [...(meta?.years ?? []), ...(meta?.months ?? [])].sort().reverse();
  const active = Object.values(value).some((v) => (Array.isArray(v) ? v.length > 0 : v !== undefined && v !== ""));
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-card/60 p-2">
      <label className="flex items-center gap-1 text-xs text-muted-foreground">
        Periodo
        <select aria-label="Periodo" className="h-8 rounded-md border bg-background px-2 text-sm text-foreground"
          value={value.period ?? ""} onChange={(e) => set({ period: e.target.value || undefined })}>
          <option value="">Tutto</option>
          {periods.map((p) => <option key={p} value={p}>{periodLabel(p)}</option>)}
        </select>
      </label>
      <MultiSelect label="Enti" value={value.entities ?? []} onChange={(v) => set({ entities: v })}
        options={(meta?.entities ?? []).map((e) => ({ value: e.key, label: e.name }))} />
      <MultiSelect label="Categoria" value={value.categories ?? []} onChange={(v) => set({ categories: v })}
        options={(meta?.categories ?? []).map((c) => ({ value: c, label: c }))} />
      {!annualOnly && (
        <>
          <MultiSelect label="Topic" value={value.topics ?? []} onChange={(v) => set({ topics: v })}
            options={(meta?.topics ?? []).map((t) => ({ value: t, label: topicLabel(t) }))} />
          <MultiSelect label="Sentiment" value={value.sentiments ?? []}
            onChange={(v) => set({ sentiments: v as ReptechFilters["sentiments"] })}
            options={SENTIMENT_CLASSES.map((s) => ({ value: s, label: SENTIMENT_SHORT[s] }))} />
        </>
      )}
      <MultiSelect label="Fonte" value={value.channels ?? []} onChange={(v) => set({ channels: v })}
        options={(meta?.channels ?? []).map((c) => ({ value: c, label: c }))} />
      <MultiSelect label="Lingua" value={value.langs ?? []} onChange={(v) => set({ langs: v })}
        options={(meta?.langs ?? []).map((c) => ({ value: c, label: languageLabel(c) }))} />
      {!annualOnly && <ScoreRange projectId={projectId} min={value.score_min} max={value.score_max}
        onApply={(score_min, score_max) => set({ score_min, score_max })} />}
      {!annualOnly && (meta?.models?.length ?? 0) > 1 && (
        <label className="flex items-center gap-1 text-xs text-muted-foreground" title="Risultati calcolati con un altro modello del registro (verifica del retraining)">
          Modello
          <select aria-label="Modello" className="h-8 max-w-56 rounded-md border bg-background px-2 text-sm text-foreground"
            value={value.model ?? ""} onChange={(e) => set({ model: e.target.value ? Number(e.target.value) : undefined })}>
            <option value="">Attivo</option>
            {meta!.models!.filter((m) => !m.active).map((m) => <option key={m.id} value={m.id} title={m.version}>{m.label}</option>)}
          </select>
        </label>
      )}
      {active && (
        <Button variant="ghost" size="sm" className="h-8 gap-1" onClick={() => onChange({})}>
          <RotateCcw className="h-3.5 w-3.5" /> Azzera filtri
        </Button>
      )}
    </div>
  );
}

/** Intervallo di score (-1…+1) compilato dall'utente, con i controlli configurati (RNF-ACC-OBB-005). */
function ScoreRange({ projectId, min, max, onApply }: {
  projectId: number; min?: number; max?: number; onApply: (min?: number, max?: number) => void;
}) {
  const [lo, setLo] = useState(min === undefined ? "" : String(min));
  const [hi, setHi] = useState(max === undefined ? "" : String(max));
  const [err, setErr] = useState<string | null>(null);
  const check = useFieldRules(projectId);
  useEffect(() => { setLo(min === undefined ? "" : String(min)); setHi(max === undefined ? "" : String(max)); }, [min, max]);
  const num = (v: string) => (v.trim() === "" ? undefined : Number(v.replace(",", ".")));
  const apply = (e: React.FormEvent) => {
    e.preventDefault();
    const bad = check("filtri.score_min", lo) ?? check("filtri.score_max", hi)
      ?? (num(lo) !== undefined && num(hi) !== undefined && num(lo)! > num(hi)! ? "Lo score minimo non può superare il massimo." : null);
    setErr(bad);
    if (!bad) onApply(num(lo), num(hi));
  };
  const cls = "h-8 w-16 rounded-md border bg-background px-2 text-sm text-foreground";
  return (
    <form className="flex flex-wrap items-center gap-1 text-xs text-muted-foreground" onSubmit={apply} aria-label="Intervallo di score">
      Score da
      <input aria-label="Score minimo" inputMode="decimal" className={cls} value={lo} placeholder="-1"
        onChange={(e) => { setLo(e.target.value); setErr(null); }} aria-invalid={!!err} aria-describedby={err ? "score-err" : undefined} />
      a
      <input aria-label="Score massimo" inputMode="decimal" className={cls} value={hi} placeholder="+1"
        onChange={(e) => { setHi(e.target.value); setErr(null); }} aria-invalid={!!err} aria-describedby={err ? "score-err" : undefined} />
      <Button type="submit" size="sm" variant="outline" className="h-8">Applica</Button>
      <FieldMessage id="score-err" message={err} />
    </form>
  );
}
