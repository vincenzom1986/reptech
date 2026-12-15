import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { getHelp, HelpSection } from "@/api";
import { Button } from "@/components/ui/button";
import { parseHelpBody } from "@/lib/helpText";

/** Help online della sezione corrente (RNF-ACC-OBB-003): pannello laterale modale, accessibile da
 *  tastiera (Esc chiude, il focus va al pulsante di chiusura e torna al pulsante "Aiuto"). */
export function HelpPanel({ section, onClose, onConfigure }: {
  section: string; onClose: () => void; onConfigure?: () => void;
}) {
  const [data, setData] = useState<HelpSection | null>(null);
  const [error, setError] = useState<string | null>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let alive = true;
    setData(null); setError(null);
    getHelp(section).then((d) => alive && setData(d)).catch((e) => alive && setError(String(e.message ?? e)));
    return () => { alive = false; };
  }, [section]);

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); onClose(); return; }
      if (e.key !== "Tab" || !panelRef.current) return;
      // il focus resta dentro il pannello finché è aperto
      const items = panelRef.current.querySelectorAll<HTMLElement>("button, a[href], [tabindex]:not([tabindex='-1'])");
      if (!items.length) return;
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); opener?.focus?.(); };
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="absolute inset-0 bg-black/30" onClick={onClose} aria-hidden="true" />
      <div ref={panelRef} role="dialog" aria-modal="true" aria-labelledby="help-title"
        className="relative flex h-full w-full max-w-md flex-col border-l border-border bg-background shadow-xl">
        <div className="flex items-center gap-2 border-b border-border px-5 py-3">
          <h2 id="help-title" className="text-base font-semibold">Aiuto{data ? ` — ${data.label}` : ""}</h2>
          <Button ref={closeRef} variant="ghost" size="sm" className="ml-auto" onClick={onClose} aria-label="Chiudi l'aiuto">
            <X className="h-4 w-4" />
          </Button>
        </div>
        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4 text-sm" tabIndex={0} aria-label="Testo dell'aiuto">
          {error && <p className="text-destructive">Aiuto non disponibile: {error}</p>}
          {!data && !error && <p className="text-muted-foreground">Caricamento…</p>}
          {data && data.entries.length === 0 && <p className="text-muted-foreground">Nessun testo di aiuto per questa sezione.</p>}
          {data?.entries.map((e) => (
            <section key={e.audience} aria-labelledby={`help-${e.audience}`}>
              <h3 id={`help-${e.audience}`} className="font-medium">{e.title}</h3>
              {e.audience !== "tutti" && <p className="text-xs text-muted-foreground">Per: {e.audience_label}</p>}
              <div className="mt-2 space-y-2 leading-relaxed">
                {parseHelpBody(e.body).map((b, i) => b.kind === "p"
                  ? <p key={i}>{b.text}</p>
                  : <ul key={i} className="list-disc space-y-1 pl-5">{b.items.map((it, j) => <li key={j}>{it}</li>)}</ul>)}
              </div>
            </section>
          ))}
        </div>
        {data?.editable && onConfigure && (
          <div className="border-t border-border px-5 py-3 text-xs text-muted-foreground">
            Sei Supervisor: puoi modificare questi testi in{" "}
            <button type="button" className="text-primary underline underline-offset-2" onClick={onConfigure}>Amministrazione → Help online</button>.
          </div>
        )}
      </div>
    </div>
  );
}
