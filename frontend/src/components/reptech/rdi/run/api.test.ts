import { afterEach, describe, expect, it, vi } from "vitest";
import { deleteRdiDecision, downloadRdi, getRdiDelivery, getRdiKit, getRdiReview, kitFile, listRdiCorrections,
  retryRdiRun, saveRdiDecision } from "@/api";

afterEach(() => vi.restoreAllMocks());
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("API della revisione", () => {
  it("casi di un task, decisione con id codificato, ripristino", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async () => json({ cases: [], decision: {}, counts: {} }));
    await getRdiReview(4, "topic");
    expect(spy.mock.calls[0][0]).toBe("/api/rdi/runs/4/review?task=topic");
    await saveRdiDecision(4, "sentiment", "a/b c", "negativo", "ironico");
    const [url, init] = spy.mock.calls[1] as [string, RequestInit];
    expect(url).toBe("/api/rdi/runs/4/review/sentiment/a%2Fb%20c");
    expect(init.method).toBe("PUT");
    expect(JSON.parse(init.body as string)).toEqual({ value: "negativo", note: "ironico" });
    await saveRdiDecision(4, "topic_modeling", "1", -1);
    expect(JSON.parse((spy.mock.calls[2][1] as RequestInit).body as string)).toEqual({ value: -1, note: null });
    spy.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await deleteRdiDecision(4, "sentiment", "1");
    expect((spy.mock.calls[3][1] as RequestInit).method).toBe("DELETE");
  });
  it("registro, consegna per versione, riprova", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async () => json({}));
    await listRdiCorrections(2);
    await getRdiDelivery(2, "model");
    await retryRdiRun(2);
    expect(spy.mock.calls.map((c) => c[0])).toEqual(["/api/rdi/runs/2/corrections", "/api/rdi/runs/2/delivery?version=model",
      "/api/rdi/runs/2/retry"]);
    expect((spy.mock.calls[2][1] as RequestInit).method).toBe("POST");
  });
  it("download: versione solo se indicata", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response("x", { status: 200 }));
    await downloadRdi(3, "predizioni_classificazione.csv");
    await downloadRdi(3, undefined, "model");
    expect(spy.mock.calls[0][0]).toBe("/api/rdi/runs/3/download?file=predizioni_classificazione.csv");
    expect(spy.mock.calls[1][0]).toBe("/api/rdi/runs/3/download?version=model");
  });
  it("kit: file in base64 ricomposti come File", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ variant: "A", label: "kit A", files: {
      train: { name: "training_set.csv", data: btoa("id;testo") } } }));
    const k = await getRdiKit("A");
    const f = kitFile(k.files.train!);
    expect(f.name).toBe("training_set.csv");
    expect(await f.text()).toBe("id;testo");
  });
  it("422 della decisione: messaggio del backend", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ detail: "Al più 5 topic per post" }, 422));
    await expect(saveRdiDecision(1, "topic", "1", ["a"])).rejects.toThrow("Al più 5 topic");
  });
});
