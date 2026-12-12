import { afterEach, describe, expect, it, vi } from "vitest";
import type { RdiRunStatus, RdiTopicEvidence } from "@/api";
import { downloadRdi } from "@/api";
import { keyAction } from "./reviewKeys";
import { bottomBar, canOpen, stepState, type Step } from "./steps";
import { run } from "./testFixtures";

afterEach(() => vi.restoreAllMocks());

describe("keyAction: composizione e controlli interattivi", () => {
  it("durante la composizione (IME) nessun tasto vale", () => {
    for (const k of ["Enter", " ", "1", "s", "-", "ArrowDown"]) {
      expect(keyAction("sentiment", k, { inText: false, composing: true })).toBeNull();
      expect(keyAction("topic", k, { inText: false, composing: true })).toBeNull();
    }
    expect(keyAction("sentiment", "Enter", { inText: true, composing: true })).toBeNull();
  });
  it("su un pulsante, link, opzione o casella Invio e spazio restano al controllo", () => {
    expect(keyAction("sentiment", "Enter", { inText: false, onControl: true })).toBeNull();
    expect(keyAction("topic", " ", { inText: false, onControl: true })).toBeNull();
    expect(keyAction("topic_modeling", " ", { inText: false, onControl: true })).toBeNull();
    // gli altri tasti funzionano anche col fuoco su un controllo
    expect(keyAction("sentiment", "1", { inText: false, onControl: true })).toEqual({ type: "set", value: "negativo" });
    expect(keyAction("topic", "ArrowDown", { inText: false, onControl: true })).toEqual({ type: "move", delta: 1 });
    expect(keyAction("sentiment", "s", { inText: false, onControl: true })).toEqual({ type: "skip" });
  });
  it("motivazione su una riga: Invio nel campo conferma, gli altri tasti si scrivono", () => {
    expect(keyAction("topic", "Enter", { inText: true })).toEqual({ type: "confirm" });
    expect(keyAction("topic", " ", { inText: true })).toBeNull();
    expect(keyAction("topic_modeling", "-", { inText: true })).toBeNull();
    expect(keyAction("sentiment", "s", { inText: true })).toBeNull();
  });
});

describe("navigazione fra i passi", () => {
  const STATUSES: RdiRunStatus[] = ["queued", "running", "cancel_requested", "done", "failed", "cancelled"];
  const steps: Step[] = [0, 1, 2, 3];
  it("senza giro solo «Dati»", () => {
    expect(steps.map((s) => canOpen(s, null))).toEqual([true, false, false, false]);
  });
  it("giro non finito: Dati ed Elaborazione; finito: tutti (anche tornando indietro)", () => {
    for (const status of STATUSES) {
      const r = run({ status });
      const open = status === "done" ? [true, true, true, true] : [true, true, false, false];
      expect(steps.map((s) => canOpen(s, r))).toEqual(open);
    }
  });
  it("stato dei passi", () => {
    const done = run();
    expect(steps.map((s) => stepState(s, 3, done))).toEqual(["done", "done", "done", "current"]);
    expect(steps.map((s) => stepState(s, 0, done))).toEqual(["current", "done", "done", "done"]);   // tornato a «Dati»
    for (const status of ["queued", "running", "failed", "cancelled"] as RdiRunStatus[]) {
      expect(steps.map((s) => stepState(s, 1, run({ status })))).toEqual(["done", "current", "todo", "todo"]);
      expect(steps.map((s) => stepState(s, 0, run({ status })))).toEqual(["current", "todo", "todo", "todo"]);
    }
    expect(steps.map((s) => stepState(s, 0, null))).toEqual(["current", "todo", "todo", "todo"]);
  });
  it("barra di «Elaborazione» senza giro: azione principale disattivata", () => {
    expect(bottomBar(1, null, { canStart: true, busy: false }).right?.disabled).toBe(true);
  });
});

describe("download", () => {
  it("nome del file con &, spazio e # codificato", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response("x", { status: 200 }));
    const r = await downloadRdi(3, "a&b c#d.csv", "corrected");
    const url = spy.mock.calls[0][0] as string;
    expect(url).toBe("/api/rdi/runs/3/download?file=a%26b+c%23d.csv&version=corrected");
    expect(new URL(url, "http://x").searchParams.get("file")).toBe("a&b c#d.csv");
    expect(r.name).toBe("a&b c#d.csv");
  });
});

describe("tipi degli elementi dei topic", () => {
  it("candidati in bilico e decisioni selezionate/escluse", () => {
    const ev: RdiTopicEvidence = {
      candidates: [{ topic: "Surroga", probability: 0.52, threshold: 0.5, in_bilico: true }],
      decisions: { selected: { topic: "Surroga", probability: 0.52, threshold: 0.5, in_bilico: true }, excluded: null },
      llm_topics: null, inherited: [], rationale: null, similar: [],
    };
    expect(ev.decisions?.selected?.in_bilico).toBe(true);
  });
});
