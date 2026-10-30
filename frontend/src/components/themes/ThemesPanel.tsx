import { useEffect, useRef, useState } from "react";
import { AnalyticsFilters, ThemeExample, ThemesResult, generateThemes, getThemeExamples, getThemes, getThemesStatus } from "@/api";
import { Button } from "@/components/ui/button";
import { AiAction, AiOnly } from "@/components/ai/AiAction";
import { aiActionState, aiErrorText, useAiStatus } from "@/lib/aiStatus";
import { createThemeSaveController, type SavePhase } from "@/lib/themeSaveController";
import { ThemeEditor } from "./ThemeEditor";
import { ThemesEditButton, ThemesEmptyView, ThemesMetaLine, ThemesRebuildingView } from "./ThemesParts";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ModelCustomInput, ModelHelp, ModelSelect, useModelSelect } from "@/components/ai/ModelSelect";
import { FiltersBar } from "@/components/dashboard/Filters";
import { formatInt } from "@/lib/formatNumber";
import { untaggedSentence } from "@/lib/lens/untagged";
import { ThemeBuildInfo } from "./ThemeBuildInfo";
import { ThemeCard } from "./ThemeCard";
import { ThemeSummaryBar } from "./ThemeSummaryBar";
import { WeakSignals } from "./WeakSignals";
import { TimeoutError, withTimeout } from "@/lib/withTimeout";

