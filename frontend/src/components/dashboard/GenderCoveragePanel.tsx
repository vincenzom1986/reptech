import type { ReactNode } from "react";
import { AnalyticsAudience } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoHint } from "./InfoHint";
import { RankedBarList } from "./RankedBarList";

const TITLE = "Demografia · Genere";
const HINT =
  "Genere dichiarato degli AUTORI social (dai metadati). Le fonti web/news non sono persone " +
  "e non hanno un genere: la copertura si misura sui soli post di profili social.";

export function GenderCoveragePanel({ data }: { data: AnalyticsAudience["gender_breakdown"] }) {
  const { items, known, eligible, total } = data;

  const shell = (body: ReactNode) => (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-1.5 text-sm font-medium">{TITLE}<InfoHint text={HINT} /></CardTitle>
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
  const webNote = web > 0 ? ` · ${web.toLocaleString("it-IT")} post sono fonti web/news (non persone)` : "";

  if (pct < 15) {
    return shell(
      <p className="text-sm text-muted-foreground">
        Dato insufficiente: solo {pct}% dei {eligible.toLocaleString("it-IT")} post di autori
        social dichiara il genere.{web > 0 ? ` Il resto del dataset (${web.toLocaleString("it-IT")} post) sono fonti web/news, non persone.` : ""}
      </p>,
    );
  }

  const caption = `Copertura: ${pct}% dei ${eligible.toLocaleString("it-IT")} post di autori social${webNote} · "(sconosciuto)" escluso`;
  return <RankedBarList title={TITLE} hint={HINT} items={items} caption={caption} />;
}
