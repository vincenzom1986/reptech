import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { RdiOption } from "@/api";
import { SplitPanel, ReviewTable, type ReviewTableProps, bulkNotice, namesFromOptions, rationaleNote, reviewTabs } from "./ReviewStep";
import { bulkItems, currentValue, filterRows, llmValue, localTopics, reasonsOf, removeTopic, rowStatus, topicChoices } from "./reviewTable";
import { counts, review, sentimentCase, tmCase, topicCase } from "./testFixtures";

const noop = () => {};
const TOPIC_OPTS: RdiOption[] = [
  { value: "Mutui", label: "Mutui", parent: null, propagate: false },
  { value: "Surroga", label: "Surroga", parent: "Mutui", propagate: true },
  { value: "Carte", label: "Carte", parent: null, propagate: false },
  { value: "Conti", label: "Conti", parent: null }, { value: "Prestiti", label: "Prestiti", parent: null },
  { value: "App", label: "App", parent: null },
];
const base: ReviewTableProps = {
  task: "sentiment", onTask: noop, review: review(), loadError: null, onRetry: noop,
  status: "all", onStatus: noop, reason: "", onReason: noop, q: "", onQ: noop,
  selected: new Set(), onSelect: noop, open: new Set(), onToggleOpen: noop,
  busy: new Set(), bulkBusy: false, error: null, notice: null, llmModel: "gpt-4o",
  onDecide: noop, onRestore: noop, onBulk: noop,
};
const view = (over: Partial<ReviewTableProps> = {}) => renderToStaticMarkup(<ReviewTable {...base} {...over} />);
const decided = (value: string, confirmed = false) => ({ value, confirmed_model: confirmed, note: null, decided_by: "a@b.it", created_at: null });

describe("funzioni del passo Revisione", () => {
  it("schede con «rivisti / casi»", () => {
    const tabs = reviewTabs(counts());
    expect(tabs.map((t) => [t.key, t.label])).toEqual([["sentiment", "Sentiment"], ["topic", "Topic analysis"], ["topic_modeling", "Topic modeling"]]);
    expect(renderToStaticMarkup(<>{tabs[0].badge}</>)).toContain("1 rivisti su 3 casi");
    expect(reviewTabs(null).map((t) => t.badge)).toEqual([undefined, undefined, undefined]);
  });
  it("nomi dei topic del topic modeling dalle opzioni «id · nome»", () => {
    expect(namesFromOptions([{ value: 3, label: "3 · Filiali e orari" }, { value: -1, label: "-1 · outlier" }, { value: 4, label: "4 · A · B" }]))
      .toEqual({ "3": "Filiali e orari", "4": "A · B" });
  });
  it("motivazioni dell'LLM: dette solo se mancano", () => {
    expect(rationaleNote("sentiment", { status: "ok", requested: 5, received: 5 })).toBeNull();
    expect(rationaleNote("sentiment", { status: "off", requested: 0, received: 0 })).toBe("Motivazioni dell'LLM non richieste in questo giro");
    expect(rationaleNote("topic", { status: "timeout", requested: 10, received: 4 })).toBe("Motivazioni dell'LLM ricevute per 4 casi su 10");
    expect(rationaleNote("topic_modeling", { status: "off" })).toBeNull();
  });
});

describe("righe della tabella", () => {
  it("stato: da rivedere, confermato (anche se il valore coincide), corretto", () => {
    expect(rowStatus(sentimentCase())).toBe("todo");
    expect(rowStatus(sentimentCase({ decision: decided("positivo") }))).toBe("confirmed");
    expect(rowStatus(sentimentCase({ decision: decided("negativo") }))).toBe("corrected");
    expect(rowStatus(topicCase({ decision: { ...decided(""), value: ["Surroga", "Mutui"] } }))).toBe("confirmed");
    expect(currentValue(sentimentCase({ decision: decided("neutro") }))).toBe("neutro");
  });
  it("filtri per stato, motivo e testo o id", () => {
    const cs = review().cases;
    expect(filterRows(cs, { status: "todo", reason: "", q: "" }).map((c) => c.post_id)).toEqual(["p4", "p6"]);
    expect(filterRows(cs, { status: "reviewed", reason: "", q: "" }).map((c) => c.post_id)).toEqual(["p5"]);
    expect(filterRows(cs, { status: "all", reason: "disaccordo", q: "" }).map((c) => c.post_id)).toEqual(["p4", "p6"]);
    expect(filterRows(cs, { status: "all", reason: "", q: " P6 " }).map((c) => c.post_id)).toEqual(["p6"]);
    expect(filterRows(cs, { status: "all", reason: "", q: "FAVOLA" })).toHaveLength(3);
    expect(reasonsOf(cs)).toEqual(["margine", "disaccordo"]);
  });
  it("risposta dell'LLM: etichetta, topic chiusi sui genitori, nulla nel topic modeling", () => {
    expect(llmValue("sentiment", sentimentCase(), [])).toBe("negativo");
    expect(llmValue("topic", topicCase(), TOPIC_OPTS)).toEqual(["Mutui", "Surroga"]);
    expect(llmValue("topic", topicCase({ evidence: { ...topicCase().evidence, llm_topics: null } as never }), TOPIC_OPTS)).toBeNull();
    expect(llmValue("topic_modeling", tmCase(), [])).toBeNull();
  });
  it("topic proposti e rimozione con i figli che lo richiedono", () => {
    expect(topicChoices(topicCase())).toEqual(["Mutui", "Surroga", "Carte"]);
    expect(removeTopic(TOPIC_OPTS, ["Mutui", "Surroga", "Carte"], "Mutui")).toEqual(["Carte"]);
    expect(removeTopic(TOPIC_OPTS, ["Mutui", "Surroga"], "Surroga")).toEqual(["Mutui"]);
  });
});

