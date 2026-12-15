import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ReptechMention } from "@/api";
import { InterlocutionBox, MentionItem } from "./MentionReader";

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

// Contenuto di un utente che nomina due enti (D11): i campi di primo livello sono quelli dell'ente principale.
type Evaluation = NonNullable<ReptechMention["evaluations"]>[number];
const ALFA: Evaluation = { entity_key: "a", entity_name: "Banca Alfa", kind: "explicit", is_primary: true,
  sentiment_class: "positivo", sentiment_score: 0.5, topic_primary: null, tone: "apprezzamento",
  is_interlocution: false, interlocution: null };
const BETA: Evaluation = { entity_key: "b", entity_name: "Banca Beta", kind: "explicit", is_primary: false,
  sentiment_class: "negativo", sentiment_score: -0.5, topic_primary: "trasparenza", tone: "rabbia",
  is_interlocution: true, interlocution: { ...SENZA_RISPOSTA, outcome: null, outcome_text: null, outcome_note: null,
    response_text: "@anna ci scriva in privato", response_minutes: 30, match_method: "heuristic" } };
const VOCE: ReptechMention = {
  id: 1, text: "Alfa ottima, Beta pessima", title: null, url: null, channel: "x", language: "it", author: "anna",
  published_at: "2026-05-10T09:00:00", likes: null, reposts: null, entity: "a", entity_name: "Banca Alfa",
  mention_kind: "explicit", author_role: "utente", sentiment_class: "positivo", sentiment_score: 0.5,
  sentiment_rationale: null, topic: null, topics: [], topic_evidence: [], tone: "apprezzamento", interlocution: null,
};

describe("MentionItem: una scheda per ente nominato (D11)", () => {
  it("con due valutazioni: due schede con ente, giudizio, score, argomento, tono e interlocuzione", () => {
    const html = renderToStaticMarkup(<MentionItem m={{ ...VOCE, evaluations: [ALFA, BETA] }} />);
    expect(html.match(/data-scheda-ente/g)).toHaveLength(2);
    const [, alfa, beta] = html.split("data-scheda-ente");
    expect(alfa).toContain("Banca Alfa");
    expect(alfa).toContain("ente principale");
    expect(alfa).toContain("Positivo 0,50");
    expect(alfa).toContain("Apprezzamento");
    expect(alfa).toContain("Interlocuzione: no");
    expect(beta).toContain("Banca Beta");
    expect(beta).not.toContain("ente principale");
    expect(beta).toContain("Negativo -0,50");
    expect(beta).toContain("trasparenza");
    expect(beta).toContain("Rabbia / indignazione");
    expect(beta).toContain("Interlocuzione: sì");
    expect(beta).toContain("@anna ci scriva in privato");
  });

  it("con una sola valutazione: aspetto identico a una voce senza valutazioni", () => {
    const html = renderToStaticMarkup(<MentionItem m={{ ...VOCE, evaluations: [ALFA] }} />);
    expect(html).toBe(renderToStaticMarkup(<MentionItem m={VOCE} />));
    expect(html).not.toContain("data-scheda-ente");
    expect(html).toContain("Banca Alfa · esplicita");
  });
});

describe("MentionItem: evidenze del contenuto con più valutazioni", () => {
  const CON_EVIDENZE: ReptechMention = { ...VOCE, topic_evidence: ["conto bloccato"],
    tone_evidence: ["ottima"], tone_confidence: 0.8 };

  it("topic e tono riportano «(ente principale)» con più valutazioni", () => {
    const html = renderToStaticMarkup(<MentionItem m={{ ...CON_EVIDENZE, evaluations: [ALFA, BETA] }} />);
    expect(html).toContain("Topic determinato da: conto bloccato (ente principale)");
    expect(html).toMatch(/da: ottima \(ente principale\)/);
  });

  it("con una sola valutazione nessun suffisso", () => {
    const html = renderToStaticMarkup(<MentionItem m={{ ...CON_EVIDENZE, evaluations: [ALFA] }} />);
    expect(html).toContain("Topic determinato da: conto bloccato</p>");
    expect(html).not.toContain("(ente principale)");
  });
});
