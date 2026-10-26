import { Button } from "@/components/ui/button";
import { LensCard } from "../LensCard";
import type { SectionCtx } from "../ctx";

const WILL_SHOW = [
  "Sessioni e utenti del periodo, con la variazione sul periodo precedente",
  "Canali di acquisizione (ricerca, diretto, social, e-mail, referral)",
  "Pagine più viste e pagine di ingresso",
  "Andamento giornaliero del traffico",
];

/** Web analytics > traffic of the site. No numbers are shown until GA4/Adobe is connected or an export is imported. */
export function TrafficoSection({ go }: SectionCtx) {
  return (
    <div className="space-y-4">
      <LensCard title="Traffico del sito">
        <p className="text-sm font-semibold">Il traffico del sito non è ancora collegato.</p>
        <p className="mt-2 text-sm text-muted-foreground">
          Il collegamento a Google Analytics 4 e Adobe Analytics arriverà presto. Intanto puoi preparare un export giornaliero con data, sessioni e utenti (e, se c'è, canale e pagina). Senza dati questa pagina resta vuota.
        </p>
        <Button className="mt-3" variant="outline" size="sm" onClick={() => go("collegamenti")}>Vai a Collegamenti</Button>
      </LensCard>
      <LensCard title="Cosa mostrerà">
        <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">
          {WILL_SHOW.map((t) => <li key={t}>{t}</li>)}
        </ul>
      </LensCard>
    </div>
  );
}
