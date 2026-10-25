import { useEffect, useState } from "react";
import { AnalyticsFilters, ThemeExample, ThemesResult, generateThemes, getThemeExamples, getThemes } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ModelCustomInput, ModelHelp, ModelSelect, useModelSelect } from "@/components/ai/ModelSelect";
import { FiltersBar } from "@/components/dashboard/Filters";
import { formatInt } from "@/lib/formatNumber";
import { untaggedSentence } from "@/lib/lens/untagged";
import { ThemeBubble } from "./ThemeBubble";
import { ThemeBuildInfo } from "./ThemeBuildInfo";
import { ThemeCard } from "./ThemeCard";
import { ThemeSummaryBar } from "./ThemeSummaryBar";
import { ThemeNetwork } from "./ThemeNetwork";
import { WeakSignals } from "./WeakSignals";
import { TimeoutError, withTimeout } from "@/lib/withTimeout";

export function ThemesPanel({ projectId, filters, onFilters, coverage: shared }: {
  projectId: number; filters: AnalyticsFilters; onFilters?: (f: AnalyticsFilters) => void;
  /** the single coverage figure shared with the workspace banner (dated mentions with no theme); replaces the panel's own line */
  coverage?: { untagged: number; total: number };
}) {
  const [data, setData] = useState<ThemesResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [slow, setSlow] = useState(false);
  const [reload, setReload] = useState(0);
  const { models, model, setModel, custom, setCustom, chosenModel } = useModelSelect();
  const [open, setOpen] = useState<{ id: string; source: "grid" | "weak" } | null>(null);
  const toggle = (id: string, source: "grid" | "weak") =>
    setOpen((o) => (o && o.id === id && o.source === source ? null : { id, source }));
  // a bubble of the chart opens that theme's card and brings it into view
  const selectTheme = (id: string) => {
    setOpen({ id, source: "grid" });
    requestAnimationFrame(() => {
      const el = document.getElementById(`theme-card-${id}`);
      if (el && typeof el.scrollIntoView === "function") el.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  };

  const [examples, setExamples] = useState<Record<string, ThemeExample[]> | null>(null);

  // Loading never lasts forever: after 15 s say it is slow, after 2 minutes stop and offer "Riprova".
  useEffect(() => {
    let alive = true;
    setData(null); setOpen(null); setLoadError(null); setSlow(false);
    const slowTimer = setTimeout(() => { if (alive) setSlow(true); }, 15_000);
    withTimeout(getThemes(projectId, filters), 120_000)
      .then((d) => { if (alive) setData(d); })
      .catch((e) => { if (alive) setLoadError(e instanceof TimeoutError
        ? "I temi stanno impiegando troppo: il progetto è molto grande o il server è occupato."
        : "Non riesco a caricare i temi."); })
      .finally(() => clearTimeout(slowTimer));
    return () => { alive = false; clearTimeout(slowTimer); };
  }, [projectId, filters, reload]);

  // Esempi caricati DOPO i temi (query più pesante, cache lato server): non rallentano la pagina.
  const ready = !!data && !data.needs_generation;
  useEffect(() => {
    if (!ready) { setExamples(null); return; }
    let cancelled = false;
    setExamples(null);
    getThemeExamples(projectId, filters).then((e) => { if (!cancelled) setExamples(e); }).catch(() => { if (!cancelled) setExamples({}); });
    return () => { cancelled = true; };
  }, [projectId, filters, ready, data?.meta?.generated_at]);

  async function run() {
    setConfirming(false);
    setError(null);
    setBusy(true);
    try {
      await generateThemes(projectId, chosenModel || undefined);
      setData(await getThemes(projectId, filters));
    } catch {
      setError("Generazione non riuscita (LLM non disponibile o nessuna chiave provider).");
    } finally {
      setBusy(false);
    }
  }

  const isUpdate = !!data && !data.needs_generation;
  const selector = (
    <div className="flex flex-col items-end gap-2">
      <div className="flex items-center gap-2">
        <ModelSelect models={models} model={model} onModel={setModel} />
        <Button onClick={() => setConfirming(true)} disabled={busy || confirming} size="sm"
          variant={isUpdate ? "outline" : "default"} aria-expanded={confirming}>
          {busy ? "Genero…" : isUpdate ? "Aggiorna temi" : "Genera temi"}
        </Button>
      </div>
      {confirming && (
        <div role="alertdialog" aria-label="Conferma generazione temi"
          className="flex flex-wrap items-center gap-2 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100">
          <span>Usa il modello AI: ha un costo e richiede circa 1 minuto.{isUpdate ? " I temi attuali verranno sostituiti." : ""}</span>
          <Button size="sm" onClick={run} autoFocus>Conferma</Button>
          <Button size="sm" variant="ghost" onClick={() => setConfirming(false)}>Annulla</Button>
        </div>
      )}
    </div>
  );

  const bar = onFilters && (
    <FiltersBar projectId={projectId} value={filters} onChange={onFilters}
      note="I filtri valgono su temi, conversazioni e rete. La generazione dei temi usa sempre l'intero progetto." />
  );

  if (!data && loadError) {
    return (
      <div className="space-y-4">
        {bar}
        <Card><CardContent className="grid place-items-center gap-3 p-12 text-center" role="alert">
          <p className="text-sm text-destructive">{loadError}</p>
          <Button size="sm" onClick={() => setReload((n) => n + 1)}>Riprova</Button>
        </CardContent></Card>
      </div>
    );
  }
  if (!data) {
    return (
      <div className="space-y-4" aria-busy="true">
        {bar}
        {slow && <p role="status" className="text-sm text-muted-foreground">Sto ancora caricando i temi: con molti dati può richiedere fino a un minuto.</p>}
        <div className="grid gap-4 md:grid-cols-2">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-28 rounded-xl" />)}</div>
      </div>
    );
  }

  if (data.needs_generation) {
    return (
      <div className="space-y-3">
        {bar}
        <ModelCustomInput model={model} custom={custom} onCustom={setCustom} />
        <ModelHelp />
        {error && <p className="text-sm text-destructive">{error}</p>}
        <Card><CardContent className="grid place-items-center gap-3 p-12 text-center">
          <p className="text-sm text-muted-foreground">Nessun tema ancora. Genera la mappa dei temi del progetto.</p>
          {selector}
        </CardContent></Card>
      </div>
    );
  }

  const coverage = data.total > 0 ? Math.round((data.unclassified / data.total) * 100) : 0;
  return (
    <div className="space-y-4">
      {bar}
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="text-xs text-muted-foreground">
          {data.meta?.generated_at && <>Temi generati il {new Date(data.meta.generated_at).toLocaleDateString("it-IT")}{data.meta.model ? ` · ${data.meta.model}` : ""} · </>}
          {shared
            ? untaggedSentence(shared.untagged, shared.total)
            : <>{formatInt(data.classified)} di {formatInt(data.total)} mention classificate · {coverage}% non classificate</>}
        </div>
        {selector}
      </div>
      <ModelCustomInput model={model} custom={custom} onCustom={setCustom} />
      <ModelHelp />
      {error && <p className="text-sm text-destructive">{error}</p>}
      {data.summary && <ThemeSummaryBar summary={data.summary} />}
      {data.meta && <ThemeBuildInfo meta={data.meta} themes={data.themes} />}
      <WeakSignals themes={data.themes} focus={data.meta?.focus ?? "emergent"}
        projectId={projectId} filters={filters}
        openId={open?.source === "weak" ? open.id : null} onToggle={(id) => toggle(id, "weak")} />
      <ThemeBubble themes={data.themes} onSelect={selectTheme} />
      <ThemeNetwork projectId={projectId} filters={filters} />
      <div className="grid gap-4 md:grid-cols-2">
        {[...data.themes].sort((a, b) => Number(a.low_diversity ?? false) - Number(b.low_diversity ?? false)).map((t) => (
          <div key={t.id} id={`theme-card-${t.id}`} className="min-w-0">
            <ThemeCard theme={t} projectId={projectId} filters={filters}
              open={open?.source === "grid" && open.id === t.id} onToggle={() => toggle(t.id, "grid")}
              examples={examples?.[t.id]} examplesLoading={examples === null} />
          </div>
        ))}
      </div>
    </div>
  );
}
