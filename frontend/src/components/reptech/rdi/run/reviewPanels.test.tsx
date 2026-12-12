import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { RdiOption } from "@/api";
import { DecisionPanel } from "./DecisionPanel";
import { EvidencePanel } from "./EvidencePanel";
import { ReviewQueue } from "./ReviewQueue";
import { caseMeta, caseMetric, sentimentKeyOf } from "./reviewKeys";
import { review, sentimentCase, tmCase, topicCase } from "./testFixtures";

const noop = () => {};
const TOPIC_OPTS: RdiOption[] = [{ value: "Mutui", label: "Mutui", parent: null }, { value: "Surroga", label: "Surroga", parent: "Mutui", propagate: true },
  { value: "Carte", label: "Carte", parent: null }];
const decide = (over: Partial<Parameters<typeof DecisionPanel>[0]> = {}) => renderToStaticMarkup(
  <DecisionPanel task="sentiment" c={sentimentCase()} options={review().options} value="negativo" highlight={0} note="" names={{}}
    busy={false} error={null} onValue={noop} onNote={noop} onConfirm={noop} onSkip={noop} onRestore={noop}
    onHighlight={noop} focusRequest={0} {...over} />);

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
  it("tasto del sentiment dalla classe (indipendente dall'ordine delle opzioni)", () => {
    expect(["negativo", "neutro", "positivo", "misto"].map(sentimentKeyOf)).toEqual(["1", "2", "3", null]);
  });
});

