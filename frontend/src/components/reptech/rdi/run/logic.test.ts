import { describe, expect, it } from "vitest";
import { elapsed, fmtValue, mmss, pct } from "./format";
import { bottomBar, canOpen, etaSeconds, initialStep, lockedReason, reachable, stepState, stepTarget, taskRows, uncertainTotal } from "./steps";
import { afterConfirm, filterCases, keyAction, nextCase, toggleTopic } from "./reviewKeys";
import { buildOverrides, canStart, distribution, emptyDraft } from "./draft";
import { preview, review, run } from "./testFixtures";

describe("formato", () => {
  it("tempi, percentuali e valori leggibili", () => {
    expect(mmss(1122)).toBe("18:42");
    expect(mmss(3725)).toBe("1:02:05");
    expect(elapsed(run())).toBe("18:42");
    expect(elapsed(run({ started_at: null }))).toBe("");
    expect(pct(0.456)).toBe("46%");
    expect(pct(null)).toBe("—");
    expect(fmtValue("topic", [], {})).toBe("nessun topic");
    expect(fmtValue("topic", ["Mutui", "Surroga"], {})).toBe("Mutui | Surroga");
    expect(fmtValue("topic_modeling", -1, {})).toBe("-1 · outlier");
    expect(fmtValue("topic_modeling", 3, { "3": "Filiali" })).toBe("3 · Filiali");
    expect(fmtValue("sentiment", "neutro", {})).toBe("neutro");
  });
});

describe("passi", () => {
  it("raggiungibili, iniziale e apribili", () => {
    expect(reachable(null)).toBe(0);
    expect(reachable(run({ status: "running" }))).toBe(1);
    expect(reachable(run())).toBe(3);
    expect(initialStep(null)).toBe(0);
    expect(initialStep(run({ status: "queued" }))).toBe(1);
    expect(initialStep(run())).toBe(2);
    expect(initialStep(run({ summary: { ...run().summary!, revisione: undefined } }))).toBe(3);   // giro vecchio
    expect(canOpen(2, run({ status: "running" }))).toBe(false);                                  // non si salta avanti
    expect(canOpen(0, run({ status: "running" }))).toBe(true);
    expect(stepState(0, 1, run({ status: "running" }))).toBe("done");
    expect(stepState(2, 1, run({ status: "running" }))).toBe("todo");
    expect(stepState(1, 1, run())).toBe("current");
  });
  it("barra in basso: solo pulsanti, azione che avanza a destra", () => {
    expect(bottomBar(0, null, { canStart: false, busy: false })).toEqual({
      left: { id: "cancel-draft", label: "Annulla" },
      right: { id: "start", label: "Avvia elaborazione", disabled: true, reason: "Carica training, test e tassonomia" } });
    const running = bottomBar(1, run({ status: "running" }), { canStart: true, busy: false });
    expect([running.left?.label, running.right?.label, running.right?.disabled]).toEqual(["Interrompi", "Vai alla revisione", true]);
    const failed = bottomBar(1, run({ status: "failed" }), { canStart: true, busy: false });
    expect([failed.left?.label, failed.right?.id]).toEqual(["Indietro", "retry"]);
    expect(bottomBar(1, run(), { canStart: true, busy: false }).right).toEqual({ id: "to-review", label: "Vai alla revisione" });
    expect(bottomBar(2, run(), { canStart: true, busy: false }).right?.label).toBe("Vai alla consegna");
    expect(bottomBar(3, run(), { canStart: true, busy: true }).right).toEqual({ id: "download-all", label: "Scarica tutto (.zip)", disabled: true, reason: "Download in corso…" });
    expect(bottomBar(0, run(), { canStart: false, busy: false })).toEqual({ left: null, right: { id: "forward", label: "Avanti" } });
  });
  it("ogni pulsante disabilitato dice perché", () => {
    const o = { canStart: true, busy: false };
    expect(bottomBar(1, run({ status: "running" }), o).right?.reason).toBe("Disponibile a giro completato");
    expect(bottomBar(1, null, o).right?.reason).toBe("Disponibile a giro completato");
    expect(bottomBar(1, run({ status: "cancel_requested" }), o).left).toEqual(
      { id: "stop", label: "Interrompi", disabled: true, reason: "Interruzione già richiesta" });
    expect(bottomBar(0, null, { canStart: true, busy: true }).right?.reason).toBe("Avvio in corso…");
    expect(bottomBar(0, null, { canStart: false, busy: false, startReason: "Correggi gli errori dell'anteprima" }).right?.reason)
      .toBe("Correggi gli errori dell'anteprima");
    expect(bottomBar(1, run({ status: "failed" }), { canStart: true, busy: true }).right?.reason).toBe("Operazione in corso…");
    for (const b of [bottomBar(1, run(), o), bottomBar(2, run(), o), bottomBar(3, run(), o)]) {
      expect(b.left?.reason).toBeUndefined(); expect(b.right?.reason).toBeUndefined();
    }
  });
  it("clic sul passo: niente sul passo corrente né sui passi bloccati", () => {
    expect(stepTarget(2, 2, run())).toBeNull();
    expect(stepTarget(2, 1, run({ status: "running" }))).toBeNull();
    expect(stepTarget(0, 1, run({ status: "running" }))).toBe(0);
    expect(stepTarget(3, 2, run())).toBe(3);
    expect(lockedReason(1, null)).toBe("Si apre dopo l'avvio dell'elaborazione");
    expect(lockedReason(2, run({ status: "running" }))).toBe("Si apre a giro completato");
    expect(lockedReason(0, null)).toBeNull();
  });
  it("righe per task dagli intervalli di frazione, stima del tempo, incerti", () => {
    const r = run({ status: "running", frac: 0.5, stage: "task 2 — topic analysis", summary: null,
      live: { incerti: { sentiment: 4 }, llm: null } });
    const rows = taskRows(r);
    expect(rows.map((x) => x.state)).toEqual(["done", "running", "todo"]);
    expect(rows[1].frac).toBeCloseTo(0.5);
    expect(rows[0].detail).toContain("4 casi incerti");
    expect(rows[1].detail).toContain("task 2");
    expect(taskRows(run()).every((x) => x.state === "done")).toBe(true);
    const now = new Date("2026-12-17T09:10:00Z").getTime();
    expect(etaSeconds(run({ status: "running", frac: 0.5, finished_at: null }), now)).toBe(600);
    expect(etaSeconds(run({ status: "running", frac: 0.01, finished_at: null }), now)).toBeNull();
    expect(uncertainTotal(run())).toBe(6);
  });
});

