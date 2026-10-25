import { useEffect, useState } from "react";
import { toast } from "sonner";
import { IndexConfigData, getIndexConfig, updateIndexConfig } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Input } from "@/components/ui/input";

const PEAK_OPTIONS: { label: string; value: number }[] = [
  { label: "Bassa", value: 3 },
  { label: "Media", value: 2 },
  { label: "Alta", value: 1.5 },
];

export function IndexSettings({ projectId, onSaved }: { projectId: number; onSaved: () => void }) {
  const [open, setOpen] = useState(false);
  const [config, setConfig] = useState<IndexConfigData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [kwText, setKwText] = useState<Record<number, string>>({});
  useEffect(() => {
    if (!open) return;
    setConfig(null);
    setError(null);
    setKwText({});
    getIndexConfig(projectId).then(setConfig).catch((e) => setError(String(e)));
  }, [projectId, open]);

  if (!open) {
    return (
      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-3 pb-2">
          <CardTitle className="text-base font-medium">Impostazioni indici</CardTitle>
          <Button variant="outline" size="sm" onClick={() => setOpen(true)}>Modifica impostazioni</Button>
        </CardHeader>
        <CardContent className="text-xs text-muted-foreground">
          Pesi, sensibilità picchi e brand tracciati sono caricati solo quando servono.
        </CardContent>
      </Card>
    );
  }

  if (!config) return (
    <Card><CardContent className="space-y-3 p-5">
      {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-8 w-full rounded-md" />)}
    </CardContent></Card>
  );

  function setWeight(k: keyof IndexConfigData["visibility_weights"], v: number) {
    setConfig((c) => c && ({ ...c, visibility_weights: { ...c.visibility_weights, [k]: v } }));
  }
  function onKwChange(i: number, text: string) {
    setKwText((m) => ({ ...m, [i]: text }));
    const kws = text.split(",").map((t) => t.trim()).filter(Boolean);
    setConfig((c) => c && ({ ...c, tracked_brands: (c.tracked_brands ?? []).map((b, j) => (j === i ? { ...b, keywords: kws } : b)) }));
  }
  async function save() {
    if (!config) return; setError(null);
    try {
      const clean = { ...config, tracked_brands: (config.tracked_brands ?? []).filter((b) => b.name.trim() && b.keywords.length > 0) };
      await updateIndexConfig(projectId, clean);
      toast.success("Impostazioni salvate");
      onSaved();
    }
    catch (e) {
      const msg = e instanceof Error && e.message && !e.message.startsWith("updateIndexConfig failed") ? e.message : "controlla pesi e brand tracciati";
      setError(`Salvataggio fallito: ${msg}`);
    }
  }
  const total = Object.values(config.visibility_weights).reduce((a, b) => a + b, 0);

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-3 pb-2">
        <CardTitle className="text-base font-medium">Impostazioni indici</CardTitle>
        <Button variant="ghost" size="sm" onClick={() => setOpen(false)}>Chiudi</Button>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="grid grid-cols-2 gap-2 text-sm">
          {(["reach", "volume", "audience", "amplification"] as const).map((k) => (
            <label key={k} className="flex items-center justify-between gap-2">
              <span className="text-muted-foreground">{k}</span>
              <Input type="number" step="0.05" min="0" max="1" className="h-8 w-20"
                value={config.visibility_weights[k]} onChange={(e) => setWeight(k, Number(e.target.value))} />
            </label>
          ))}
        </div>
        <p className={`text-xs ${Math.abs(total - 1) > 0.01 ? "text-destructive" : "text-muted-foreground"}`}>Somma pesi: {total.toFixed(2)}</p>
        <p className="text-xs text-muted-foreground">
          I pesi definiscono quanto ogni fattore conta nell'Indice di Visibilità: <b>reach</b> (persone raggiunte), <b>volume</b> (n° di mention), <b>audience</b> (follower degli autori), <b>amplification</b> (condivisioni). Più alto il peso, più quel fattore pesa.
        </p>
        <div className="space-y-1">
          <label className="flex items-center justify-between gap-2 text-sm">
            <span className="text-muted-foreground">Impatto influencer</span>
            <span className="text-xs text-muted-foreground">
              Follower {Math.round((config.influencer_weights?.followers ?? 0.6) * 100)}% · Interazioni {Math.round((config.influencer_weights?.interactions ?? 0.4) * 100)}%
            </span>
          </label>
          <input type="range" min={0} max={100} step={5} className="w-full"
            value={Math.round((config.influencer_weights?.followers ?? 0.6) * 100)}
            onChange={(e) => {
              const f = Number(e.target.value) / 100;
              setConfig((c) => c && ({ ...c, influencer_weights: { followers: f, interactions: Math.round((1 - f) * 100) / 100 } }));
            }} />
          <p className="text-xs text-muted-foreground">Sposta verso destra per dare più peso ai <b>follower</b> (reach potenziale), verso sinistra per premiare le <b>interazioni</b> (coinvolgimento reale).</p>
        </div>
        <label className="flex items-center justify-between gap-2 text-sm">
          <span className="text-muted-foreground">Sensibilità picchi</span>
          <select className="h-8 rounded-md border border-input bg-background px-2 text-sm"
            value={config.peak_sensitivity ?? 2}
            onChange={(e) => setConfig((c) => c && ({ ...c, peak_sensitivity: Number(e.target.value) }))}>
            {PEAK_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        </label>
        <p className="text-xs text-muted-foreground">Bassa = solo picchi molto marcati · Alta = più picchi rilevati.</p>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={config.authority_weighting}
            onChange={(e) => setConfig((c) => c && ({ ...c, authority_weighting: e.target.checked }))} />
          Pesa per authority (follower)
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={config.engagement_weighting !== false}
            onChange={(e) => setConfig((c) => c && ({ ...c, engagement_weighting: e.target.checked }))} />
          Pesa per engagement
        </label>
        <p className="text-xs text-muted-foreground">i post senza interazioni pesano meno nell'impatto.</p>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={config.use_engagement_fallback}
            onChange={(e) => setConfig((c) => c && ({ ...c, use_engagement_fallback: e.target.checked }))} />
          Usa engagement se reach manca
        </label>
        {/* Brand tracciati */}
        <div className="space-y-2 border-t border-border pt-3">
          <div className="text-sm font-medium">Brand tracciati</div>
          <p className="text-xs text-muted-foreground">
            I post che citano una keyword (parola intera, maiuscole ignorate) contano per il brand.
            I brand compaiono come filtri nella Dashboard.
          </p>
          {(config.tracked_brands ?? []).map((b, i) => (
            <div key={i} className="flex items-center gap-2">
              <input className="h-8 w-32 rounded-md border border-input bg-background px-2 text-sm" placeholder="Nome"
                value={b.name}
                onChange={(e) => setConfig((c) => c && ({ ...c, tracked_brands: (c.tracked_brands ?? []).map((x, j) => j === i ? { ...x, name: e.target.value } : x) }))} />
              <input className="h-8 flex-1 rounded-md border border-input bg-background px-2 text-sm" placeholder="keyword, separate, da virgola"
                value={kwText[i] ?? b.keywords.join(", ")}
                onChange={(e) => onKwChange(i, e.target.value)} />
              <button type="button" className="text-xs text-muted-foreground hover:text-destructive"
                onClick={() => { setKwText({}); setConfig((c) => c && ({ ...c, tracked_brands: (c.tracked_brands ?? []).filter((_, j) => j !== i) })); }}>
                Rimuovi
              </button>
            </div>
          ))}
          {(config.tracked_brands ?? []).length < 10 && (
            <button type="button" className="text-xs font-medium text-primary hover:underline"
              onClick={() => setConfig((c) => c && ({ ...c, tracked_brands: [...(c.tracked_brands ?? []), { name: "", keywords: [] }] }))}>
              + Aggiungi brand
            </button>
          )}
        </div>
        {error && <p className="text-xs text-destructive">{error}</p>}
        <Button size="sm" onClick={save}>Salva e ricalcola</Button>
      </CardContent>
    </Card>
  );
}
