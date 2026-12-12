import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ReviewView, casePosition, confirmAnnouncement, namesFromOptions, noCaseMessage, rationaleNote, reviewTabs, type ReviewViewProps } from "./ReviewStep";
import { type KeyEventLike, reduceKey, reviewKey } from "./reviewKeys";
import { counts, review, sentimentCase, topicCase } from "./testFixtures";

const noop = () => {};
const baseView: Omit<ReviewViewProps, "review"> = {
  task: "sentiment", onTask: noop, filter: "todo", onFilter: noop, selectedIndex: 4, onSelect: noop,
  value: "negativo", highlight: 0, note: "", busy: false, error: null, loadError: null, onRetry: noop, announce: "",
  refreshError: null, onRefresh: noop, onHighlight: noop, focusRequest: 0,
  onValue: noop, onNote: noop, onConfirm: noop, onSkip: noop, onRestore: noop,
};
const view = (over: Partial<ReviewViewProps> = {}) => renderToStaticMarkup(<ReviewView {...baseView} review={review()} {...over} />);

type T = { tag?: string; type?: string; role?: string; editable?: boolean; id?: string; outside?: boolean; modal?: boolean };
/** Evento di tastiera finto. Il bersaglio sta dentro il passo (`[data-rdi-review]`) salvo `outside`; `modal` = dentro un dialogo. */
const ev = (key: string, t: T | null = {}, o: Partial<KeyEventLike> = {}): KeyEventLike => ({
  key, ctrlKey: false, metaKey: false, altKey: false, isComposing: false, repeat: false, keyCode: 0,
  target: t && { tagName: t.tag ?? "DIV", type: t.type, id: t.id ?? "", isContentEditable: !!t.editable,
    getAttribute: (n: string) => (n === "role" ? t.role ?? null : null),
    closest: (sel: string) => (sel === "[data-rdi-review]" ? !t.outside : sel === '[aria-modal="true"]' ? !!t.modal : false) ? {} : null },
  ...o,
});

describe("funzioni del passo Revisione", () => {
  it("schede con «rivisti / casi»", () => {
    const tabs = reviewTabs(counts());
    expect(tabs.map((t) => [t.key, t.label])).toEqual([["sentiment", "Sentiment"], ["topic", "Topic"], ["topic_modeling", "Topic modeling"]]);
    const pill = (vis: string, sr: string) => `<span class="ml-1 rounded-full bg-accent px-2 text-[11px] tabular-nums text-accent-foreground"><span aria-hidden="true">${vis}</span><span class="sr-only">${sr}</span></span>`;
    expect(tabs.map((t) => renderToStaticMarkup(<>{t.badge}</>))).toEqual([
      pill("1 / 3", "1 rivisti su 3 casi"), pill("0 / 2", "0 rivisti su 2 casi"), pill("0 / 1", "0 rivisti su 1 casi")]);
    expect(reviewTabs(null).map((t) => t.badge)).toEqual([undefined, undefined, undefined]);
  });
  it("nomi dei topic del topic modeling dalle opzioni «id · nome»", () => {
    expect(namesFromOptions([{ value: 3, label: "3 · Filiali e orari" }, { value: -1, label: "-1 · outlier" }, { value: 4, label: "4 · A · B" }]))
      .toEqual({ "3": "Filiali e orari", "4": "A · B" });
  });
  it("posizione del caso fra tutti i casi del task (per indice)", () => {
    const cs = review().cases;
    expect(casePosition(cs, 6)).toEqual([3, 3]);
    expect(casePosition(cs, 4)).toEqual([1, 3]);
    expect(casePosition(cs, 99)).toBeNull();
  });
  it("nessun caso aperto: tutti rivisti oppure da scegliere", () => {
    const all = review().cases.map((c) => ({ ...c, decision: { value: "neutro", confirmed_model: true, note: null, decided_by: null, created_at: null } }));
    expect(noCaseMessage(all)).toEqual({ title: "Tutti i casi di questo task sono stati rivisti",
      description: "Puoi passare alla consegna. I post non segnalati restano come deciso dal modello." });
    expect(noCaseMessage(review().cases)).toEqual({ title: "Nessun caso aperto",
      description: "Scegli un caso dall'elenco. I casi non rivisti restano come deciso dal modello." });
  });
  it("annuncio dopo la conferma", () => {
    expect(confirmAnnouncement("p6")).toBe("Decisione salvata. Prossimo caso: post n. p6");
    expect(confirmAnnouncement(null)).toBe("Decisione salvata. Tutti i casi di questo task sono stati rivisti");
  });
  it("motivazioni dell'LLM: dette solo se mancano", () => {
    expect(rationaleNote("sentiment", { status: "ok", requested: 5, received: 5 })).toBeNull();
    expect(rationaleNote("sentiment", { status: "off", requested: 0, received: 0 })).toBe("Motivazioni dell'LLM non richieste in questo giro");
    expect(rationaleNote("topic", { status: "timeout", requested: 10, received: 4 })).toBe("Motivazioni dell'LLM ricevute per 4 casi su 10");
    expect(rationaleNote("topic", null)).toBe("Motivazioni dell'LLM non richieste in questo giro");
    expect(rationaleNote("topic_modeling", { status: "off" })).toBeNull();
  });
});

