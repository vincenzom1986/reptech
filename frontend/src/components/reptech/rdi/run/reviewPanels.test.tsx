import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { EvidencePanel } from "./EvidencePanel";
import { caseMeta, caseMetric } from "./reviewKeys";
import { sentimentCase, tmCase, topicCase } from "./testFixtures";

describe("funzioni dei casi", () => {
  it("misura in elenco: confidenza locale per il sentiment, incertezza altrove", () => {
    expect(caseMetric("sentiment", sentimentCase())).toBe("confidenza 46%");
    expect(caseMetric("sentiment", sentimentCase({ evidence: { ...sentimentCase().evidence, local: null } as never }))).toBe("incertezza 92%");
    expect(caseMetric("topic", topicCase())).toBe("incertezza 97%");
    expect(caseMetric("topic_modeling", tmCase())).toBe("incertezza 100%");
  });
  it("intestazione del caso: confidenza e margine in punti, motivi", () => {
    expect(caseMeta("sentiment", sentimentCase())).toBe("Confidenza 46% · margine 8 punti · motivi: margine, disaccordo");
    expect(caseMeta("topic", topicCase())).toBe("Incertezza 97% · motivi: vicino alla soglia");
    expect(caseMeta("topic_modeling", tmCase())).toBe("Incertezza 100% · motivi: outlier");
  });
});

describe("elementi per valutare", () => {
  it("sentiment: post, posizione, probabilità locali ordinate, locale contro LLM, motivazione, simili", () => {
    const html = renderToStaticMarkup(<EvidencePanel task="sentiment" c={sentimentCase()} position={[1, 3]} names={{}} />);
    expect(html).toContain("Post n. p4 · caso 1 di 3");
    expect(html).toContain("Confidenza 46% · margine 8 punti · motivi: margine, disaccordo");
    expect(html).toMatch(/<blockquote[^>]*>Il mutuo\? Una favola, come no\.<\/blockquote>/);
    expect(html).toContain("Decisione del modello: positivo");
    expect(html).toContain("Perché è incerto");
    expect(html).toContain("Probabilità del modello locale");
    const order = ["Positivo", "Negativo", "Neutro"].map((k) => html.indexOf(`>${k}<`));
    expect(order.every((x, i) => x > 0 && (i === 0 || x > order[i - 1]))).toBe(true);
    expect(html).toContain(">46%<");
    expect(html).toContain(">38%<");
    expect(html).toContain(">16%<");
    expect(html).toMatch(/Modello locale[\s\S]*?<strong[^>]*>Positivo<\/strong> 46%/);
    expect(html).toMatch(/LLM[\s\S]*?<strong[^>]*>Negativo<\/strong> · in disaccordo/);
    expect(html).toContain("Motivazione LLM:</strong> «Tono ironico sul mutuo»");
    expect(html).toContain("Esempi simili nel training");
    expect(html).toContain("Che favola la banca");
    expect(html).toMatch(/<strong[^>]*>negativo<\/strong> · 0,81/);
  });
  it("sentiment: il riquadro dell'LLM porta il nome del modello, se noto", () => {
    const html = renderToStaticMarkup(<EvidencePanel task="sentiment" c={sentimentCase()} position={[1, 3]} names={{}} llmModel="gpt-6-sol" />);
    expect(html).toContain(">LLM gpt-6-sol<");
  });
  it("sentiment senza LLM né simili: lo dichiara", () => {
    const c = sentimentCase({ evidence: { ...sentimentCase().evidence, llm: null, rationale: null, similar: [] } as never });
    const html = renderToStaticMarkup(<EvidencePanel task="sentiment" c={c} position={[1, 1]} names={{}} />);
    expect(html).toContain("Nessun verdetto dell&#x27;LLM per questo post");
    expect(html).toContain("Motivazione LLM non disponibile");
    expect(html).toContain("Nessun esempio simile disponibile");
  });
  it("topic: candidati con soglia, in bilico, scelti dal modello, topic dell'LLM, ereditati", () => {
    const c = topicCase({ evidence: { ...topicCase().evidence, candidates: [
      { topic: "Surroga", probability: 0.52, threshold: 0.5, in_bilico: true }, { topic: "Carte", probability: 0.41, threshold: 0.45 },
      { topic: "Frodi", probability: null, threshold: null }] } as never });
    const html = renderToStaticMarkup(<EvidencePanel task="topic" c={c} position={[2, 2]} names={{}} />);
    expect(html).toContain("Incertezza 97% · motivi: vicino alla soglia");
    expect(html).toContain("Probabilità del modello locale e soglia");
    expect(html).toContain("Surroga 52% · soglia 50% · scelto dal modello");
    expect(html).toContain("Carte 41% · soglia 45%<");
    expect(html).toContain("Frodi: indicato solo dall&#x27;LLM");
    expect((html.match(/>in bilico</g) ?? []).length).toBe(1);
    expect(html).toContain("Topic indicati dall&#x27;LLM: Surroga");
    expect(html).toContain("Aggiunti dalla tassonomia (parent_is_a): Mutui");
    expect(html).toContain("Motivazione LLM non disponibile");
    expect(html).toContain("Decisione del modello: Mutui | Surroga");
  });
  it("topic modeling: topic assegnato, vicini con similarità e parole chiave, post rappresentativi", () => {
    const c = tmCase({ evidence: { ...tmCase().evidence, representatives: [{ post_id: "p1", text: "Orari della filiale ridotti" },
      { post_id: "p1", text: "Orari ridotti di nuovo" }] } as never });
    const html = renderToStaticMarkup(<EvidencePanel task="topic_modeling" c={c} position={[1, 1]} names={{ "3": "Filiali e orari" }} />);
    expect(html).toContain("Topic assegnato: -1 · outlier");
    expect(html).toContain("3 · Filiali e orari · similarità 0,41");
    expect(html).toContain("Parole chiave: filiale, orari");
    expect(html).toContain("Post rappresentativi del topic proposto");
    expect(html).toContain("Orari della filiale ridotti");
    expect(html).toContain("Orari ridotti di nuovo");
    expect(html).toContain("Decisione del modello: -1 · outlier");
  });
});
