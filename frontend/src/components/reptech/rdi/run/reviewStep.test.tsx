import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ReviewView, casePosition, confirmAnnouncement, namesFromOptions, noCaseMessage, rationaleNote, reviewTabs, type ReviewViewProps } from "./ReviewStep";
import { type KeyEventLike, reduceKey, reviewKey } from "./reviewKeys";
import { counts, review, sentimentCase, topicCase } from "./testFixtures";

const noop = () => {};
const baseView: Omit<ReviewViewProps, "review"> = {
  task: "sentiment", onTask: noop, filter: "todo", onFilter: noop, selectedId: "p4", onSelect: noop,
  value: "negativo", highlight: 0, note: "", busy: false, error: null, loadError: null, onRetry: noop, announce: "",
  onValue: noop, onNote: noop, onConfirm: noop, onSkip: noop, onRestore: noop,
};
const view = (over: Partial<ReviewViewProps> = {}) => renderToStaticMarkup(<ReviewView {...baseView} review={review()} {...over} />);

/** Evento di tastiera finto: `target` con tag, tipo, ruolo e contentEditable. */
const ev = (key: string, t: { tag?: string; type?: string; role?: string; editable?: boolean } | null = null, o: Partial<KeyEventLike> = {}): KeyEventLike => ({
  key, ctrlKey: false, metaKey: false, altKey: false, isComposing: false,
  target: t && { tagName: t.tag ?? "DIV", type: t.type, isContentEditable: !!t.editable, getAttribute: (n: string) => (n === "role" ? t.role ?? null : null) },
  ...o,
});

describe("funzioni del passo Revisione", () => {
  it("schede con «rivisti / casi»", () => {
    const tabs = reviewTabs(counts());
    expect(tabs.map((t) => [t.key, t.label])).toEqual([["sentiment", "Sentiment"], ["topic", "Topic"], ["topic_modeling", "Topic modeling"]]);
    expect(tabs.map((t) => renderToStaticMarkup(<>{t.badge}</>))).toEqual([
      '<span class="ml-1 rounded-full bg-accent px-2 text-[11px] tabular-nums text-accent-foreground">1 / 3<span class="sr-only"> rivisti</span></span>',
      '<span class="ml-1 rounded-full bg-accent px-2 text-[11px] tabular-nums text-accent-foreground">0 / 2<span class="sr-only"> rivisti</span></span>',
      '<span class="ml-1 rounded-full bg-accent px-2 text-[11px] tabular-nums text-accent-foreground">0 / 1<span class="sr-only"> rivisti</span></span>']);
    expect(reviewTabs(null).map((t) => t.badge)).toEqual([undefined, undefined, undefined]);
  });
  it("nomi dei topic del topic modeling dalle opzioni «id · nome»", () => {
    expect(namesFromOptions([{ value: 3, label: "3 · Filiali e orari" }, { value: -1, label: "-1 · outlier" }, { value: 4, label: "4 · A · B" }]))
      .toEqual({ "3": "Filiali e orari", "4": "A · B" });
  });
  it("posizione del caso fra tutti i casi del task (prima riga con quell'id)", () => {
    const cs = review().cases;
    expect(casePosition(cs, "p6")).toEqual([3, 3]);
    expect(casePosition(cs, "p4")).toEqual([1, 3]);
    expect(casePosition(cs, "zz")).toBeNull();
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
    expect(reviewKey("sentiment", ev("1", { tag: "INPUT", type: "text" }))).toBeNull();
    expect(reviewKey("sentiment", ev("Enter", { tag: "INPUT", type: "text" }))).toEqual({ type: "confirm" });
    expect(reviewKey("sentiment", ev("s", { tag: "TEXTAREA" }))).toBeNull();
    expect(reviewKey("sentiment", ev("s", { tag: "DIV", editable: true }))).toBeNull();
    expect(reviewKey("sentiment", ev("Enter", { tag: "INPUT", type: "text" }, { isComposing: true }))).toBeNull();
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
  it("le frecce restano al browser su radio e select", () => {
    expect(reviewKey("topic_modeling", ev("ArrowDown", { tag: "INPUT", type: "radio" }))).toBeNull();
    expect(reviewKey("topic_modeling", ev("ArrowUp", { tag: "SELECT" }))).toBeNull();
    expect(reviewKey("topic_modeling", ev("-", { tag: "INPUT", type: "radio" }))).toEqual({ type: "set", value: -1 });
  });
  it("effetto delle azioni sullo stato", () => {
    const opts = review().options;
    const ctx = { task: "sentiment" as const, options: opts, cases: review().cases, filter: "todo" as const };
    const s = { value: "positivo" as const, highlight: 0, selected: "p4" };
    expect(reduceKey({ type: "set", value: "neutro" }, s, ctx)).toEqual({ ...s, value: "neutro" });
    expect(reduceKey({ type: "case", delta: 1 }, s, ctx)).toEqual({ ...s, selected: "p6" });   // p5 è già rivisto
    expect(reduceKey({ type: "case", delta: -1 }, s, ctx)).toEqual(s);
    expect(reduceKey({ type: "confirm" }, s, ctx)).toEqual({ ...s, run: "confirm" });
    expect(reduceKey({ type: "skip" }, s, ctx)).toEqual({ ...s, run: "skip" });
    const topicOpts = [{ value: "Mutui", label: "Mutui" }, { value: "Surroga", label: "Surroga" }];
    const tctx = { task: "topic" as const, options: topicOpts, cases: [topicCase()], filter: "todo" as const };
    const ts = { value: ["Mutui"], highlight: 0, selected: "p2" };
    expect(reduceKey({ type: "move", delta: 1 }, ts, tctx)).toEqual({ ...ts, highlight: 1 });
    expect(reduceKey({ type: "move", delta: -1 }, ts, tctx)).toEqual(ts);
    expect(reduceKey({ type: "move", delta: 1 }, { ...ts, highlight: 1 }, tctx)).toEqual({ ...ts, highlight: 1 });
    expect(reduceKey({ type: "toggle" }, ts, tctx)).toEqual({ ...ts, value: [] });
    expect(reduceKey({ type: "toggle" }, { ...ts, highlight: 1 }, tctx)).toEqual({ ...ts, highlight: 1, value: ["Mutui", "Surroga"] });
    const mctx = { task: "topic_modeling" as const, options: [{ value: 3, label: "3 · A" }, { value: -1, label: "-1 · outlier" }], cases: [], filter: "todo" as const };
    expect(reduceKey({ type: "toggle" }, { value: -1, highlight: 0, selected: null }, mctx)).toEqual({ value: 3, highlight: 0, selected: null });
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
  it("nessun caso aperto: messaggio al posto del pannello", () => {
    const html = view({ selectedId: null });
    expect(html).toContain("Nessun caso aperto");
    expect(html).toContain("I casi non rivisti restano come deciso dal modello.");
    expect(html).not.toContain("Conferma e prosegui");
  });
  it("motivazioni mancanti: lo dice sopra la coda", () => {
    const html = view({ review: review({ rationale: { status: "off", requested: 0, received: 0 } }) });
    expect(html).toContain("Motivazioni dell&#x27;LLM non richieste in questo giro");
  });
  it("caso aperto con id ripetuto: si apre il primo", () => {
    const r = review({ cases: [sentimentCase(), sentimentCase({ index: 40, text: "Copia dello stesso id" })] });
    const html = view({ review: r });
    expect(html).toContain("Post n. p4 · caso 1 di 2");
    expect(html).toMatch(/<blockquote[^>]*>Il mutuo\? Una favola, come no\.<\/blockquote>/);
  });
});