describe("tastiera del passo Revisione", () => {
  it("contesto dal bersaglio: campo di testo, controlli, composizione, modificatori", () => {
    expect(reviewKey("sentiment", ev("1"))).toEqual({ type: "set", value: "negativo" });
    expect(reviewKey("sentiment", ev("1", null))).toBeNull();                                   // nessun bersaglio: fuori dal passo
    expect(reviewKey("sentiment", ev("1", { tag: "INPUT", type: "text" }))).toBeNull();
    expect(reviewKey("sentiment", ev("Enter", { tag: "INPUT", type: "text", id: "rdi-review-note" }))).toEqual({ type: "confirm" });
    expect(reviewKey("sentiment", ev("Enter", { tag: "INPUT", type: "text", id: "altro" }))).toBeNull();     // solo dalla motivazione
    expect(reviewKey("sentiment", ev("Enter", { tag: "TEXTAREA", id: "rdi-review-note" }))).toBeNull();     // mai in una textarea
    expect(reviewKey("sentiment", ev("Enter", { tag: "DIV", editable: true, id: "rdi-review-note" }))).toBeNull();
    expect(reviewKey("sentiment", ev("s", { tag: "TEXTAREA" }))).toBeNull();
    expect(reviewKey("sentiment", ev("s", { tag: "DIV", editable: true }))).toBeNull();
    expect(reviewKey("sentiment", ev("Enter", { tag: "INPUT", type: "text", id: "rdi-review-note" }, { isComposing: true }))).toBeNull();
    expect(reviewKey("sentiment", ev("Enter", { tag: "INPUT", type: "text", id: "rdi-review-note" }, { keyCode: 229 }))).toBeNull();  // Safari
    expect(reviewKey("sentiment", ev("1", {}, { keyCode: 229 }))).toBeNull();
    expect(reviewKey("sentiment", ev("Process"))).toBeNull();
    expect(reviewKey("sentiment", ev("1", null, { ctrlKey: true }))).toBeNull();
    expect(reviewKey("sentiment", ev("1", null, { metaKey: true }))).toBeNull();
    expect(reviewKey("sentiment", ev("Enter", { tag: "BUTTON" }))).toBeNull();
    expect(reviewKey("sentiment", ev("Enter", { tag: "A" }))).toBeNull();
    expect(reviewKey("sentiment", ev("Enter", { tag: "DIV", role: "tab" }))).toBeNull();
    expect(reviewKey("topic", ev(" ", { tag: "INPUT", type: "checkbox" }))).toBeNull();
    expect(reviewKey("topic", ev("ArrowDown", { tag: "INPUT", type: "checkbox" }))).toEqual({ type: "move", delta: 1 });
    expect(reviewKey("sentiment", ev("Enter", { tag: "SECTION" }))).toEqual({ type: "confirm" });
  });
  it("fuori dal passo o dentro un dialogo nessun tasto vale; Invio tenuto premuto non ripete la conferma", () => {
    expect(reviewKey("sentiment", ev("1", { outside: true }))).toBeNull();
    expect(reviewKey("sentiment", ev("Enter", { outside: true }))).toBeNull();
    expect(reviewKey("sentiment", ev("s", { modal: true }))).toBeNull();
    expect(reviewKey("sentiment", ev("Enter", {}, { repeat: true }))).toBeNull();
    expect(reviewKey("sentiment", ev("Enter", { tag: "INPUT", type: "text", id: "rdi-review-note" }, { repeat: true }))).toBeNull();
    expect(reviewKey("sentiment", ev("Enter"))).toEqual({ type: "confirm" });
    expect(reviewKey("topic", ev("ArrowDown", {}, { repeat: true }))).toEqual({ type: "move", delta: 1 });
  });
  it("Invio su una casella o un radio delle opzioni conferma (il browser lì non fa nulla)", () => {
    expect(reviewKey("topic", ev("Enter", { tag: "INPUT", type: "checkbox" }))).toEqual({ type: "confirm" });
    expect(reviewKey("topic_modeling", ev("Enter", { tag: "INPUT", type: "radio" }))).toEqual({ type: "confirm" });
    expect(reviewKey("topic", ev(" ", { tag: "INPUT", type: "checkbox" }))).toBeNull();   // Spazio resta al browser
  });
  it("le frecce restano al browser su radio e select", () => {
    expect(reviewKey("topic_modeling", ev("ArrowDown", { tag: "INPUT", type: "radio" }))).toBeNull();
    expect(reviewKey("topic_modeling", ev("ArrowUp", { tag: "SELECT" }))).toBeNull();
    expect(reviewKey("topic_modeling", ev("-", { tag: "INPUT", type: "radio" }))).toEqual({ type: "set", value: -1 });
  });
  it("effetto delle azioni sullo stato", () => {
    const opts = review().options;
    const ctx = { task: "sentiment" as const, options: opts, cases: review().cases, filter: "todo" as const };
    const s = { value: "positivo" as const, highlight: 0, selected: 4 };
    expect(reduceKey({ type: "set", value: "neutro" }, s, ctx)).toEqual({ ...s, value: "neutro" });
    expect(reduceKey({ type: "case", delta: 1 }, s, ctx)).toEqual({ ...s, selected: 6 });   // p5 è già rivisto
    expect(reduceKey({ type: "case", delta: -1 }, s, ctx)).toEqual(s);
    expect(reduceKey({ type: "confirm" }, s, ctx)).toEqual({ ...s, run: "confirm" });
    expect(reduceKey({ type: "skip" }, s, ctx)).toEqual({ ...s, run: "skip" });
    const topicOpts = [{ value: "Mutui", label: "Mutui", parent: null }, { value: "Surroga", label: "Surroga", parent: "Mutui", propagate: true }];
    const tctx = { task: "topic" as const, options: topicOpts, cases: [topicCase()], filter: "todo" as const };
    const ts = { value: ["Mutui"], highlight: 0, selected: 2 };
    expect(reduceKey({ type: "move", delta: 1 }, ts, tctx)).toEqual({ ...ts, highlight: 1, focus: true });   // il fuoco segue
    expect(reduceKey({ type: "move", delta: -1 }, ts, tctx)).toEqual({ ...ts, focus: true });
    expect(reduceKey({ type: "move", delta: 1 }, { ...ts, highlight: 1 }, tctx)).toEqual({ ...ts, highlight: 1, focus: true });
    expect(reduceKey({ type: "toggle" }, ts, tctx)).toEqual({ ...ts, value: [] });
    expect(reduceKey({ type: "toggle" }, { ...ts, highlight: 1 }, tctx)).toEqual({ ...ts, highlight: 1, value: ["Mutui", "Surroga"] });
    expect(reduceKey({ type: "toggle" }, { ...ts, value: ["Mutui", "Surroga"] }, tctx)).toEqual({ ...ts, value: ["Mutui", "Surroga"] }); // padre richiesto
    const mctx = { task: "topic_modeling" as const, options: [{ value: 3, label: "3 · A" }, { value: -1, label: "-1 · outlier" }], cases: [], filter: "todo" as const };
    expect(reduceKey({ type: "toggle" }, { value: -1, highlight: 0, selected: null }, mctx)).toEqual({ value: 3, highlight: 0, selected: null });
    expect(reduceKey({ type: "move", delta: 1 }, { value: -1, highlight: 0, selected: null }, mctx)).toEqual({ value: -1, highlight: 1, selected: null, focus: true });
  });
});

