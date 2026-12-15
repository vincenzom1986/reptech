import { useState } from "react";
import type { RdiSyntheticParams } from "@/api";
import { Button, Card, CardContent, CardHeader, InlineMessage, NativeSelect, TextInput, typography } from "@/design-system";

export const SYNTHETIC_DEFAULTS: RdiSyntheticParams = {
  formato: "A", n_train: 300, n_test: 600, seed: 7, negativo: 45, positivo: 25, neutro: 30, fuori_tema: 0.1, ironia: null, coerente: true,
};
const FORMATS: { value: RdiSyntheticParams["formato"]; label: string }[] = [
  { value: "A", label: "A · CSV «;»" }, { value: "B", label: "B · Excel" }, { value: "C", label: "C · CSV «,» + JSON" },
];

/** Controlli dei parametri: restituisce l'errore da mostrare, o null se si può generare. */
export function syntheticError(p: RdiSyntheticParams): string | null {
  const int = (v: number, lo: number, hi: number) => Number.isInteger(v) && v >= lo && v <= hi;
  if (!int(p.n_train, 20, 5000) || !int(p.n_test, 20, 5000)) return "Training e test: da 20 a 5000 post.";
  if (!int(p.seed, 0, 2147483647)) return "Il seme è un numero intero non negativo.";
  if ([p.negativo, p.positivo, p.neutro].some((v) => !(v >= 0 && v <= 100)) || p.negativo + p.positivo + p.neutro <= 0)
    return "Il mix del sentiment va da 0 a 100 e non può essere tutto a zero.";
  if (!(p.fuori_tema >= 0 && p.fuori_tema <= 0.9)) return "I post fuori tema vanno da 0% a 90%.";
  if (p.ironia !== null && !(p.ironia >= 0 && p.ironia <= 1)) return "L'ironia va da 0% a 100%.";
  return null;
}

function NumberField({ id, label, value, onChange, suffix, min, max }: {
  id: string; label: string; value: number; onChange: (v: number) => void; suffix?: string; min: number; max: number;
}) {
  return (
    <label htmlFor={id} className="space-y-1">
      <span className={typography.label}>{label}</span>
      <div className="flex items-center gap-1">
        <TextInput id={id} type="number" inputMode="numeric" min={min} max={max} className="w-full" value={Number.isFinite(value) ? String(value) : ""}
          onChange={(e) => onChange(e.target.value === "" ? Number.NaN : Number(e.target.value))} />
        {suffix && <span className={typography.caption}>{suffix}</span>}
      </div>
    </label>
  );
}

const pct = (v: number) => Math.round(v * 100);

/** Generatore di dati sintetici: training, test, tassonomia e golden con parametri; «Genera e carica» li mette nel giro. */
export function SyntheticCard({ busy, onGenerate, onRehearsal }: {
  busy: boolean; onGenerate: (p: RdiSyntheticParams) => void; onRehearsal: () => void;
}) {
  const [p, setP] = useState<RdiSyntheticParams>(SYNTHETIC_DEFAULTS);
  const set = (patch: Partial<RdiSyntheticParams>) => setP((x) => ({ ...x, ...patch }));
  const error = syntheticError(p);
  return (
    <Card>
      <CardHeader title="Genera dati sintetici"
        description="Training, test, tassonomia e golden costruiti con regole fisse (nessun modello linguistico, nessun costo). Servono a provare il percorso, non a misurare la qualità dei modelli." />
      <CardContent className="space-y-4 py-4">
        <div className="grid gap-6 md:grid-cols-2">
          <div className="space-y-3">
            <label htmlFor="syn-formato" className="block space-y-1">
              <span className={typography.label}>Formato dei file</span>
              <NativeSelect id="syn-formato" value={p.formato} onChange={(e) => set({ formato: e.target.value as RdiSyntheticParams["formato"] })}>
                {FORMATS.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
              </NativeSelect>
            </label>
            <div className="grid grid-cols-2 gap-2">
              <NumberField id="syn-train" label="Post di training" value={p.n_train} min={20} max={5000} onChange={(v) => set({ n_train: v })} />
              <NumberField id="syn-test" label="Post di test" value={p.n_test} min={20} max={5000} onChange={(v) => set({ n_test: v })} />
            </div>
            <div className="flex items-end gap-2">
              <NumberField id="syn-seed" label="Seme (stesso seme = stessi dati)" value={p.seed} min={0} max={2147483647} onChange={(v) => set({ seed: v })} />
              <Button size="sm" variant="outline" onClick={() => set({ seed: Math.floor(Math.random() * 1_000_000) })}>Nuovo seme</Button>
            </div>
          </div>
          <div className="space-y-3">
            <fieldset className="space-y-1">
              <legend className={typography.label}>Mix del sentiment (pesi)</legend>
              <div className="grid grid-cols-3 gap-2">
                <NumberField id="syn-neg" label="Negativo" value={p.negativo} min={0} max={100} onChange={(v) => set({ negativo: v })} />
                <NumberField id="syn-pos" label="Positivo" value={p.positivo} min={0} max={100} onChange={(v) => set({ positivo: v })} />
                <NumberField id="syn-neu" label="Neutro" value={p.neutro} min={0} max={100} onChange={(v) => set({ neutro: v })} />
              </div>
            </fieldset>
            <div className="grid grid-cols-2 gap-2">
              <NumberField id="syn-off" label="Fuori tema" suffix="%" value={pct(p.fuori_tema)} min={0} max={90}
                onChange={(v) => set({ fuori_tema: v / 100 })} />
              <NumberField id="syn-irony" label="Ironia fra i negativi" suffix="%" value={p.ironia === null ? Number.NaN : pct(p.ironia)} min={0} max={100}
                onChange={(v) => set({ ironia: Number.isNaN(v) ? null : v / 100 })} />
            </div>
            <p className={typography.caption}>Ironia vuota: come nei kit A, B e C (circa una frase negativa su cinque).</p>
            <div className="flex items-center gap-2">
              <input id="syn-coerente" type="checkbox" className="h-4 w-4 accent-[hsl(var(--primary))]" checked={p.coerente}
                aria-describedby="syn-coerente-help" onChange={(e) => set({ coerente: e.target.checked })} />
              <label htmlFor="syn-coerente" className="text-sm font-medium">Tono coerente con il tema</label>
            </div>
            <p id="syn-coerente-help" className={`ml-6 ${typography.caption}`}>
              Evita frasi come «Ottima esperienza con un sms di phishing» e corregge le preposizioni. Senza spunta: generatore dei kit originali.
            </p>
          </div>
        </div>
        {error && <InlineMessage tone="error">{error}</InlineMessage>}
        <div className="flex flex-wrap gap-2">
          <Button size="sm" disabled={busy || !!error} onClick={() => onGenerate(p)}>Genera e carica</Button>
          <Button size="sm" variant="outline" disabled={busy} onClick={() => setP(SYNTHETIC_DEFAULTS)}>Valori dei kit</Button>
          <Button size="sm" variant="ghost" disabled={busy} onClick={onRehearsal}>Prova generale (A, B, C e Foundry spento)</Button>
        </div>
      </CardContent>
    </Card>
  );
}
