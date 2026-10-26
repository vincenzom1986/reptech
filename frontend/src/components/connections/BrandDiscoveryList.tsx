import type { DiscoveredBrands } from "@/api";
import { Button } from "@/components/ui/button";
import { formatInt } from "@/lib/formatNumber";

/** Proposals of «Suggerisci dai dati» (no AI): ticked list + «Aggiungi». Props only, rendered statically in the tests. */
export function BrandDiscoveryList({ result, picked, onToggle, onAdd, onClose }: {
  result: DiscoveredBrands; picked: Set<number>;
  onToggle: (i: number, on: boolean) => void; onAdd: () => void; onClose: () => void;
}) {
  const head = result.exact
    ? "Calcolato dai dati, senza AI"
    : `Calcolato dai dati, senza AI · campione di ${formatInt(result.sample)} mention`;
  return (
    <div className="space-y-2" aria-label="Brand trovati nei dati" role="group">
      <p className="text-xs text-muted-foreground">{head}</p>
      {result.brands.length === 0 ? (
        <p className="text-sm text-muted-foreground">Nessun brand ricorrente trovato nei dati.</p>
      ) : (
        <>
          {result.brands.map((b, i) => (
            <label key={`${b.name}-${i}`} className="flex items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1" checked={picked.has(i)} aria-label={`Scegli il brand ${b.name}`}
                onChange={(e) => onToggle(i, e.target.checked)} />
              <span>
                <span className="font-medium">{b.name}</span> · {b.keywords.join(", ")}
                <span className="block text-xs text-muted-foreground">
                  {formatInt(b.mentions)} mention{result.exact ? "" : " del campione"} · {formatInt(b.channels)} {b.channels === 1 ? "canale" : "canali"}
                </span>
              </span>
            </label>
          ))}
          <div className="flex flex-wrap items-center gap-2">
            <Button type="button" size="sm" disabled={picked.size === 0} onClick={onAdd}>Aggiungi</Button>
            <Button type="button" size="sm" variant="ghost" onClick={onClose}>Chiudi le proposte</Button>
            <span className="text-xs text-muted-foreground">Non salva: dopo premi «Salva».</span>
          </div>
        </>
      )}
    </div>
  );
}
