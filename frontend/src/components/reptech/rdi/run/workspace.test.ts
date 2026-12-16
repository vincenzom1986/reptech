import { describe, expect, it } from "vitest";
import type { RdiRun } from "@/api";
import { emptyDraft } from "./draft";
import { preview, run } from "./testFixtures";
import { POLL_ACTIVE_MS, POLL_ERROR_MS, backToReview, llmModelName, navTarget, pollDelay, reviewMountKey,
  startReasonFor, startRunPolling } from "./workspace";

/** Timer finti: si fanno scattare a mano. */
function fakeTimers() {
  const pending = new Map<number, { fn: () => void; ms: number }>();
  let next = 1;
  return {
    pending,
    setTimer: (fn: () => void, ms: number) => { const id = next++; pending.set(id, { fn, ms }); return id; },
    clearTimer: (id: number) => { pending.delete(id); },
    fire() { const [[id, t]] = [...pending.entries()]; pending.delete(id); t.fn(); },
  };
}
/** Promesse risolte a mano, una per chiamata. */
function deferredGet() {
  const calls: { id: number; resolve: (r: RdiRun) => void; reject: (e: Error) => void }[] = [];
  return { calls, get: (id: number) => new Promise<RdiRun>((resolve, reject) => { calls.push({ id, resolve, reject }); }) };
}
const flush = () => new Promise((r) => setTimeout(r, 0));

describe("polling del giro", () => {
  it("ogni 2 s finché il giro è attivo, poi si ferma", async () => {
    const t = fakeTimers(), g = deferredGet(), seen: string[] = [];
    startRunPolling(7, { get: g.get, onRun: (r) => seen.push(r.status), onError: () => {}, setTimer: t.setTimer, clearTimer: t.clearTimer });
    expect(g.calls.map((c) => c.id)).toEqual([7]);
    g.calls[0].resolve(run({ status: "running" }));
    await flush();
    expect(seen).toEqual(["running"]);
    expect([...t.pending.values()].map((p) => p.ms)).toEqual([POLL_ACTIVE_MS]);
    t.fire();
    g.calls[1].resolve(run({ status: "done" }));
    await flush();
    expect(seen).toEqual(["running", "done"]);
    expect(t.pending.size).toBe(0);
  });
  it("dopo un errore riprova fra 5 s e lo segnala", async () => {
    const t = fakeTimers(), g = deferredGet(), errs: string[] = [];
    startRunPolling(7, { get: g.get, onRun: () => {}, onError: (m) => errs.push(m), setTimer: t.setTimer, clearTimer: t.clearTimer });
    g.calls[0].reject(new Error("rete giù"));
    await flush();
    expect(errs).toEqual(["rete giù"]);
    expect([...t.pending.values()].map((p) => p.ms)).toEqual([POLL_ERROR_MS]);
  });
  it("allo smontaggio (o al cambio di giro) pulisce il timer e scarta le risposte in volo", async () => {
    const t = fakeTimers(), g = deferredGet(), seen: number[] = [], errs: string[] = [];
    const stop = startRunPolling(7, { get: g.get, onRun: (r) => seen.push(r.id), onError: (m) => errs.push(m), setTimer: t.setTimer, clearTimer: t.clearTimer });
    g.calls[0].resolve(run({ status: "running" }));
    await flush();
    t.fire();                                   // seconda lettura in volo
    stop();
    g.calls[1].resolve(run({ status: "running" }));
    await flush();
    expect(seen).toEqual([7]);
    expect(t.pending.size).toBe(0);
    const stop2 = startRunPolling(8, { get: g.get, onRun: (r) => seen.push(r.id), onError: (m) => errs.push(m), setTimer: t.setTimer, clearTimer: t.clearTimer });
    stop2();
    g.calls[2].reject(new Error("tardi"));
    await flush();
    expect(errs).toEqual([]);
    expect(t.pending.size).toBe(0);
  });
  it("una risposta di un altro giro si scarta", async () => {
    const t = fakeTimers(), g = deferredGet(), seen: number[] = [];
    startRunPolling(8, { get: g.get, onRun: (r) => seen.push(r.id), onError: () => {}, setTimer: t.setTimer, clearTimer: t.clearTimer });
    g.calls[0].resolve(run({ id: 7 }));
    await flush();
    expect(seen).toEqual([]);
  });
  it("pollDelay: solo per i giri attivi", () => {
    expect(pollDelay(run({ status: "queued" }))).toBe(POLL_ACTIVE_MS);
    expect(pollDelay(run({ status: "cancel_requested" }))).toBe(POLL_ACTIVE_MS);
    expect(pollDelay(run({ status: "failed" }))).toBeNull();
  });
});

