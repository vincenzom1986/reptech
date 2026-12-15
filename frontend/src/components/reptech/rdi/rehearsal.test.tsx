import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { RdiRun, startRdiRehearsal, startRdiRun } from "@/api";
import { SCALETTA, Scaletta, latestRehearsal, rehearsalVerdict } from "./RdiRehearsal";

afterEach(() => vi.restoreAllMocks());
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const run = (over: Partial<RdiRun>): RdiRun => ({
  id: 1, label: "Prova generale · kit A (CSV ;)", status: "done", created_at: "2026-12-16T09:00:00Z", started_at: null,
  finished_at: null, requested_by: null, files: { train: "t", test: "x", taxonomy: "j" }, stage: null, frac: 1, error: null,
  engines: { llm_model: null }, has_golden: true,
  summary: { ok: true, secondi: 60, sentiment: { motore: "locale:tfidf+logreg" }, topic_analysis: { motore: "locale:x" },
    topic_modeling: { metodo: "bertopic" }, validazione: [{ file: "a.csv", ok: true, errori: [] }], dati: {}, tassonomia: {},
    golden: { sentiment_punti: 10, topic_punti: 9.5 } },
  ...over,
});

describe("API prova generale", () => {
  it("il golden facoltativo viaggia con gli altri file", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async () => json({ id: 5 }, 202));
    const f = (n: string) => new File(["x"], n);
    await startRdiRun({ train: f("t.csv"), test: f("x.csv"), taxonomy: f("j.json"), golden: f("g.csv") }, {});
    expect(((spy.mock.calls[0][1] as RequestInit).body as FormData).get("golden")).toBeInstanceOf(File);
    await startRdiRun({ train: f("t.csv"), test: f("x.csv"), taxonomy: f("j.json") }, {});
    expect(((spy.mock.calls[1][1] as RequestInit).body as FormData).has("golden")).toBe(false);
  });
  it("avvio della prova generale", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ runs: [{ id: 1 }, { id: 2 }] }, 202));
    const r = await startRdiRehearsal(true);
    expect(r.runs).toHaveLength(2);
    const [url, init] = spy.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/rdi/rehearsal");
    expect(JSON.parse(init.body as string)).toEqual({ foundry_down: true });
  });
});

describe("esito della prova generale", () => {
  it("superata: completato, §7 valido", () => {
    expect(rehearsalVerdict(run({})).ok).toBe(true);
  });
  it("§7 non valido o giro fallito: non superata, con il motivo", () => {
    const v = rehearsalVerdict(run({ summary: { ...run({}).summary!, validazione: [{ file: "a.csv", ok: false, errori: ["x"] }] } }));
    expect(v.ok).toBe(false);
    expect(v.note).toContain("§7");
    expect(rehearsalVerdict(run({ status: "failed", summary: null, error: "boom" })).note).toContain("boom");
  });
  it("Foundry spento: deve chiudere con i motori locali", () => {
    const down = { label: "Prova generale · Foundry spento (kit A)", engines: { llm_model: "azure/prova-spento" } };
    expect(rehearsalVerdict(run(down)).ok).toBe(true);
    const llm = run({ ...down, summary: { ...run({}).summary!, sentiment: { motore: "llm:azure/prova-spento" } } });
    expect(rehearsalVerdict(llm).ok).toBe(false);
  });
  it("in corso: né superata né fallita", () => {
    expect(rehearsalVerdict(run({ status: "running", summary: null })).ok).toBeNull();
  });
  it("ultima prova generale: i giri accodati insieme, non quelli vecchi né gli altri", () => {
    const rs = [
      run({ id: 9, label: "Prova RDI", created_at: "2026-12-16T10:05:00Z" }),
      run({ id: 8, created_at: "2026-12-16T10:00:02Z" }), run({ id: 7, created_at: "2026-12-16T10:00:01Z" }),
      run({ id: 3, created_at: "2026-12-15T10:00:00Z" }),
    ];
    expect(latestRehearsal(rs).map((r) => r.id)).toEqual([7, 8]);
    expect(latestRehearsal([])).toEqual([]);
  });
});

describe("scaletta del giorno", () => {
  it("mostra tutti i passi con i tempi e le spunte", () => {
    const html = renderToStaticMarkup(<Scaletta done={{ [SCALETTA[0].id]: true }} onToggle={() => {}} />);
    for (const s of SCALETTA) expect(html).toContain(s.quando);
    expect(html).toContain("metodologia.pdf");
    expect((html.match(/type="checkbox"/g) ?? []).length).toBe(SCALETTA.length);
    expect(html).toMatch(/checked=""/);
  });
});
