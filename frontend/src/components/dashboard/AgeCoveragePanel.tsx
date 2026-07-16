import type { ReactNode } from "react";
import { AnalyticsAudience } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoHint } from "./InfoHint";
import { RankedBarList } from "./RankedBarList";

const TITLE = "Fascia d'età · stima di cluster";

/**
 * Pannello età: la copertura è misurata sui post di AUTORI SOCIAL (persone), non
 * sull'intero dataset. Un dataset di web/news può avere 77k righe ma pochissime
 * persone: misurare l'età sul totale la farebbe sembrare quasi assente (3%) quando
 * in realtà copre ~la totalità dei profili social. Qui il denominatore è `eligible`
 * (canali social) e la copy spiega che le fonti web/news non sono persone.
 */
export function AgeCoveragePanel({ data }: { data: AnalyticsAudience["age_breakdown"] }) {
  const { items, known, eligible, total, avg_confidence, llm_count } = data;
  const confNote = avg_confidence != null ? ` · confidenza media ${Math.round(avg_confidence * 100)}%` : "";
  const aiNote = llm_count > 0 ? ` · ${llm_count.toLocaleString("it-IT")} stimati con AI` : "";
  const hint =
    `Fascia d'età stimata degli AUTORI social (persone), da canale e linguaggio — non un dato ` +
    `certo del singolo. Le fonti web/news non sono persone e non hanno un'età${confNote}${aiNote}.`;

  const shell = (body: ReactNode) => (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-1.5 text-sm font-medium">{TITLE}<InfoHint text={hint} /></CardTitle>
      </CardHeader>
      <CardContent>{body}</CardContent>
    </Card>
  );

  if (eligible === 0) {
    return shell(
      <p className="text-sm text-muted-foreground">
        Nessun autore social nel periodo. L'età si stima solo per i profili social (persone);
        qui le fonti sono web/news, che non hanno un'età.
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
        social ha una stima d'età.{web > 0 ? ` Il resto del dataset (${web.toLocaleString("it-IT")} post) sono fonti web/news, non persone.` : ""}
      </p>,
    );
  }

  const caption = `Copertura: ${pct}% dei ${eligible.toLocaleString("it-IT")} post di autori social${webNote}${confNote}${aiNote}`;
  return <RankedBarList title={TITLE} hint={hint} items={items} caption={caption} />;
}