describe("coda dei casi", () => {
  const cs = review().cases;
  it("filtri con conteggi, ordine, misura, disaccordo; il caso aperto è marcato", () => {
    const html = renderToStaticMarkup(<ReviewQueue task="sentiment" cases={cs} filter="todo" onFilter={noop} selected={4} onSelect={noop} />);
    expect(html).toMatch(/aria-pressed="true"[^>]*>Da rivedere 2</);
    expect(html).toMatch(/aria-pressed="false"[^>]*>Disaccordo 2</);
    expect(html).toMatch(/aria-pressed="false"[^>]*>Rivisti 1</);
    expect(html).toContain("Ordinati dal più incerto");
    expect(html).toMatch(/<ol[^>]*aria-label="Casi incerti"/);
    expect((html.match(/<li/g) ?? []).length).toBe(2);                       // p5 è già rivisto: fuori dal filtro
    expect(html).not.toContain("#p5");
    expect(html).toContain("Il mutuo? Una favola, come no.");
    expect((html.match(/Modello: positivo/g) ?? []).length).toBe(2);
    expect((html.match(/>confidenza 46%</g) ?? []).length).toBe(2);
    expect((html.match(/>disaccordo</g) ?? []).length).toBe(2);
    expect((html.match(/aria-current="true"/g) ?? []).length).toBe(1);
    expect(html).toMatch(/aria-current="true"[^>]*>[\s\S]*?#p4/);
  });
  it("rivisti: stato della decisione", () => {
    const rev = renderToStaticMarkup(<ReviewQueue task="sentiment" cases={cs} filter="reviewed" onFilter={noop} selected={null} onSelect={noop} />);
    expect(rev).toContain(">rivisto · corretto<");
    expect(rev).not.toContain("aria-current");
    const conf = cs.map((c) => (c.decision ? { ...c, decision: { ...c.decision, confirmed_model: true } } : c));
    expect(renderToStaticMarkup(<ReviewQueue task="sentiment" cases={conf} filter="reviewed" onFilter={noop} selected={null} onSelect={noop} />))
      .toContain(">rivisto · confermato<");
  });
  it("post con lo stesso id: due righe, marcata quella scelta", () => {
    const dup = [sentimentCase(), sentimentCase({ index: 11, text: "seconda riga" })];
    const html = renderToStaticMarkup(<ReviewQueue task="sentiment" cases={dup} filter="todo" onFilter={noop} selected={11} onSelect={noop} />);
    expect((html.match(/<li/g) ?? []).length).toBe(2);
    expect((html.match(/aria-current="true"/g) ?? []).length).toBe(1);
    expect(html).toMatch(/aria-current="true"[^>]*>(?:(?!<\/button>)[\s\S])*seconda riga/);     // la riga cliccata, non la prima
  });
  it("filtro vuoto: lo dice", () => {
    const html = renderToStaticMarkup(<ReviewQueue task="sentiment" cases={[sentimentCase()]} filter="reviewed" onFilter={noop} selected={null} onSelect={noop} />);
    expect(html).toContain("Nessun caso con questo filtro.");
    expect(html).not.toContain("<ol");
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

describe("decisione", () => {
  it("sentiment: tasti dalla classe, scelta corrente, motivazione con etichetta, conferma e salta", () => {
    const html = decide();
    expect(html).toMatch(/<fieldset[^>]*><legend[^>]*>Decisione<\/legend>/);
    expect(html).toMatch(/aria-pressed="true" aria-keyshortcuts="1"[^>]*><kbd aria-hidden="true"[^>]*>1<\/kbd>Negativo</);
    expect(html).toMatch(/aria-pressed="false" aria-keyshortcuts="2"[^>]*><kbd aria-hidden="true"[^>]*>2<\/kbd>Neutro</);
    expect(html).toMatch(/aria-pressed="false" aria-keyshortcuts="3"[^>]*><kbd aria-hidden="true"[^>]*>3<\/kbd>Positivo</);
    expect(html).toMatch(/<label[^>]*for="rdi-review-note"[^>]*>Motivazione \(facoltativa, va nel registro\)<\/label>/);
    expect(html).toMatch(/<input[^>]*id="rdi-review-note"/);
    expect(html).toContain('placeholder="es. giudizio misto, prevale il disservizio"');
    expect(html).toContain(">Conferma e prosegui (Invio)<");
    expect(html).toContain(">Salta (S)<");
    expect(html).not.toContain("Ripristina il modello");
    expect(html).not.toContain("Decisione salvata");
    expect(html).toMatch(/<kbd[^>]*>Invio<\/kbd> conferma e passa al successivo/);
  });
  it("sentiment con opzioni in altro ordine: i numeri restano quelli dei tasti", () => {
    const opts = [{ value: "positivo", label: "positivo" }, { value: "negativo", label: "negativo" }, { value: "neutro", label: "neutro" }];
    const html = decide({ options: opts });
    expect(html).toMatch(/<kbd[^>]*>3<\/kbd>Positivo/);
    expect(html).toMatch(/<kbd[^>]*>1<\/kbd>Negativo/);
  });
  it("topic: caselle vere con etichetta, figli con testo chiaro, evidenziazione, contatore; ripristino se già deciso", () => {
    const c = topicCase({ decision: { value: ["Carte"], confirmed_model: false, note: "x", decided_by: "a@b.it", created_at: null } });
    const html = decide({ task: "topic", c, options: TOPIC_OPTS, value: ["Carte"], highlight: 1, note: "x" });
    expect((html.match(/type="checkbox"/g) ?? []).length).toBe(3);
    expect((html.match(/checked=""/g) ?? []).length).toBe(1);
    expect(html).toMatch(/checked=""[^>]*\/><span>Carte<\/span>/);
    expect(html).not.toContain("propaga");
    expect(html).toMatch(/aria-describedby="rdi-topic-note-1"[^>]*\/><span>Surroga<\/span><\/label><p id="rdi-topic-note-1"[^>]*>sotto Mutui · sceglierlo aggiunge anche Mutui<\/p>/);
    expect(html).toContain("Decisione · 1/5 topic");
    expect((html.match(/data-highlight="true"/g) ?? []).length).toBe(1);
    expect(html).toMatch(/data-highlight="true"[^>]*><label[^>]*><input[^>]*\/><span>Surroga<\/span>/);
    expect(html).toContain(">Ripristina il modello<");
    expect(html).toContain("Decisione salvata: Carte (a@b.it)");
  });
  it("topic: padre obbligatorio spuntato e bloccato con il motivo; il contatore conta la chiusura", () => {
    const html = decide({ task: "topic", c: topicCase(), options: TOPIC_OPTS, value: ["Mutui", "Surroga"], highlight: 0 });
    expect(html).toContain("Decisione · 2/5 topic");
    expect(html).toMatch(/<input type="checkbox"[^>]*aria-disabled="true"[^>]*aria-describedby="rdi-topic-note-0"[^>]*checked=""\/><span>Mutui<\/span>/);
    expect(html).toMatch(/id="rdi-topic-note-0"[^>]*>aggiunto perché c&#x27;è Surroga</);
  });
  it("topic al limite: le caselle che porterebbero oltre 5 restano raggiungibili da tastiera (aria-disabled) e dicono perché", () => {
    const opts = ["A", "B", "C", "D", "E", "F"].map((t) => ({ value: t, label: t, parent: null }));
    const html = decide({ task: "topic", c: topicCase(), options: opts, value: ["A", "B", "C", "D", "E"], highlight: 0 });
    expect(html).not.toMatch(/<input[^>]* disabled=""/);
    expect((html.match(/aria-disabled="true"/g) ?? []).length).toBe(1);
    expect(html).toMatch(/aria-disabled="true"[^>]*aria-describedby="rdi-topic-note-5"[^>]*\/><span>F<\/span>/);
    expect(html).toMatch(/id="rdi-topic-note-5"[^>]*>Massimo 5 topic: togline uno per sceglierne un altro</);
  });
  it("topic modeling: scelta singola con radio vere, -1 compreso; errore in evidenza", () => {
    const opts = [{ value: 3, label: "3 · Filiali e orari" }, { value: -1, label: "-1 · outlier" }];
    const html = decide({ task: "topic_modeling", c: tmCase(), options: opts, value: -1, error: "Topic 9 non presente" });
    expect((html.match(/type="radio"/g) ?? []).length).toBe(2);
    expect((html.match(/checked=""/g) ?? []).length).toBe(1);
    expect(html).toMatch(/checked=""[^>]*\/>-1 · outlier</);
    expect(html).toMatch(/role="alert"[^>]*>Topic 9 non presente</);
    expect(html).toMatch(/<kbd[^>]*>-<\/kbd> outlier/);
  });
  it("salvataggio in corso: pulsanti disattivati con il motivo collegato", () => {
    const html = decide({ busy: true, c: sentimentCase({ decision: { value: "negativo", confirmed_model: false, note: null, decided_by: null, created_at: null } }) });
    const ids = [...html.matchAll(/disabled=""[^>]*aria-describedby="([^"]+)"/g)].map((m) => m[1]);
    expect(ids).toEqual(["rdi-decision-busy", "rdi-decision-busy", "rdi-decision-busy"]);
    expect(html).toMatch(/id="rdi-decision-busy"[^>]*>Salvataggio in corso…</);
    expect(html).toContain("Decisione salvata: negativo<");
  });
});
