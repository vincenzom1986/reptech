import type { ReactNode } from "react";
import { AnalyticsAudience } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoHint } from "./InfoHint";
import { RankedBarList } from "./RankedBarList";
import { formatInt } from "@/lib/formatNumber";

const TITLE = "Demografia · Genere";
const LENS_TITLE = "Genere";
const HINT =
  "Genere dichiarato degli AUTORI social (dai metadati). Le fonti web/news non sono persone " +
  "e non hanno un genere: la copertura si misura sui soli post di profili social.";

/** variant "lens" (Conversazioni → Promoter e detractor → Chi parla): niente Card, titolo h3, parola "mention". */
export function GenderCoveragePanel({ data, variant = "card" }: { data: AnalyticsAudience["gender_breakdown"]; variant?: "card" | "lens" }) {
  const { items, known, eligible, total } = data;
  const lens = variant === "lens";
  const unit = lens ? "mention" : "post";
  const title = lens ? LENS_TITLE : TITLE;

  const shell = (body: ReactNode) => lens ? (
    <div className="min-w-0">
      <h3 className="mb-2 text-sm font-semibold text-foreground">{title}</h3>
      {body}
    </div>
  ) : (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-1.5">{title}<InfoHint text={HINT} /></CardTitle>
      </CardHeader>
      <CardContent>{body}</CardContent>
    </Card>
  );

  if (eligible === 0) {
    return shell(
      <p className="text-sm text-muted-foreground">
        Nessun autore social nel periodo. Il genere vale solo per i profili social (persone);
        qui le fonti sono web/news, che non hanno un genere.
      </p>,
    );
  }

  const pct = Math.round((known / eligible) * 100);
  const web = total - eligible;
  const webNote = web > 0 ? ` · ${formatInt(web)} ${unit} sono fonti web/news (non persone)` : "";

  if (pct < 15) {
    return shell(lens ? (
      <p className="text-sm text-muted-foreground">
        Genere presente solo per il {pct}% delle {formatInt(eligible)} mention di autori social: non abbastanza per una stima.
        {web > 0 ? ` Le altre ${formatInt(web)} mention sono fonti web/news, non persone.` : ""}
      </p>
    ) : (
      <p className="text-sm text-muted-foreground">
        Dato insufficiente: solo {pct}% dei {formatInt(eligible)} post di autori
        social dichiara il genere.{web > 0 ? ` Il resto del dataset (${formatInt(web)} post) sono fonti web/news, non persone.` : ""}
      </p>
    ));
  }

  const caption = lens
    ? `Copertura: ${pct}% delle ${formatInt(eligible)} mention di autori social${webNote} · "(sconosciuto)" escluso`
    : `Copertura: ${pct}% dei ${formatInt(eligible)} post di autori social${webNote} · "(sconosciuto)" escluso`;
  return <RankedBarList title={title} hint={HINT} items={items} caption={caption} variant={variant} />;
}
