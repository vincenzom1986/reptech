import { LensCard } from "../LensCard";
import type { SectionCtx } from "../ctx";

const WILL_SHOW = [
  "Sessioni e utenti nel periodo, con la variazione rispetto al periodo precedente",
  "Canali di acquisizione (ricerca, diretto, social, e-mail, referral)",
  "Pagine più viste e pagine di ingresso",
  "Andamento giornaliero del traffico",
];

/** Web analytics > traffic of the site. No numbers are shown until GA4/Adobe is connected or an export is imported. */
export function TrafficoSection(_ctx: SectionCtx) {
  return (
    <div className="space-y-4">
      <LensCard title="Traffico del sito">
        <p className="text-sm font-semibold">I dati di web analytics del sito non sono ancora collegati.</p>
        <p className="mt-2 text-sm text-muted-foreground">
          Servono le sessioni del sito: collegando GA4 o Adobe Analytics, oppure importando un export giornaliero (data, sessioni, utenti e, se disponibile, canale di acquisizione e pagina).
          Finché non arrivano, questa pagina non mostra numeri o grafici.
        </p>
      </LensCard>
      <LensCard title="Cosa vedrai qui">
        <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">
          {WILL_SHOW.map((t) => <li key={t}>{t}</li>)}
        </ul>
      </LensCard>
    </div>
  );
}
