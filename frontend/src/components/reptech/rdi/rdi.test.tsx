import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { RdiField, downloadRdi, previewRdi, startRdiRun } from "@/api";
import { FieldControl, groupFields } from "./RdiConfig";

afterEach(() => vi.restoreAllMocks());
const noop = () => {};
const F = (over: Partial<RdiField>): RdiField =>
  ({ key: "k", group: "G", type: "text", label: "L", description: "D", default: "", ...over });

describe("FieldControl", () => {
  it("sceglie il controllo dal tipo dichiarato nello schema", () => {
    const sel = renderToStaticMarkup(<FieldControl f={F({ key: "sentiment_engine", type: "select", options: [{ value: "auto", label: "Automatico" }, { value: "local", label: "Locale" }] })}
      value="local" models={[]} onChange={noop} />);
    expect(sel).toContain('id="rdi-sentiment_engine"');
    expect(sel).toMatch(/<option value="local" selected="">Locale<\/option>/);
    const num = renderToStaticMarkup(<FieldControl f={F({ key: "seed", type: "number", min: 0, max: 9 })} value={3} models={[]} onChange={noop} />);
    expect(num).toContain('type="number"');
    expect(num).toContain('min="0"');
    const bool = renderToStaticMarkup(<FieldControl f={F({ type: "bool" })} value={true} models={[]} onChange={noop} />);
    expect(bool).toContain('type="checkbox"');
    expect(bool).toContain("Sì");
  });
  it("il modello LLM accetta testo libero e propone i modelli con chiave", () => {
    const html = renderToStaticMarkup(<FieldControl f={F({ key: "llm_model", type: "model" })} value="azure/dep"
      models={[{ id: "azure/dep", label: "Foundry dep" }]} onChange={noop} />);
    expect(html).toContain('list="rdi-llm_model-list"');
    expect(html).toContain('value="azure/dep"');
    expect(html).toContain("Foundry dep");
  });
  it("raggruppa i campi nell'ordine dello schema", () => {
    const g = groupFields([F({ key: "a", group: "LLM" }), F({ key: "b", group: "Motori" }), F({ key: "c", group: "LLM" })]);
    expect(g.map(([name, fs]) => [name, fs.map((f) => f.key)])).toEqual([["LLM", ["a", "c"]], ["Motori", ["b"]]]);
  });
});

const files = () => ({
  train: new File(["id;testo"], "train.csv"), test: new File(["id;testo"], "test.csv"), taxonomy: new File(["[]"], "tax.json"),
});
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("API valutazione su dataset", () => {
  it("avvio: tre file, override in JSON, etichetta", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ id: 5, status: "queued" }, 202));
    const r = await startRdiRun(files(), { sentiment_engine: "local" }, "prova");
    expect(r.id).toBe(5);
    const [url, init] = spy.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/rdi/runs");
    const body = init.body as FormData;
    expect((body.get("train") as File).name).toBe("train.csv");
    expect((body.get("taxonomy") as File).name).toBe("tax.json");
    expect(JSON.parse(body.get("overrides") as string)).toEqual({ sentiment_engine: "local" });
    expect(body.get("label")).toBe("prova");
  });
  it("anteprima: colonne inviate solo se indicate", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async () => json({ ok: true, errors: [] }));
    await previewRdi(files());
    expect((spy.mock.calls[0][1] as RequestInit & { body: FormData }).body.has("train_columns")).toBe(false);
    await previewRdi(files(), { id: "ID", text: "Post" });
    expect(JSON.parse((spy.mock.calls[1][1] as RequestInit & { body: FormData }).body.get("train_columns") as string)).toEqual({ id: "ID", text: "Post" });
  });
  it("errori del server mostrati col messaggio del backend", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ detail: "Motore «solo LLM» scelto ma nessun modello LLM impostato" }, 422));
    await expect(startRdiRun(files(), {})).rejects.toThrow("nessun modello LLM");
  });
  it("download: nome dal Content-Disposition, singolo file per nome", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("x", {
      status: 200, headers: { "Content-Disposition": 'attachment; filename="predizioni_classificazione.csv"' } }));
    const r = await downloadRdi(3, "predizioni_classificazione.csv");
    expect(r.name).toBe("predizioni_classificazione.csv");
    expect(spy.mock.calls[0][0]).toBe("/api/rdi/runs/3/download?file=predizioni_classificazione.csv");
  });
});