describe("passo Revisione", () => {
  it("schede, criterio, coda, caso corrente con posizione e decisione", () => {
    const html = view();
    expect(html).toMatch(/role="tablist"[^>]*aria-label="Task da rivedere"/);
    expect(html).toMatch(/role="tab"[^>]*aria-selected="true"[^>]*>Sentiment</);
    expect(html).toMatch(/role="tabpanel"/);
    expect(html).toContain("Criterio: margine fra le due classi più probabili sotto 0.15, oppure motore locale e LLM in disaccordo · 3 casi trovati<");
    expect(html).toContain("Post n. p4 · caso 1 di 3");
    expect(html).toMatch(/<ol[^>]*aria-label="Casi incerti"/);
    expect(html).toContain(">Conferma e prosegui (Invio)<");
    expect(html).not.toContain("Motivazioni dell&#x27;LLM");                    // richieste e tutte ricevute
    expect(html).toMatch(/<p role="status" aria-live="polite" class="sr-only"><\/p>/);
    expect(html).toMatch(/^<div data-rdi-review="true" tabindex="-1"/);
    expect(html).toMatch(/<section aria-labelledby="rdi-review-queue-title"[^>]*><h2 id="rdi-review-queue-title"[^>]*>Casi incerti<\/h2>/);
    expect(html).toMatch(/<section aria-labelledby="rdi-review-case-title"[^>]*><h2 id="rdi-review-case-title" class="sr-only">Caso aperto<\/h2>/);
    expect(html).not.toContain("Decisione salvata, elenco non aggiornato");
  });
  it("più casi del limite: lo dice; annuncio dopo la conferma", () => {
    const html = view({ review: review({ found: 240 }), announce: "Decisione salvata. Prossimo caso: post n. p6" });
    expect(html).toContain("· 240 casi trovati, mostrati i 3 più incerti");
    expect(html).toMatch(/role="status"[^>]*>Decisione salvata\. Prossimo caso: post n\. p6</);
  });
  it("giro vecchio, nessun caso, caricamento, errore", () => {
    const old = view({ review: review({ available: false, cases: [],
      message: "Questo giro è stato eseguito prima della revisione dei casi incerti: rilancialo per poter rivedere i casi" }) });
    expect(old).toContain("Giro eseguito prima della revisione");
    expect(old).toContain("Questo giro è stato eseguito prima della revisione dei casi incerti: rilancialo per poter rivedere i casi");
    const none = view({ review: review({ cases: [], found: 0 }) });
    expect(none).toContain("Nessun caso incerto per questo task");
    expect(none).toContain("Criterio: margine fra le due classi più probabili sotto 0.15");
    expect(view({ review: null })).toMatch(/role="status" aria-label="Caricamento dei casi"/);
    const err = view({ review: null, loadError: "Errore di rete" });
    expect(err).toMatch(/role="alert"/);
    expect(err).toContain("Errore di rete");
    expect(err).toContain(">Riprova<");
  });
  it("decisione salvata ma elenco non ricaricato: lo dice con «Riprova»", () => {
    const html = view({ refreshError: "Decisione salvata, elenco non aggiornato: rete" });
    expect(html).toMatch(/role="alert"[^>]*>Decisione salvata, elenco non aggiornato: rete</);
    expect(html).toMatch(/>Ricarica l&#x27;elenco</);
  });
  it("nessun caso aperto: messaggio al posto del pannello, con un titolo che riceve il fuoco", () => {
    const html = view({ selectedIndex: null });
    expect(html).toMatch(/<div id="rdi-review-empty" tabindex="-1"/);
    expect(html).toContain("Nessun caso aperto");
    expect(html).toContain("I casi non rivisti restano come deciso dal modello.");
    expect(html).not.toContain("Conferma e prosegui");
  });
  it("motivazioni mancanti: lo dice sopra la coda", () => {
    const html = view({ review: review({ rationale: { status: "off", requested: 0, received: 0 } }) });
    expect(html).toContain("Motivazioni dell&#x27;LLM non richieste in questo giro");
  });
  it("caso aperto con id ripetuto: si apre la riga scelta (per indice)", () => {
    const r = review({ cases: [sentimentCase(), sentimentCase({ index: 40, text: "Copia dello stesso id" })] });
    expect(view({ review: r })).toContain("Post n. p4 · caso 1 di 2");
    const html = view({ review: r, selectedIndex: 40 });
    expect(html).toContain("Post n. p4 · caso 2 di 2");
    expect(html).toMatch(/<blockquote[^>]*>Copia dello stesso id<\/blockquote>/);
  });
});