describe("passaggi fra i passi", () => {
  it("azioni della barra che cambiano passo", () => {
    expect(navTarget("forward", 0, run({ status: "running" }))).toBe(1);
    expect(navTarget("forward", 0, run())).toBe(1);
    expect(navTarget("to-review", 1, run())).toBe(2);
    expect(navTarget("to-delivery", 2, run())).toBe(3);
    expect(navTarget("back", 3, run())).toBe(2);
    expect(navTarget("back", 0, run())).toBe(0);
    expect(navTarget("download-all", 3, run())).toBeNull();
    expect(navTarget("stop", 1, run({ status: "running" }))).toBeNull();
  });
  it("«Torna alla revisione»: passo 3 e chiave che rimonta la revisione sul caso", () => {
    expect(backToReview("topic", "p2")).toEqual({ step: 2, target: { task: "topic", post: "p2" } });
    expect(backToReview()).toEqual({ step: 2, target: null });
    expect(reviewMountKey({ task: "topic", post: "p2" })).toBe("review:topic:p2");
    expect(reviewMountKey({ task: "sentiment", post: "p2" })).not.toBe(reviewMountKey({ task: "topic", post: "p2" }));
    expect(reviewMountKey(null)).toBe("review");
  });
});

describe("motivo dell'avvio bloccato", () => {
  const f = (n: string) => new File(["x"], n);
  const files = { ...emptyDraft(), train: f("t.csv"), test: f("x.csv"), taxonomy: f("j.json") };
  it("senza file vale il motivo generico della barra", () => {
    expect(startReasonFor(emptyDraft(), null, false, null)).toBe("Scegli da dove arrivano i dati");
    expect(startReasonFor({ ...emptyDraft(), source: "synthetic" }, null, false, null)).toBe("Genera i dati sintetici");
    expect(startReasonFor({ ...emptyDraft(), source: "bank" }, null, false, null)).toBeUndefined();
  });
  it("lettura in corso, lettura fallita, errori dell'anteprima", () => {
    expect(startReasonFor(files, null, true, null)).toBe("Lettura dei file in corso…");
    expect(startReasonFor(files, null, false, "anteprima: 500")).toBe("Lettura dei file non riuscita: usa «Rileggi»");
    expect(startReasonFor(files, preview({ ok: false, errors: ["manca la colonna testo"] }), false, null))
      .toBe("L'anteprima segnala un errore: correggi i file o le colonne");
    expect(startReasonFor(files, preview({ ok: false, errors: ["a", "b"] }), false, null))
      .toBe("L'anteprima segnala 2 errori: correggi i file o le colonne");
    expect(startReasonFor(files, preview(), false, null)).toBe("Conferma la configurazione nella tappa 1");
    expect(startReasonFor({ ...files, configOk: true }, preview(), false, null)).toBeUndefined();
  });
});

describe("nome del modello linguistico", () => {
  it("dalla configurazione del giro o dai motori, senza il prefisso del provider", () => {
    expect(llmModelName(run())).toBe("gpt");
    expect(llmModelName(run({ config: { llm_model: "azure/gpt-6-sol" } }))).toBe("gpt-6-sol");
    expect(llmModelName(run({ engines: { llm_model: null } }))).toBeNull();
    expect(llmModelName(null)).toBeNull();
  });
});
