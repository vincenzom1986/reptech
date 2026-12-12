import { describe, expect, it } from "vitest";
import type { RdiReview } from "@/api";
import { applyOutcome, writeAndRefresh } from "./reviewActions";
import { review } from "./testFixtures";

const decided = { value: "negativo", confirmed_model: false, note: null, decided_by: null, created_at: null };
/** Elenco dopo la conferma di p4: p4 rivisto, resta p6. */
const after = (): RdiReview => review({ cases: review().cases.map((c) => (c.post_id === "p4" ? { ...c, decision: decided } : c)) });

/** API finte: registrano l'ordine delle chiamate. */
function fake(o: { writeFails?: string; refreshFails?: string; current?: () => boolean } = {}) {
  const calls: string[] = [];
  return {
    calls,
    args: {
      write: async () => { calls.push("PUT"); if (o.writeFails) throw new Error(o.writeFails); },
      refresh: async () => { calls.push("GET"); if (o.refreshFails) throw new Error(o.refreshFails); return after(); },
      isCurrent: o.current ?? (() => true),
    },
  };
}

describe("scrittura e ricarica (conferma, ripristino)", () => {
  it("PUT, poi GET, poi il risultato con l'elenco nuovo", async () => {
    const f = fake();
    const out = await writeAndRefresh(f.args);
    expect(f.calls).toEqual(["PUT", "GET"]);
    expect(out).toEqual({ kind: "done", review: after() });
  });
  it("PUT fallita: si ricarica comunque e si riporta l'errore", async () => {
    const f = fake({ writeFails: "Topic 9 non presente" });
    expect(await writeAndRefresh(f.args)).toEqual({ kind: "writeError", message: "Topic 9 non presente", review: after() });
    expect(f.calls).toEqual(["PUT", "GET"]);
    const g = fake({ writeFails: "409", refreshFails: "rete" });
    expect(await writeAndRefresh(g.args)).toEqual({ kind: "writeError", message: "409", review: null });
  });
  it("PUT riuscita ma GET fallito: decisione salvata, elenco non aggiornato", async () => {
    expect(await writeAndRefresh(fake({ refreshFails: "rete" }).args)).toEqual({ kind: "refreshError", message: "rete" });
  });
  it("risposta vecchia (task cambiato nel frattempo): scartata, anche in errore", async () => {
    expect(await writeAndRefresh(fake({ current: () => false }).args)).toEqual({ kind: "ignored" });
    expect(await writeAndRefresh(fake({ writeFails: "x", current: () => false }).args)).toEqual({ kind: "ignored" });
    expect(await writeAndRefresh(fake({ refreshFails: "x", current: () => false }).args)).toEqual({ kind: "ignored" });
  });
});

describe("effetti sul passo", () => {
  it("conferma riuscita: elenco nuovo, avanza al prossimo non rivisto, annuncio", () => {
    expect(applyOutcome("confirm", { kind: "done", review: after() }, { confirmed: 4, selectedNow: 4 })).toEqual({
      review: after(), refreshError: null, error: null, selected: 6, announce: "Decisione salvata. Prossimo caso: post n. p6" });
  });
  it("conferma riuscita ma nel frattempo si è aperto un altro caso: la selezione non cambia", () => {
    expect(applyOutcome("confirm", { kind: "done", review: after() }, { confirmed: 4, selectedNow: 5 })).toEqual({
      review: after(), refreshError: null, error: null, announce: "Decisione salvata. Prossimo caso: post n. p6" });
  });
  it("ultima conferma: resta sul caso, annuncio di fine", () => {
    const all = review({ cases: review().cases.map((c) => ({ ...c, decision: decided })) });
    expect(applyOutcome("confirm", { kind: "done", review: all }, { confirmed: 6, selectedNow: 6 })).toEqual({
      review: all, refreshError: null, error: null, selected: 6, announce: "Decisione salvata. Tutti i casi di questo task sono stati rivisti" });
  });
  it("ripristino riuscito, errori e risposta scartata", () => {
    expect(applyOutcome("restore", { kind: "done", review: after() }, { confirmed: 4, selectedNow: 4 })).toEqual({
      review: after(), refreshError: null, error: null, announce: "Ripristinata la decisione del modello" });
    expect(applyOutcome("confirm", { kind: "writeError", message: "boom", review: after() }, { confirmed: 4, selectedNow: 4 }))
      .toEqual({ error: "boom", review: after() });
    expect(applyOutcome("confirm", { kind: "writeError", message: "boom", review: null }, { confirmed: 4, selectedNow: 4 }))
      .toEqual({ error: "boom" });
    expect(applyOutcome("confirm", { kind: "refreshError", message: "rete" }, { confirmed: 4, selectedNow: 4 }))
      .toEqual({ refreshError: "Decisione salvata, elenco non aggiornato: rete" });
    expect(applyOutcome("restore", { kind: "refreshError", message: "rete" }, { confirmed: 4, selectedNow: 4 }))
      .toEqual({ refreshError: "Decisione del modello ripristinata, elenco non aggiornato: rete" });
    expect(applyOutcome("confirm", { kind: "ignored" }, { confirmed: 4, selectedNow: 4 })).toEqual({});
  });
});