describe("scorciatoie della revisione", () => {
  it("tasto → azione per task", () => {
    expect(keyAction("sentiment", "1", { inText: false })).toEqual({ type: "set", value: "negativo" });
    expect(keyAction("sentiment", "3", { inText: false })).toEqual({ type: "set", value: "positivo" });
    expect(keyAction("sentiment", "ArrowDown", { inText: false })).toEqual({ type: "case", delta: 1 });
    expect(keyAction("topic", " ", { inText: false })).toEqual({ type: "toggle" });
    expect(keyAction("topic", "ArrowUp", { inText: false })).toEqual({ type: "move", delta: -1 });
    expect(keyAction("topic", "1", { inText: false })).toBeNull();
    expect(keyAction("topic_modeling", "-", { inText: false })).toEqual({ type: "set", value: -1 });
    expect(keyAction("topic_modeling", " ", { inText: false })).toEqual({ type: "toggle" });
    expect(keyAction("sentiment", "Enter", { inText: false })).toEqual({ type: "confirm" });
    expect(keyAction("sentiment", "s", { inText: false })).toEqual({ type: "skip" });
    expect(keyAction("sentiment", "S", { inText: false })).toEqual({ type: "skip" });
    expect(keyAction("sentiment", "1", { inText: true })).toBeNull();                     // si scrive la motivazione
    expect(keyAction("sentiment", "Enter", { inText: true })).toEqual({ type: "confirm" });
    expect(keyAction("sentiment", "1", { inText: false, mod: true })).toBeNull();
  });
  it("topic attivati (al più 5), filtri, caso successivo", () => {
    expect(toggleTopic(["A"], "B")).toEqual(["A", "B"]);   // senza tassonomia; con la tassonomia: toggleClosed
    expect(toggleTopic(["A", "B"], "A")).toEqual(["B"]);
    expect(toggleTopic(["A", "B", "C", "D", "E"], "F")).toEqual(["A", "B", "C", "D", "E"]);
    const cs = review().cases;
    expect(filterCases(cs, "todo").map((c) => c.post_id)).toEqual(["p4", "p6"]);
    expect(filterCases(cs, "reviewed").map((c) => c.post_id)).toEqual(["p5"]);
    expect(filterCases(cs, "disagreement").map((c) => c.post_id)).toEqual(["p4", "p6"]);
    expect(nextCase(cs, 4, 1)).toBe(5);                                 // per indice (unico), non per id del post
    expect(nextCase(cs, 6, 1)).toBe(6);
    expect(nextCase(cs, null, 1)).toBe(4);
    expect(afterConfirm(cs, 4)).toBe(6);                                // salta i già rivisti
    expect(afterConfirm(cs.map((c) => ({ ...c, decision: c.decision ?? { value: "neutro", confirmed_model: true, note: null, decided_by: null, created_at: null } })), 4)).toBeNull();
  });
});

describe("bozza del nuovo giro", () => {
  it("override, avvio possibile, distribuzione", () => {
    const d = { ...emptyDraft(), opts: { sentiment_engine: "local" }, realData: true, colsTouched: true,
      trainCols: { id: "ID", text: "Post" }, testCols: { id: "id", text: "testo", sentiment: "x" } };
    expect(buildOverrides(d)).toEqual({ sentiment_engine: "local", dati_reali: true, train_columns: { id: "ID", text: "Post" },
      test_columns: { id: "id", text: "testo" } });
    expect(buildOverrides(emptyDraft())).toEqual({});
    expect(canStart(emptyDraft(), preview())).toBe(false);
    const f = new File(["x"], "a.csv");
    expect(canStart({ ...emptyDraft(), train: f, test: f, taxonomy: f }, preview())).toBe(true);
    expect(canStart({ ...emptyDraft(), train: f, test: f, taxonomy: f }, preview({ ok: false }))).toBe(false);
    const dist = distribution(preview().train);
    expect(dist.sentiment[0]).toEqual(["negativo", 1500, 50]);
    expect(dist.topics[0]).toEqual(["Carte", 800]);
    expect(dist.none).toBe(400);
  });
});
