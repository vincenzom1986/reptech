import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { entryScript, isOutdated } from "@/lib/appVersion";

const EVERY_MS = 60_000;

/** Dopo un rilascio chi ha la pagina aperta continua a usare quella vecchia: lo si avvisa, senza ricaricare da soli
 * (potrebbe avere una modifica non salvata). */
export function NewVersionBanner() {
  const [outdated, setOutdated] = useState(false);
  useEffect(() => {
    const current = entryScript(document.documentElement.outerHTML);
    if (!current || outdated) return;
    const check = () => {
      if (document.visibilityState === "hidden") return;
      fetch("/index.html", { cache: "no-store" })
        .then((r) => (r.ok ? r.text() : "")).then((html) => { if (isOutdated(current, entryScript(html))) setOutdated(true); })
        .catch(() => undefined);
    };
    const timer = window.setInterval(check, EVERY_MS);
    document.addEventListener("visibilitychange", check);
    return () => { window.clearInterval(timer); document.removeEventListener("visibilitychange", check); };
  }, [outdated]);
  if (!outdated) return null;
  return (
    <div role="status" className="fixed inset-x-0 bottom-4 z-50 mx-auto flex w-fit max-w-[calc(100vw-2rem)] items-center gap-4 rounded-md border bg-background px-4 py-3 text-sm shadow-lg">
      <span>C'è una versione nuova di RepTech. Ricarica la pagina per usarla.</span>
      <Button size="sm" onClick={() => window.location.reload()}>Ricarica</Button>
    </div>
  );
}