describe("azioni massive", () => {
  it("un post ripetuto compare una volta sola", () => {
    const cs = [sentimentCase(), sentimentCase({ index: 8 }), sentimentCase({ index: 9, post_id: "p9" })];
    expect(bulkItems("sentiment", "model", cs, []).items).toEqual([{ post_id: "p4", value: "positivo" }, { post_id: "p9", value: "positivo" }]);
    expect(bulkItems("sentiment", "set", cs, [], "neutro")).toEqual({ items: [{ post_id: "p4", value: "neutro" }, { post_id: "p9", value: "neutro" }], skipped: 0 });
  });
  it("risposta dell'LLM: i casi senza risposta restano fuori e si contano", () => {
    const cs = [sentimentCase(), sentimentCase({ index: 7, post_id: "p7", evidence: { ...sentimentCase().evidence, llm: null } as never })];
    expect(bulkItems("sentiment", "llm", cs, [])).toEqual({ items: [{ post_id: "p4", value: "negativo" }], skipped: 1 });
  });
  it("topic: aggiunta con i genitori, rimozione, oltre il massimo esclusi", () => {
    expect(bulkItems("topic", "set", [topicCase()], TOPIC_OPTS, "Carte").items).toEqual([{ post_id: "p2", value: ["Mutui", "Surroga", "Carte"] }]);
    expect(bulkItems("topic", "remove", [topicCase()], TOPIC_OPTS, "Surroga").items).toEqual([{ post_id: "p2", value: ["Mutui"] }]);
    const full = topicCase({ model: ["Mutui", "Surroga", "Carte", "Conti", "Prestiti"] });
    expect(bulkItems("topic", "set", [full], TOPIC_OPTS, "App")).toEqual({ items: [], skipped: 1 });
  });
  it("topic modeling: il gruppo scelto", () => {
    expect(bulkItems("topic_modeling", "set", [tmCase()], [], 3).items).toEqual([{ post_id: "p9", value: 3 }]);
  });
});

