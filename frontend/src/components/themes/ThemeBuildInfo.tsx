import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { Theme, ThemesMeta } from "@/api";
import { ASSIGNMENT_RULE, droppedText } from "@/lib/themeExplain";
import { formatInt } from "@/lib/formatNumber";
import { formatDay } from "@/lib/dateIt";
import { warningText } from "@/lib/themeEditor";

/** The body of the «Come sono stati costruiti i temi» list (exported so it can be tested open). */
export function ThemeBuildDetails({ meta, themes }: { meta: ThemesMeta; themes: Theme[] }) {
  const nameOf = (id: string) => themes.find((t) => t.id === id)?.name ?? id;
  const dropped = meta.generic_keywords_dropped ?? [];
  const manual = meta.source === "manual";
  const warnings = meta.warnings ?? [];
  return (
    <ul className="mt-3 space-y-2 text-xs text-muted-foreground">
      <li>
        <span className="font-medium text-foreground">Generazione.</span>{" "}
        {manual
          ? `Temi e parole chiave scelti a mano${meta.edited_from ? ", partendo dalla mappa precedente" : ""}.`
          : <>
              Un modello AI{meta.model ? ` (${meta.model})` : ""} ha letto un campione di{" "}
              {meta.sample_size ? `${formatInt(meta.sample_size)} mention` : "mention"} del progetto
              {meta.generated_at ? ` il ${formatDay(meta.generated_at.slice(0, 10))}` : ""}{" "}
              e ha proposto {meta.count} temi, ognuno con le sue parole chiave. Il campione non cambia con i filtri.
            </>}
      </li>
      <li><span className="font-medium text-foreground">Assegnazione.</span> {ASSIGNMENT_RULE}</li>
      {manual ? (
        <li>
          <span className="font-medium text-foreground">Avvertenze.</span>{" "}
          {warnings.length === 0 ? "Nessuna." : "Parole da controllare, tenute così come le hai scritte:"}
          {warnings.length > 0 && (
            <ul className="mt-1 list-disc space-y-0.5 pl-5">
              {warnings.map((w, i) => <li key={`${w.theme_id}-${w.keyword}-${i}`}>{warningText(w.code, w)} ({nameOf(w.theme_id)})</li>)}
            </ul>
          )}
        </li>
      ) : (
        <li>
          <span className="font-medium text-foreground">Parole chiave scartate.</span>{" "}
          {dropped.length === 0
            ? "Nessuna (oppure temi generati prima che questa informazione venisse registrata)."
            : "Per evitare temi onnicomprensivi sono state tolte:"}
          {dropped.length > 0 && (
            <ul className="mt-1 list-disc space-y-0.5 pl-5">
              {dropped.map((d, i) => <li key={`${d.theme}-${d.keyword}-${i}`}>{droppedText(d, nameOf)}</li>)}
            </ul>
          )}
        </li>
      )}
    </ul>
  );
}

export function ThemeBuildInfo({ meta, themes }: { meta: ThemesMeta; themes: Theme[] }) {
  const [open, setOpen] = useState(false);
  return (
    <section aria-label="Come sono stati costruiti i temi" className="rounded-lg border border-border bg-card px-4 py-3 text-sm">
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open}
        className="flex items-center gap-1.5 text-xs font-medium text-[hsl(var(--primary-2))] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
        <ChevronDown className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden="true" />
        Come sono stati costruiti i temi
      </button>
      {open && <ThemeBuildDetails meta={meta} themes={themes} />}
    </section>
  );
}
