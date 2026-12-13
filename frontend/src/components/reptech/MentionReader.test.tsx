import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ReptechMention } from "@/api";
import { InterlocutionBox } from "./MentionReader";

// Niente jsdom nel progetto: si verifica il markup del riquadro dell'interlocuzione con il render server.
type Interlocution = NonNullable<ReptechMention["interlocution"]>;
const SENZA_RISPOSTA: Interlocution = {
  response_text: null, response_at: null, response_minutes: null, match_method: "none", reiteration: false,
  outcome: "positivo", private_handoff: false, resolution_minutes: null, outcome_text: "@anna il problema è stato risolto",
  outcome_at: "2026-05-12T09:00:00", outcome_by: "ente",
  outcome_note: "Esito positivo senza risposta: risoluzione dichiarata dall'ente il 12/05/2026, oltre la finestra di risposta",
};

describe("InterlocutionBox: esito positivo senza risposta (decisione Q17)", () => {
  it("dato da un post dell'ente: mostra la spiegazione con la data", () => {
    const html = renderToStaticMarkup(<InterlocutionBox i={SENZA_RISPOSTA} />);
    expect(html).toContain("Nessuna risposta dell&#x27;ente rilevata");
    expect(html).toContain("Esito positivo senza risposta: risoluzione dichiarata dall&#x27;ente il 12/05/2026, oltre la finestra di risposta");
  });

  it("dato da un post dell'utente: nessuna «risoluzione dichiarata dall'ente»", () => {
    const html = renderToStaticMarkup(<InterlocutionBox i={{ ...SENZA_RISPOSTA, outcome_by: "utente", outcome_note: null,
      outcome_text: "@bancaxyz grazie, risolto" }} />);
    expect(html).toContain("Esito positivo");
    expect(html).not.toContain("dichiarata dall&#x27;ente");
  });

  it("con risposta: la risposta e nessuna spiegazione aggiuntiva", () => {
    const html = renderToStaticMarkup(<InterlocutionBox i={{ ...SENZA_RISPOSTA, response_text: "@anna verifichiamo",
      response_minutes: 120, match_method: "heuristic", outcome_note: null }} />);
    expect(html).toContain("Risposta dell&#x27;ente dopo");
    expect(html).not.toContain("Esito positivo senza risposta");
  });
});