describe("tabella dei casi", () => {
  it("riquadro con conteggi, criterio e una riga per caso", () => {
    const html = view();
    expect(html).toContain("3 casi incerti");
    expect(html).toContain("Perché sono qui: margine fra le due classi");
    expect(html).toContain(">da rivedere</dt>");
    expect(html).toContain("Post n. p4");
    expect(html).toContain("Post n. p6");
    expect(html).toContain("46%");
    expect(html).toContain("in disaccordo");
    expect(html).toContain('aria-label="Decisione sul post p4"');
    expect(html).toContain("3 casi mostrati");
    expect(html).not.toContain("Azioni sui casi selezionati");
  });
  it("la barra massiva compare con una selezione", () => {
    const html = view({ selected: new Set([4, 6]) });
    expect(html).toContain("Azioni sui casi selezionati");
    expect(html).toContain("2 casi selezionati");
    expect(html).toContain("Conferma la scelta del modello");
    expect(html).toContain("Usa la risposta dell&#x27;LLM");
    expect(html).toContain("Applica a 2");
    expect(html).toContain("Ripristina il modello");
  });
  it("topic: aggiungi e togli; topic modeling: niente colonna LLM", () => {
    const t = view({ task: "topic", selected: new Set([2]), review: review({ task: "topic", cases: [topicCase()], options: TOPIC_OPTS }) });
    expect(t).toContain("Aggiungi a 1");
    expect(t).toContain("Togli da 1");
    expect(t).toContain('aria-label="Topic del post p2"');
    const tm = view({ task: "topic_modeling", review: review({ task: "topic_modeling", cases: [tmCase()],
      options: [{ value: -1, label: "-1 · outlier" }, { value: 3, label: "3 · Filiali e orari" }] }) });
    expect(tm).not.toContain(">LLM</th>");
    expect(tm).toContain('aria-label="Gruppo del post p9"');
  });
  it("dettaglio aperto: motivazione e ripristino", () => {
    const html = view({ open: new Set([5]) });
    expect(html).toContain('id="rdi-case-5"');
    expect(html).toContain("Salva la motivazione");
    expect(html).toContain("Ripristina la decisione del modello");
    expect(html).toContain("Chiudi ▴");
  });
  it("messaggi, filtri vuoti, stati di caricamento ed errore", () => {
    expect(view({ notice: "2 casi aggiornati." })).toContain("2 casi aggiornati.");
    expect(view({ error: "Post p4: decisione non salvata." })).toContain("Post p4: decisione non salvata.");
    expect(view({ q: "nessuno" })).toContain("Nessun caso con questi filtri.");
    expect(view({ review: null })).toContain("Caricamento dei casi");
    expect(view({ task: "topic" })).toContain("Caricamento dei casi");          // casi del sentiment ancora in memoria
    expect(view({ loadError: "rete giù" })).toContain("rete giù");
    expect(view({ review: review({ cases: [] }) })).toContain("Nessun caso incerto per questo task");
    expect(view({ review: review({ cases: [], message: "Ogni post sta in un gruppo." }) })).toContain("Ogni post sta in un gruppo.");
    expect(view({ review: review({ available: false, message: "giro vecchio" }) })).toContain("Giro eseguito prima della revisione");
  });
});

describe("ritocchi della tabella", () => {
  it("avviso massivo con singolare e plurale", () => {
    expect(bulkNotice("restore", 1)).toBe("1 caso riportato alla decisione del modello.");
    expect(bulkNotice("model", 3)).toBe("3 casi confermati come da modello.");
    expect(bulkNotice("llm", 2, 1, "senza risposta dell'LLM")).toBe("2 casi impostati sulla risposta dell'LLM · 1 escluso (senza risposta dell'LLM).");
    expect(bulkNotice("set", 1, 4, "oltre i 5 topic")).toBe("1 caso aggiornato · 4 esclusi (oltre i 5 topic).");
  });
  it("topic: ogni motore mostra la sua scelta, con in evidenza i topic indicati da uno solo", () => {
    const ev = { ...topicCase().evidence, llm_topics: ["Surroga"], candidates: [{ topic: "Mutui", probability: 0.7, threshold: 0.5 },
      { topic: "Carte", probability: 0.6, threshold: 0.4 }, { topic: "App", probability: 0.5, threshold: 0.4 }],
      decisions: { selected: null, excluded: { topic: "App", probability: 0.5, threshold: 0.4 } } } as never;
    const c = topicCase({ model: ["Mutui", "Surroga"], disagreement: true, evidence: ev });
    expect(localTopics(c, TOPIC_OPTS)).toEqual(["Mutui", "Carte"]);                // App superava la soglia ma è stato escluso
    // nessuno sopra la soglia: il motore tiene il più vicino, con i genitori obbligatori
    expect(localTopics(topicCase({ evidence: { ...topicCase().evidence, candidates: [{ topic: "Surroga", probability: 0.2, threshold: 0.3 }],
      decisions: { selected: { topic: "Surroga", probability: 0.2, threshold: 0.3 }, excluded: null } } as never }), TOPIC_OPTS)).toEqual(["Mutui", "Surroga"]);
    expect(localTopics(topicCase({ evidence: { ...topicCase().evidence, candidates: [] } as never }), TOPIC_OPTS)).toBeNull();
    const html = view({ task: "topic", review: review({ task: "topic", cases: [c], options: TOPIC_OPTS }) });
    expect(html).toContain(">Motore locale</th>");
    expect(html).toContain('Carte<span class="font-normal"> (solo qui)</span>');
    expect(html).toContain('Surroga<span class="font-normal"> (solo qui)</span>');
    expect(html).not.toContain('Mutui<span class="font-normal"> (solo qui)</span>');
    expect(view()).toMatch(/<div class="text-xs text-muted-foreground">in disaccordo<\/div>/);   // sentiment: com'era
    expect(html).toContain("<strong>1 caso incerto</strong>");
    expect(html).toContain("mostrato il caso più incerto su 3");
    expect(html).toContain("1 caso mostrato");
  });
});

