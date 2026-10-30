import { useState, type ReactNode } from "react";
import { BrandwatchTokenSection } from "@/components/settings/BrandwatchTokenSection";
import { BrandwatchUploadTab } from "@/components/BrandwatchUploadTab";
import { BwSyncCard } from "@/components/BwSyncCard";

function Step({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return (
    <section className="space-y-2" aria-label={`${n} ${title}`}>
      <h4 className="flex items-center gap-2 text-sm font-semibold">
        <span className="flex h-5 w-5 items-center justify-center rounded-full bg-primary text-[11px] text-primary-foreground">{n}</span>
        {title}
      </h4>
      {children}
    </section>
  );
}

/** Brandwatch management: save access, download data, automatic sync. */
export function BrandwatchManager({ projectId }: { projectId: number }) {
  // bumping the version remounts steps 2 and 3 so they re-read the token / sync state
  const [version, setVersion] = useState(0);
  const refresh = () => setVersion((v) => v + 1);
  return (
    <div className="space-y-6">
      <Step n={1} title="Accesso"><BrandwatchTokenSection onChanged={refresh} /></Step>
      <Step n={2} title="Scarica dati"><BrandwatchUploadTab key={version} projectId={projectId} noTokenHint="Salva prima l'accesso al passo 1 (Accesso) qui sopra." onChanged={refresh} /></Step>
      <Step n={3} title="Sincronizzazione automatica"><BwSyncCard key={version} projectId={projectId} emptyHint="Si attiva dopo il primo scarico (passo 2)." /></Step>
    </div>
  );
}
