import { useEffect, useState } from "react";
import { AnalyticsFilters, ThemesResult, generateThemes, getThemes } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ModelCustomInput, ModelHelp, ModelSelect, useModelSelect } from "@/components/ai/ModelSelect";
import { ThemeBubble } from "./ThemeBubble";
import { ThemeCard } from "./ThemeCard";
import { ThemeNetwork } from "./ThemeNetwork";
import { WeakSignals } from "./WeakSignals";

export function ThemesPanel({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const [data, setData] = useState<ThemesResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { models, model, setModel, custom, setCustom, chosenModel } = useModelSelect();
  const [open, setOpen] = useState<{ id: string; source: "grid" | "weak" } | null>(null);
  const toggle = (id: string, source: "grid" | "weak") =>
    setOpen((o) => (o && o.id === id && o.source === source ? null : { id, source }));

  useEffect(() => { setData(null); setOpen(null); getThemes(projectId, filters).then(setData).catch(() => setData(null)); }, [projectId, filters]);

  async function run() {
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

  const selector = (
    <div className="flex items-center gap-2">
      <ModelSelect models={models} model={model} onModel={setModel} />
      <Button onClick={run} disabled={busy} size="sm">{busy ? "Genero…" : data && !data.needs_generation ? "Aggiorna temi" : "Genera temi"}</Button>
    </div>
  );

  if (!data) return <div className="grid gap-4 md:grid-cols-2">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-28 rounded-xl" />)}</div>;

  if (data.needs_generation) {
    return (
      <div className="space-y-3">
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
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-xs text-muted-foreground">
          {data.meta?.generated_at && <>Temi generati il {new Date(data.meta.generated_at).toLocaleDateString("it-IT")}{data.meta.model ? ` · ${data.meta.model}` : ""} · </>}
          {data.classified} di {data.total} menzioni classificate · {coverage}% non classificate
        </div>
        {selector}
      </div>
      <ModelCustomInput model={model} custom={custom} onCustom={setCustom} />
      <ModelHelp />
      {error && <p className="text-sm text-destructive">{error}</p>}
      <WeakSignals themes={data.themes} focus={data.meta?.focus ?? "emergent"}
        projectId={projectId} filters={filters}
        openId={open?.source === "weak" ? open.id : null} onToggle={(id) => toggle(id, "weak")} />
      <ThemeBubble themes={data.themes} />
      <ThemeNetwork projectId={projectId} filters={filters} />
      <div className="grid gap-4 md:grid-cols-2">
        {[...data.themes].sort((a, b) => Number(a.low_diversity ?? false) - Number(b.low_diversity ?? false)).map((t) => (
          <ThemeCard key={t.id} theme={t} projectId={projectId} filters={filters}
            open={open?.source === "grid" && open.id === t.id} onToggle={() => toggle(t.id, "grid")} />
        ))}
      </div>
    </div>
  );
}