describe("priorità e divisione dei casi", () => {
  const people = [{ email: "m@x.it", name: "Matteo" }, { email: "v@x.it", name: "Vincenzo" }];
  const cases = [topicCase({ priority: true, assignee: "m@x.it" }), topicCase({ index: 3, post_id: "p3", priority: true, assignee: "v@x.it",
    decision: { value: ["Carte"], confirmed_model: false, note: null, decided_by: "v@x.it", created_at: null } }),
    topicCase({ index: 4, post_id: "p8", priority: false })];
  const r = review({ task: "topic", found: 3, cases, options: TOPIC_OPTS, me: "m@x.it", people, assigned_to: ["m@x.it", "v@x.it"] });

  it("filtra per coda e per persona", () => {
    const f = { status: "all" as const, reason: "", q: "" };
    expect(filterRows(cases, { ...f, queue: "priority" }).map((c) => c.post_id)).toEqual(["p2", "p3"]);
    expect(filterRows(cases, { ...f, queue: "rest" }).map((c) => c.post_id)).toEqual(["p8"]);
    expect(filterRows(cases, { ...f, queue: "priority", who: "v@x.it" }).map((c) => c.post_id)).toEqual(["p3"]);
    expect(filterRows([sentimentCase()], { ...f, queue: "priority" })).toHaveLength(1);     // giri e API senza il campo
  });
  it("mostra quanti casi vengono prima, di chi sono e chi ha deciso", () => {
    const html = view({ task: "topic", review: r, queue: "priority" });
    expect(html).toContain("Da rivedere per primi (2)");
    expect(html).toContain("Motori concordi (1)");
    expect(html).toContain("I miei casi (0 di 1 fatti)");
    expect(html).toContain("Vincenzo (1 di 1 fatti)");
    expect(html).toContain("assegnato a te");
    expect(html).toContain("da Vincenzo");
    expect(html).toContain("Cambia la divisione");
    expect(html).not.toContain("Post n. p8");
    // il caso di un'altra persona si legge ma non si decide
    expect(html).toContain("assegnato a Vincenzo · sola lettura");
    expect(html).toMatch(/aria-label="Seleziona il post p3"[^>]*disabled/);
    expect(html).not.toMatch(/aria-label="Seleziona il post p2"[^>]*disabled/);
  });
  it("topic modeling: domanda, gruppi vicini con le parole chiave, conferma esplicita", () => {
    const opts = [{ value: 3, label: "3 · Filiali e orari" }, { value: 4, label: "4 · Mutui" }, { value: -1, label: "-1 · outlier" }];
    const html = view({ task: "topic_modeling", review: review({ task: "topic_modeling", cases: [tmCase()], options: opts }) });
    expect(html).toContain("il post parla dello stesso argomento di uno dei gruppi proposti?");
    expect(html).toContain("Lascia: Nessun gruppo");
    expect(html).toContain("Filiali e orari</button>");
    expect(html).toContain("filiale, orari");
    expect(html).toContain(">4 · Mutui</option>");
    expect(html).not.toContain('aria-pressed="true">Lascia');                     // finché nessuno decide, nulla è acceso
    const done = view({ task: "topic_modeling", review: review({ task: "topic_modeling", options: opts, cases: [tmCase({ decision: { value: -1, confirmed_model: true, note: null, decided_by: null, created_at: null } })] }) });
    expect(done).toMatch(/aria-pressed="true"[^>]*>Lascia: Nessun gruppo/);
  });
  it("topic: si conferma la proposta con un clic, solo se non ancora decisa", () => {
    expect(view({ task: "topic", review: r, queue: "priority" }).match(/Conferma così/g)).toHaveLength(1);
  });
  it("una riga appena decisa resta in «Da rivedere» finché non si cambia vista, e si può annullare", () => {
    const f = { status: "todo" as const, reason: "", q: "" };
    expect(filterRows(cases, f).map((c) => c.post_id)).toEqual(["p2", "p8"]);
    expect(filterRows(cases, { ...f, keep: new Set([3]) }).map((c) => c.post_id)).toEqual(["p2", "p3", "p8"]);
    expect(filterRows(cases, { ...f, status: "reviewed", keep: new Set([2]) }).map((c) => c.post_id)).toEqual(["p3"]);
    expect(view({ task: "topic", review: r })).not.toContain(">Annulla</button>");                  // il caso deciso è di Vincenzo
    expect(view({ task: "topic", review: { ...r, me: "v@x.it" } })).toContain(">Annulla</button>");
  });
  it("pannello della divisione", () => {
    const html = renderToStaticMarkup(<SplitPanel people={people} assigned={[]} busy={false} onSplit={noop} onClose={noop} />);
    expect(html).toContain("Dividi fra 2 persone");
    expect(html).not.toContain("Togli la divisione");
  });
});