export function ThemesPanel({ projectId, filters, onFilters, coverage: shared, onThemesChanged }: {
  projectId: number; filters: AnalyticsFilters; onFilters?: (f: AnalyticsFilters) => void;
  /** the single coverage figure shared with the workspace banner (dated mentions with no theme); replaces the panel's own line */
  coverage?: { untagged: number; total: number };
  /** called after the themes were saved by hand and applied (the workspace reloads its rows so the «senza tema» banner updates) */
  onThemesChanged?: () => void;
}) {
  const { status: aiStatus } = useAiStatus();
  const [editing, setEditing] = useState(false);
  // set when the editor closes: «Modifica a mano» takes the focus back when it shows up again
  const refocusEdit = useRef(false);
  const [discoverOnOpen, setDiscoverOnOpen] = useState(false);
  const [waitPhase, setWaitPhase] = useState<SavePhase>({ kind: "idle" });
  const waitCtl = useRef<ReturnType<typeof createThemeSaveController> | null>(null);
  const [data, setData] = useState<ThemesResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [slow, setSlow] = useState(false);
  const [reload, setReload] = useState(0);
  const { models, model, setModel, custom, setCustom, chosenModel } = useModelSelect();
  const [open, setOpen] = useState<{ id: string; source: "grid" | "weak" } | null>(null);
  const toggle = (id: string, source: "grid" | "weak") =>
    setOpen((o) => (o && o.id === id && o.source === source ? null : { id, source }));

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

  // the reloaded themes are on screen (their «Modifica a mano» already took the focus back): stop moving the focus
  // (only on new data: closing the editor re-renders with the old data first, then the reload clears it and fetches again)
  useEffect(() => { if (data) refocusEdit.current = false; }, [data]);

  // Esempi caricati DOPO i temi (query più pesante, cache lato server): non rallentano la pagina.
  const ready = !!data && !data.needs_generation;
  useEffect(() => {
    if (!ready) { setExamples(null); return; }
    let cancelled = false;
    setExamples(null);
    getThemeExamples(projectId, filters).then((e) => { if (!cancelled) setExamples(e); }).catch(() => { if (!cancelled) setExamples({}); });
    return () => { cancelled = true; };
  }, [projectId, filters, ready, data?.meta?.generated_at]);

  // The server answered with the quick "rebuilding" reply: wait (poll every 2 s, 10 min at most) for the store, then reload.
  const rebuilding = !!data?.rebuilding;
  useEffect(() => {
    if (!rebuilding) { waitCtl.current = null; return; }
    const c = createThemeSaveController({
      save: () => Promise.resolve(),
      status: () => getThemesStatus(projectId),
      sleep: (ms) => new Promise((r) => setTimeout(r, ms)),
      onChange: setWaitPhase,
      onSaved: () => setReload((n) => n + 1),
    });
    waitCtl.current = c;
    void c.save();
    return () => c.cancel();
  }, [rebuilding, projectId]);

  function afterManualSave() {
    refocusEdit.current = true;
    setEditing(false); setDiscoverOnOpen(false);
    setData(null);   // never show the stale map: the reload brings the rebuilding status or the new map
    setReload((n) => n + 1);
    onThemesChanged?.();
  }

  async function run() {
    setError(null);
    setBusy(true);
    try {
      await generateThemes(projectId, chosenModel || undefined);
      setData(await getThemes(projectId, filters));
    } catch (e) {
      setError(aiErrorText(e, "Generazione non riuscita (AI non disponibile o nessuna chiave)."));
    } finally {
      setBusy(false);
    }
  }

  const isUpdate = !!data && !data.needs_generation;
  const selector = (
    <div className="flex flex-col items-end gap-2">
      <div className="flex items-center gap-2">
        <AiOnly><ModelSelect models={models} model={model} onModel={setModel} label="Modello per i temi" /></AiOnly>
        <AiAction feature="themes" projectId={projectId} params={{}} model={chosenModel || undefined} onRun={run} disabled={busy} size="sm"
          note={`Ha un costo e richiede circa 1 minuto.${isUpdate ? " I temi attuali verranno sostituiti." : ""}`}
          variant={isUpdate ? "outline" : "default"} label={busy ? "Genero…" : isUpdate ? "Aggiorna temi" : "Genera temi"} />
      </div>
    </div>
  );

  const bar = onFilters && (
    <FiltersBar projectId={projectId} value={filters} onChange={onFilters}
      note="I filtri valgono su temi e conversazioni. La generazione dei temi usa sempre l'intero progetto." />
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
        {slow && <p role="status" className="text-sm text-muted-foreground">Sto ancora caricando i temi: con molti dati serve fino a un minuto.</p>}
        <div className="grid gap-4 md:grid-cols-2">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-28 rounded-xl" />)}</div>
      </div>
    );
  }

  if (editing) {
    return (
      <div className="space-y-3">
        {bar}
        <ThemeEditor projectId={projectId} initial={data.needs_generation ? null : data.themes}
          autoDiscover={discoverOnOpen}
          onSaved={afterManualSave} onCancel={() => { refocusEdit.current = true; setEditing(false); setDiscoverOnOpen(false); setReload((n) => n + 1); }} />
      </div>
    );
  }

  if (data.rebuilding) {
    return (
      <div className="space-y-3">
        {bar}
        <Card><CardContent className="p-0">
          <ThemesRebuildingView phase={waitPhase.kind === "timeout" ? "timeout" : "applying"}
            onRetry={() => { void waitCtl.current?.retry(); }} />
        </CardContent></Card>
      </div>
    );
  }

  if (data.needs_generation) {
    return (
      <div className="space-y-3">
        {bar}
        <AiOnly><ModelCustomInput model={model} custom={custom} onCustom={setCustom} /><ModelHelp /></AiOnly>
        {error && <p className="text-sm text-destructive">{error}</p>}
        <Card><CardContent className="p-0">
          <ThemesEmptyView aiState={aiActionState(aiStatus)} onManual={() => { setDiscoverOnOpen(false); setEditing(true); }}
            onDiscover={() => { setDiscoverOnOpen(true); setEditing(true); }}
            aiSlot={<AiAction feature="themes" projectId={projectId} params={{}} model={chosenModel || undefined} onRun={run} disabled={busy} size="sm" hint={false}
              note="Ha un costo e richiede circa 1 minuto." variant="outline" label={busy ? "Genero…" : "Genera con l'AI"} />} />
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
          {data.meta && <ThemesMetaLine meta={data.meta} />}
          {shared
            ? untaggedSentence(shared.untagged, shared.total)
            : <>{formatInt(data.classified)} di {formatInt(data.total)} mention classificate · {coverage}% non classificate</>}
        </div>
        <div className="flex flex-wrap items-start gap-2">
          <ThemesEditButton takeFocus={refocusEdit} onClick={() => { setDiscoverOnOpen(false); setEditing(true); }} />
          {selector}
        </div>
      </div>
      <AiOnly><ModelCustomInput model={model} custom={custom} onCustom={setCustom} /><ModelHelp /></AiOnly>
      {error && <p className="text-sm text-destructive">{error}</p>}
      {data.summary && <ThemeSummaryBar summary={data.summary} />}
      {data.meta && <ThemeBuildInfo meta={data.meta} themes={data.themes} />}
      <WeakSignals themes={data.themes} focus={data.meta?.focus ?? "emergent"}
        projectId={projectId} filters={filters}
        openId={open?.source === "weak" ? open.id : null} onToggle={(id) => toggle(id, "weak")} />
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
