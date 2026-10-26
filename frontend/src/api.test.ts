import { afterEach, expect, test, vi } from "vitest";
import { createProject, previewIngest, listMentions, getAnalyticsOverview, getAnalyticsSummary, getAnalyticsAudience, getIndices, generateInsight, exportUrl, getWordCloud, getAiModels } from "./api";
import type { Project, IngestPreview, IndicesResult } from "./api";
import type { Insight } from "./api";

afterEach(() => vi.restoreAllMocks());

test("createProject posts name and returns the project", async () => {
  const fake: Project = { id: 1, name: "Brand X", description: null, created_at: "2026-06-21T00:00:00Z" };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 201, headers: { "Content-Type": "application/json" } }),
  );
  const result = await createProject("Brand X");
  expect(result.name).toBe("Brand X");
  expect(spy).toHaveBeenCalledWith("/api/projects", expect.objectContaining({ method: "POST", credentials: "include" }));
});

test("previewIngest posts files and returns a preview", async () => {
  const fake: IngestPreview = { upload_id: "u1", files: [] };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const file = new File(["Author,Message\n@joe,hi"], "e.csv", { type: "text/csv" });
  const result = await previewIngest(7, [file]);
  expect(result.upload_id).toBe("u1");
  expect(spy).toHaveBeenCalledWith("/api/projects/7/ingest/preview", expect.objectContaining({ method: "POST", credentials: "include" }));
});

test("listMentions requests a page and reads the total count header", async () => {
  const row = {
    id: 1, project_id: 3, channel: "x", author_handle: "@joe",
    text: "ciao", sentiment: 0, likes: 2, published_at: null,
  };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify([row]), {
      status: 200,
      headers: { "Content-Type": "application/json", "X-Total-Count": "123" },
    }),
  );

  const out = await listMentions(3, { limit: 25, offset: 50 });

  expect(out.items).toEqual([row]);
  expect(out.total).toBe(123);
  expect(out.limit).toBe(25);
  expect(out.offset).toBe(50);
  expect(spy).toHaveBeenCalledWith("/api/projects/3/mentions?limit=25&offset=50", expect.objectContaining({ credentials: "include" }));
});

test("getIndices fetches the indices endpoint", async () => {
  const fake: IndicesResult = {
    visibility: { value: 50, series: [], weights: {}, basis: "x", delta: null, extremes: null },
    reputational_impact: { value: 0, series: [], coverage: 1, fallbacks: [], delta: null, extremes: null },
    insufficient_data: false,
  };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const result = await getIndices(3, { channel: "x" });
  expect(result.visibility.value).toBe(50);
  expect(spy).toHaveBeenCalledWith("/api/projects/3/analytics/indices?channel=x", expect.objectContaining({ credentials: "include" }));
});

test("getAnalyticsSummary can request lite mode", async () => {
  const fake = { total_mentions: 0 };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await getAnalyticsSummary(3, { channel: "x" }, { lite: true });
  expect(spy).toHaveBeenCalledWith("/api/projects/3/analytics/summary?channel=x&lite=true", expect.objectContaining({ credentials: "include" }));
});

test("getAnalyticsOverview fetches the first-paint payload", async () => {
  const fake = { total_mentions: 1, channel_breakdown: [] };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await getAnalyticsOverview(3, { channel: "x" });
  expect(spy).toHaveBeenCalledWith("/api/projects/3/analytics/overview?channel=x", expect.objectContaining({ credentials: "include" }));
});

test("getAnalyticsAudience fetches the lazy audience endpoint", async () => {
  const fake = {
    top_authors: [], top_posts: [], top_authors_enriched: [], top_influencers: [],
    domain_breakdown: [], media_type_breakdown: [],
    country_breakdown: { items: [], known: 0, total: 0 },
    gender_breakdown: { items: [], known: 0, total: 0 },
  };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await getAnalyticsAudience(3, { channel: "x" });
  expect(spy).toHaveBeenCalledWith("/api/projects/3/analytics/audience?channel=x", expect.objectContaining({ credentials: "include" }));
});

test("generateInsight POSTs and returns content", async () => {
  const fake: Insight = { content: { summary: "s", themes: [], anomalies: [], recommendations: [], caveats: [] }, filters: null, created_at: null };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const r = await generateInsight(5, { channel: "x" });
  expect(r.content.summary).toBe("s");
  expect(spy).toHaveBeenCalledWith("/api/projects/5/insight?channel=x", expect.objectContaining({ method: "POST", credentials: "include" }));
});

test("exportUrl builds a filtered download url", () => {
  expect(exportUrl(5, "xlsx", { from: "2026-05-01" })).toBe("/api/projects/5/export.xlsx?from=2026-05-01");
});

test("getWordCloud fetches the wordcloud endpoint and returns terms", async () => {
  const terms = [{ term: "prodotto", count: 3, sentiment: "neutral" }];
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ terms }), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await getWordCloud(1, { channel: "x" });
  expect(out).toEqual(terms);
  expect(spy).toHaveBeenCalledWith("/api/projects/1/analytics/wordcloud?channel=x", expect.objectContaining({ credentials: "include" }));
});

test("getAiModels fetches the models endpoint", async () => {
  const fake = { default: "anthropic/claude-sonnet-4-6", models: [{ id: "anthropic/claude-sonnet-4-6", label: "Sonnet", tier: "balanced", provider: "anthropic" }] };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await getAiModels();
  expect(out.default).toBe("anthropic/claude-sonnet-4-6");
  expect(spy).toHaveBeenCalledWith("/api/ai/models", expect.objectContaining({ credentials: "include" }));
});

test("generateInsight includes model in the query when provided", async () => {
  const fake = { content: { summary: "s", themes: [], anomalies: [], recommendations: [], caveats: [] }, filters: null, created_at: null };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await generateInsight(5, { channel: "x" }, "openai/gpt-4o");
  expect(spy).toHaveBeenCalledWith("/api/projects/5/insight?channel=x&model=openai%2Fgpt-4o", expect.objectContaining({ method: "POST", credentials: "include" }));
});

import { getThemes, generateThemes } from "./api";
import type { ThemesResult } from "./api";

test("getThemes fetches the themes endpoint with filters", async () => {
  const fake: ThemesResult = { needs_generation: false, themes: [], classified: 0, unclassified: 0, total: 0, meta: null };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await getThemes(4, { channel: "x" });
  expect(out.needs_generation).toBe(false);
  expect(spy).toHaveBeenCalledWith("/api/projects/4/themes?channel=x", expect.objectContaining({ credentials: "include" }));
});

test("generateThemes POSTs with optional model", async () => {
  const fake = { themes: [], generated_at: null, model: "m", sample_size: 0 };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await generateThemes(5, "openai/gpt-4o");
  expect(spy).toHaveBeenCalledWith("/api/projects/5/themes/generate?model=openai%2Fgpt-4o", expect.objectContaining({ method: "POST", credentials: "include" }));
});

import { askData } from "./api";

test("askData POSTs the question and filters", async () => {
  const fake = { answer: "ok", used_filter: { from: null, to: null, channel: "x" }, caveats: [] };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await askData(6, "che sentiment?", "openai/gpt-4o", { channel: "x" });
  expect(out.answer).toBe("ok");
  expect(spy).toHaveBeenCalledWith("/api/projects/6/ask?channel=x", expect.objectContaining({ method: "POST", credentials: "include" }));
});

import { renameProject, deleteProject, listDatasets, deleteDataset } from "./api";

test("renameProject PATCHes the name", async () => {
  const fake = { id: 5, name: "New", description: null, created_at: "2026-06-25T00:00:00Z" };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const p = await renameProject(5, "New");
  expect(p.name).toBe("New");
  expect(spy).toHaveBeenCalledWith("/api/projects/5", expect.objectContaining({ method: "PATCH", credentials: "include" }));
});

test("deleteProject DELETEs", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
  await deleteProject(5);
  expect(spy).toHaveBeenCalledWith("/api/projects/5", expect.objectContaining({ method: "DELETE", credentials: "include" }));
});

test("listDatasets GETs the datasets", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await listDatasets(5);
  expect(spy).toHaveBeenCalledWith("/api/projects/5/datasets", expect.objectContaining({ credentials: "include" }));
});

test("deleteDataset DELETEs the dataset", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
  await deleteDataset(5, 7);
  expect(spy).toHaveBeenCalledWith("/api/projects/5/datasets/7", expect.objectContaining({ method: "DELETE", credentials: "include" }));
});

test("exportUrl builds a pptx url with filters", () => {
  expect(exportUrl(7, "pptx", { from: "2026-05-01" })).toBe("/api/projects/7/export.pptx?from=2026-05-01");
});

import { listLlmKeys, setLlmKey, deleteLlmKey, testLlmKey } from "./api";

test("listLlmKeys GETs the settings endpoint", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await listLlmKeys();
  expect(spy).toHaveBeenCalledWith("/api/settings/llm-keys", expect.objectContaining({ credentials: "include" }));
});

test("setLlmKey PUTs the key", async () => {
  const fake = { provider: "anthropic", label: "Anthropic (Claude)", configured: true, source: "db", hint: "…7890", updated_at: null };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const st = await setLlmKey("anthropic", "sk-ant-1234567890");
  expect(st.configured).toBe(true);
  expect(spy).toHaveBeenCalledWith("/api/settings/llm-keys/anthropic", expect.objectContaining({ method: "PUT", credentials: "include" }));
});

test("deleteLlmKey DELETEs", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
  await deleteLlmKey("openai");
  expect(spy).toHaveBeenCalledWith("/api/settings/llm-keys/openai", expect.objectContaining({ method: "DELETE", credentials: "include" }));
});

test("testLlmKey POSTs to the test endpoint", async () => {
  const res = { ok: false, code: "invalid", message: "Chiave rifiutata.", at: "2026-10-26T09:13:00" };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(res), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await testLlmKey("gemini");
  expect(out).toEqual(res);
  expect(spy).toHaveBeenCalledWith("/api/settings/llm-keys/gemini/test", expect.objectContaining({ method: "POST", credentials: "include" }));
});

import { verifyLlmKey } from "./api";

test("verifyLlmKey POSTs to the verify endpoint and returns the key state", async () => {
  const st = { provider: "openrouter", label: "OpenRouter", configured: true, source: "db", hint: "…a1b2", updated_at: null, format_ok: true, same_as: [],
    auth: { ok: true, code: "ok", message: "Chiave valida.", at: "2026-10-26T09:12:04", credit_usd: 12.5 }, request: null };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(st), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await verifyLlmKey("openrouter");
  expect(out.auth?.credit_usd).toBe(12.5);
  expect(spy).toHaveBeenCalledWith("/api/settings/llm-keys/openrouter/verify", expect.objectContaining({ method: "POST", credentials: "include" }));
});

test("key calls: a 422 brings the server sentence", async () => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
    new Response(JSON.stringify({ detail: "Nessuna chiave configurata per questo provider." }), { status: 422, headers: { "Content-Type": "application/json" } }));
  await expect(verifyLlmKey("gemini")).rejects.toThrow("Nessuna chiave configurata");
  await expect(testLlmKey("gemini")).rejects.toThrow("Nessuna chiave configurata");
  await expect(setLlmKey("gemini", "x")).rejects.toThrow("Nessuna chiave configurata");
});

import { getThemeMentions } from "./api";

test("getThemeMentions GETs the theme mentions endpoint with filters", async () => {
  const fake = { theme_id: "energia", theme_name: "Energia", total: 3, mentions: [] };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await getThemeMentions(7, "energia", { channel: "x" });
  expect(out.total).toBe(3);
  expect(spy).toHaveBeenCalledWith("/api/projects/7/themes/energia/mentions?channel=x", expect.objectContaining({ credentials: "include" }));
});

test("getAnalyticsSummary includes exclude_spam=false when disabled", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({}), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await getAnalyticsSummary(1, { exclude_spam: false });
  expect(spy.mock.calls[0][0]).toContain("exclude_spam=false");
  expect(spy).toHaveBeenCalledWith(expect.stringContaining("exclude_spam=false"), expect.objectContaining({ credentials: "include" }));
});

test("getAnalyticsSummary includes exclude_duplicates=false when disabled", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({}), { status: 200, headers: { "Content-Type": "application/json" } }));
  await getAnalyticsSummary(1, { exclude_duplicates: false });
  expect(spy.mock.calls[0][0]).toContain("exclude_duplicates=false");
});

import { fetchPeakSummary } from "./api";

test("fetchPeakSummary GETs the peak-summary endpoint with week_start + filters", async () => {
  const fake = { week_start: "2026-01-05", theme: "Colazione", summary: "Si parla di colazione." };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await fetchPeakSummary(1, "2026-01-05", { channel: "x" });
  expect(out.summary).toBe("Si parla di colazione.");
  const url = spy.mock.calls[0][0] as string;
  expect(url).toContain("/api/projects/1/analytics/peak-summary");
  expect(url).toContain("channel=x");
  expect(url).toContain("week_start=2026-01-05");
  expect(spy).toHaveBeenCalledWith(expect.any(String), expect.objectContaining({ credentials: "include" }));
});

test("fetchPeakSummary works without filters (week_start uses ? separator) and forwards model", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ week_start: "2026-01-05", theme: null, summary: "ok" }),
      { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await fetchPeakSummary(2, "2026-01-05", {}, "openai/gpt-4o");
  const url = spy.mock.calls[0][0] as string;
  expect(url).toContain("/api/projects/2/analytics/peak-summary?week_start=2026-01-05");
  expect(url).toContain("model=openai%2Fgpt-4o");
});

import { fetchThemeNetwork } from "./api";

test("fetchThemeNetwork omits subnodes by default and adds subnodes=1 when requested", async () => {
  const fake = { nodes: [], edges: [], stats: { classified: 0, multi_theme: 0, cross_theme_pct: 0, isolated: [] },
                 needs_generation: false, subnodes: [], subedges: [] };
  const spy = vi.spyOn(globalThis, "fetch").mockImplementation(() =>
    Promise.resolve(new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } })),
  );
  await fetchThemeNetwork(9, {});
  expect(spy.mock.calls[0][0]).toBe("/api/projects/9/analytics/theme-network");
  await fetchThemeNetwork(9, {}, true);
  expect(spy.mock.calls[1][0]).toBe("/api/projects/9/analytics/theme-network?subnodes=1");
  await fetchThemeNetwork(9, { channel: "x" }, true);
  expect(spy.mock.calls[2][0]).toBe("/api/projects/9/analytics/theme-network?channel=x&subnodes=1");
});

import { login, getMe } from "./api";
import type { Me } from "./api";

test("login POSTs credentials and returns ok", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ ok: true }), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const result = await login("user@example.com", "secret");
  expect(result.ok).toBe(true);
  expect(spy).toHaveBeenCalledWith("/api/auth/login", expect.objectContaining({ method: "POST", credentials: "include" }));
});

test("getMe fetches the current user and org", async () => {
  const fake: Me = {
    user: { id: 1, email: "user@example.com", name: "Alice", role: "owner" },
    org: { id: 1, name: "Acme" },
  };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const result = await getMe();
  expect(result.user.email).toBe("user@example.com");
  expect(result.org.name).toBe("Acme");
  expect(spy).toHaveBeenCalledWith("/api/auth/me", expect.objectContaining({ credentials: "include" }));
});

test("fetchPeakSummary includes polarity when provided", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ week_start: "2026-01-05", theme: null, summary: "ok" }),
      { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await fetchPeakSummary(3, "2026-01-05", {}, undefined, "negative");
  expect(spy.mock.calls[0][0] as string).toContain("polarity=negative");
});

import { fetchInteractionPeak, fetchSentimentPeak } from "./api";

test("fetchSentimentPeak builds URL with week_start, polarity and filters", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ week_start: "2026-02-02", polarity: "negative", top_post: null, theme: null, subtheme: null }),
      { status: 200 }),
  );
  await fetchSentimentPeak(7, "2026-02-02", "negative", { channel: "x" });
  const url = String(spy.mock.calls[0][0]);
  expect(url).toContain("/projects/7/analytics/sentiment-peak");
  expect(url).toContain("channel=x");
  expect(url).toContain("week_start=2026-02-02");
  expect(url).toContain("polarity=negative");
  spy.mockRestore();
});

test("fetchInteractionPeak builds the interaction-peak URL with week_start + filters", async () => {
  const fake = { week_start: "2026-01-05", total: 0, likes: 0, comments: 0, shares: 0, top_post: null, theme: null, subtheme: null };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await fetchInteractionPeak(3, "2026-01-05", { channel: "x" });
  const url = spy.mock.calls[0][0] as string;
  expect(url).toContain("/api/projects/3/analytics/interaction-peak");
  expect(url).toContain("channel=x");
  expect(url).toContain("week_start=2026-01-05");
});

import { fetchIndexPeak } from "./api";

test("fetchIndexPeak builds the index-peak URL with index, date, driver and filters", async () => {
  const fake = { week_start: "2026-01-05", index: "reputational", date: "2026-01-07", polarity: "negative", top_post: null, theme: null, subtheme: null, n_posts: 0 };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await fetchIndexPeak(3, "reputational", "2026-01-07", { channel: "x" }, "negative");
  const url = spy.mock.calls[0][0] as string;
  expect(url).toContain("/api/projects/3/analytics/index-peak");
  expect(url).toContain("channel=x");
  expect(url).toContain("index=reputational");
  expect(url).toContain("date=2026-01-07");
  expect(url).toContain("driver=negative");
});

import { fetchMomentum } from "./api";

test("fetchMomentum builds URL with filters", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ kpis: [], movers: { rising: [], falling: [] }, needs_generation: true }),
      { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await fetchMomentum(7, { channel: "x" });
  const url = String(spy.mock.calls[0][0]);
  expect(url).toContain("/projects/7/analytics/momentum");
  expect(url).toContain("channel=x");
  spy.mockRestore();
});

import { fetchEntities } from "./api";

test("fetchEntities builds URL with filters", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ hashtags: [], mentions: [] }),
      { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await fetchEntities(7, { channel: "x" });
  const url = String(spy.mock.calls[0][0]);
  expect(url).toContain("/projects/7/analytics/entities");
  expect(url).toContain("channel=x");
  spy.mockRestore();
});

import { fetchBrandComparison } from "./api";

test("qs includes brand filter", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ hashtags: [], mentions: [] }),
      { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const { fetchEntities } = await import("./api");
  await fetchEntities(7, { channel: "x", brand: "ADM" });
  const url = String(spy.mock.calls[0][0]);
  expect(url).toContain("brand=ADM");
  expect(url).toContain("channel=x");
  spy.mockRestore();
});

test("fetchBrandComparison builds URL and unwraps brands", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ brands: [{ brand: "ADM", volume: 2 }] }),
      { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await fetchBrandComparison(7, { from: "2026-01-01" });
  const url = String(spy.mock.calls[0][0]);
  expect(url).toContain("/projects/7/analytics/brand-comparison");
  expect(url).toContain("from=2026-01-01");
  expect(out[0].brand).toBe("ADM");
  spy.mockRestore();
});

import { getSentimentEnrichStatus, startSentimentEnrich } from "./api";

test("getSentimentEnrichStatus fetches status endpoint and returns the payload", async () => {
  const fake = { status: "running", total: 175, done: 40, failed: 2, remaining: 133 };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await getSentimentEnrichStatus(9);
  const url = String(spy.mock.calls[0][0]);
  expect(url).toContain("/api/projects/9/sentiment/enrich/status");
  expect(spy).toHaveBeenCalledWith(url, expect.objectContaining({ credentials: "include" }));
  expect(out).toEqual(fake);
  spy.mockRestore();
});

test("startSentimentEnrich posts to the enrich endpoint and returns total", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ total: 175 }), { status: 202, headers: { "Content-Type": "application/json" } }),
  );
  const out = await startSentimentEnrich(9);
  const url = String(spy.mock.calls[0][0]);
  expect(url).toContain("/api/projects/9/sentiment/enrich");
  expect(spy).toHaveBeenCalledWith(url, expect.objectContaining({ method: "POST", credentials: "include" }));
  expect(out.total).toBe(175);
  spy.mockRestore();
});

import { getAgeStatus, startAgeEstimate } from "./api";

test("getAgeStatus fetches status endpoint and returns the payload", async () => {
  const fake = { status: "running", total: 175, done: 40, remaining: 135 };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await getAgeStatus(9);
  const url = String(spy.mock.calls[0][0]);
  expect(url).toContain("/api/projects/9/age/status");
  expect(spy).toHaveBeenCalledWith(url, expect.objectContaining({ credentials: "include" }));
  expect(out).toEqual(fake);
  spy.mockRestore();
});

test("startAgeEstimate posts to age/estimate", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ total: 3 }), { status: 202 }));
  const r = await startAgeEstimate(42);
  expect(r.total).toBe(3);
  expect(spy).toHaveBeenCalledWith(expect.stringContaining("/projects/42/age/estimate"), expect.objectContaining({ method: "POST" }));
  spy.mockRestore();
});

test("startAgeRefine posts to age/refine with top_n", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ total: 5 }), { status: 202 }));
  const { startAgeRefine } = await import("./api");
  const r = await startAgeRefine(7, 50);
  expect(r.total).toBe(5);
  expect(spy).toHaveBeenCalledWith(expect.stringContaining("/projects/7/age/refine?top_n=50"), expect.objectContaining({ method: "POST" }));
  spy.mockRestore();
});

test("reptechQuery repeats multi-value keys and skips empty", async () => {
  const { reptechQuery } = await import("./api");
  expect(reptechQuery({})).toBe("");
  expect(reptechQuery({ period: "2026-05", entities: ["xyz", "abc"], sentiments: ["negativo"], score_min: -1 },
    { kind: "posts", limit: 20, offset: undefined }))
    .toBe("period=2026-05&entities=xyz&entities=abc&sentiments=negativo&score_min=-1&kind=posts&limit=20");
});

test("listReptechMentions reads rows and total", async () => {
  const { listReptechMentions } = await import("./api");
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify([{ id: 1 }]), { status: 200, headers: { "X-Total-Count": "42" } }),
  );
  const res = await listReptechMentions(3, { entities: ["xyz"] }, "interlocutions", 10, 20);
  expect(res.total).toBe(42);
  expect(spy).toHaveBeenCalledWith("/api/projects/3/reptech/mentions?entities=xyz&kind=interlocutions&limit=10&offset=20",
    expect.objectContaining({ credentials: "include" }));
});

test("createProject sends the kind", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}", { status: 201 }));
  await createProject("RT", undefined, "reptech");
  expect(JSON.parse((spy.mock.calls[0][1] as RequestInit).body as string)).toEqual({ name: "RT", description: null, kind: "reptech" });
});

import { setAiEnabled } from "./api";

test("setAiEnabled sends the field the server expects (ai_enabled) to PUT /ai/settings", async () => {
  const status = { enabled: true, has_provider: true, providers: ["openrouter"], can_manage: true };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(status), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await setAiEnabled(true);
  expect(out.enabled).toBe(true);
  const [url, init] = spy.mock.calls[0] as [string, RequestInit];
  expect(url).toBe("/api/ai/settings");
  expect(init.method).toBe("PUT");
  expect(JSON.parse(String(init.body))).toEqual({ ai_enabled: true });
});

import { estimateAi, setAiCap, setAiPrice, deleteAiPrice, listAiPrices, getAiUsageSummary } from "./api";

function mockJson(body: unknown, status = 200) {
  // a fresh Response per call: a body can be read only once
  return vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
}

test("setAiCap sends exactly monthly_cap_eur and cap_mode to PUT /ai/settings (null = no cap)", async () => {
  const spy = mockJson({ enabled: true, has_provider: true, providers: [], can_manage: true });
  await setAiCap(12.5, "block");
  const [url, init] = spy.mock.calls[0] as [string, RequestInit];
  expect(url).toBe("/api/ai/settings");
  expect(init.method).toBe("PUT");
  expect(JSON.parse(String(init.body))).toEqual({ monthly_cap_eur: 12.5, cap_mode: "block" });
  await setAiCap(null, "warn");
  expect(JSON.parse(String((spy.mock.calls[1] as [string, RequestInit])[1].body))).toEqual({ monthly_cap_eur: null, cap_mode: "warn" });
});

test("estimateAi posts feature, model and params to the project estimate route", async () => {
  const spy = mockJson({ feature: "themes", calls: 1 });
  await estimateAi(7, "themes", { exclude_spam: false }, "openai/gpt-4o-mini");
  const [url, init] = spy.mock.calls[0] as [string, RequestInit];
  expect(url).toBe("/api/projects/7/ai/estimate");
  expect(init.method).toBe("POST");
  expect(JSON.parse(String(init.body))).toEqual({ feature: "themes", model: "openai/gpt-4o-mini", params: { exclude_spam: false } });
});

test("estimateAi without a model sends model null; a 409 becomes an AiError with the server sentence", async () => {
  const spy = mockJson({ detail: "L'AI è spenta per la tua organizzazione.", code: "ai_disabled" }, 409);
  await expect(estimateAi(7, "sentiment", {})).rejects.toMatchObject({ name: "AiError", code: "ai_disabled", message: "L'AI è spenta per la tua organizzazione." });
  expect(JSON.parse(String((spy.mock.calls[0] as [string, RequestInit])[1].body))).toEqual({ feature: "sentiment", model: null, params: {} });
});

test("price and usage calls hit the right routes", async () => {
  const spy = mockJson([]);
  await listAiPrices();
  expect(spy.mock.calls[0][0]).toBe("/api/ai/prices");
  await getAiUsageSummary("2026-10");
  expect(spy.mock.calls[1][0]).toBe("/api/ai/usage/summary?month=2026-10");
  await getAiUsageSummary();
  expect(spy.mock.calls[2][0]).toBe("/api/ai/usage/summary");
  await setAiPrice("openrouter/deepseek/deepseek-chat", 0.3, 1.1);
  const [url, init] = spy.mock.calls[3] as [string, RequestInit];
  expect(url).toBe("/api/ai/prices/openrouter/deepseek/deepseek-chat");
  expect(init.method).toBe("PUT");
  expect(JSON.parse(String(init.body))).toEqual({ input_eur_per_mtok: 0.3, output_eur_per_mtok: 1.1 });
  await deleteAiPrice("openai/gpt-4o-mini");
  const [durl, dinit] = spy.mock.calls[4] as [string, RequestInit];
  expect(durl).toBe("/api/ai/prices/openai/gpt-4o-mini");
  expect(dinit.method).toBe("DELETE");
});

test("price routes URL-encode each segment of the model id (slashes kept)", async () => {
  const spy = mockJson({});
  await setAiPrice("acme/my model?x", 1, 2);
  expect(spy.mock.calls[0][0]).toBe("/api/ai/prices/acme/my%20model%3Fx");
  await deleteAiPrice("acme/my model?x");
  expect(spy.mock.calls[1][0]).toBe("/api/ai/prices/acme/my%20model%3Fx");
});

// --- Temi manuali (F3) ---
import { saveManualThemes, previewManualThemes, suggestThemeKeywords, getThemesStatus, ThemeValidationError } from "./api";

const jsonRes = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

test("saveManualThemes PUTs {themes} as JSON", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonRes({ tax_id: 5, themes: [], warnings: [], rebuilding: true }));
  const res = await saveManualThemes(3, [{ id: "a", name: "A", keywords: ["alfa"] }]);
  expect(res.rebuilding).toBe(true);
  const [url, init] = spy.mock.calls[0] as [string, RequestInit];
  expect(url).toBe("/api/projects/3/themes/manual");
  expect(init.method).toBe("PUT");
  expect(init.credentials).toBe("include");
  expect(JSON.parse(init.body as string)).toEqual({ themes: [{ id: "a", name: "A", keywords: ["alfa"] }] });
});

test("previewManualThemes POSTs to /manual/preview", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonRes({ total: 10, classified: 4, pct: 40, themes: [], warnings: [], sample_size: 10, exact: true }));
  const res = await previewManualThemes(3, [{ name: "B", keywords: ["beta"] }]);
  expect(res.pct).toBe(40);
  const [url, init] = spy.mock.calls[0] as [string, RequestInit];
  expect(url).toBe("/api/projects/3/themes/manual/preview");
  expect(init.method).toBe("POST");
  expect(JSON.parse(init.body as string)).toEqual({ themes: [{ name: "B", keywords: ["beta"] }] });
});

test("suggestThemeKeywords encodes seed, theme_id and limit", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async () => jsonRes({ terms: [], sample_size: 0, exact: true }));
  await suggestThemeKeywords(3, { seed: ["c++", "città & co"], themeId: "a b", limit: 12 });
  expect(spy.mock.calls[0][0]).toBe(
    "/api/projects/3/themes/suggest-keywords?seed=c%2B%2B%2Ccitt%C3%A0%20%26%20co&theme_id=a%20b&limit=12");
  await suggestThemeKeywords(3);
  expect(spy.mock.calls[1][0]).toBe("/api/projects/3/themes/suggest-keywords");
});

test("getThemesStatus GETs the status endpoint", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonRes({ has_taxonomy: true, source: "manual", store_valid: false, rebuilding: true }));
  const res = await getThemesStatus(3);
  expect(res.rebuilding).toBe(true);
  expect(spy.mock.calls[0][0]).toBe("/api/projects/3/themes/status");
});

test("a 422 exposes the structured errors", async () => {
  const errors = [{ theme: 1, keyword: "ab", code: "keyword_too_short", text: "«ab» è troppo corta" }];
  vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonRes({ detail: { message: "Temi non validi", errors } }, 422));
  const err = await saveManualThemes(3, []).catch((e) => e);
  expect(err).toBeInstanceOf(ThemeValidationError);
  expect(err.errors).toEqual(errors);
  expect(err.message).toBe("Temi non validi");
});

test("other failures fall back to a generic message or a string detail", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonRes({}, 500));
  await expect(previewManualThemes(3, [])).rejects.toThrow("previewManualThemes failed: 500");
  vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonRes({ detail: "Progetto non trovato" }, 404));
  await expect(suggestThemeKeywords(3)).rejects.toThrow("Progetto non trovato");
});

test("getLensOwners reads the light owners endpoint and tolerates a missing list", async () => {
  const { getLensOwners } = await import("./api");
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ owners: [{ k: "veralab", n: "veralab", c: 2235 }] }), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  expect(await getLensOwners(9)).toEqual([{ k: "veralab", n: "veralab", c: 2235 }]);
  expect(spy).toHaveBeenCalledWith("/api/projects/9/lens/owners", expect.objectContaining({ credentials: "include" }));
  spy.mockResolvedValue(new Response(JSON.stringify({}), { status: 200, headers: { "Content-Type": "application/json" } }));
  expect(await getLensOwners(9)).toEqual([]);
  spy.mockResolvedValue(new Response("x", { status: 500 }));
  await expect(getLensOwners(9)).rejects.toThrow("getLensOwners failed: 500");
});

test("discoverThemes POSTs to /themes/discover and passes only the non-default filters", async () => {
  const { discoverThemes } = await import("./api");
  const body = { sample: 120, exact: true, themes: [{ name: "Prezzi", keywords: ["costo"], coverage: 30, subthemes: [] }], coverage_total: 30, method: "statistical" };
  const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async () => jsonRes(body));
  const res = await discoverThemes(4);
  expect(res.themes[0].name).toBe("Prezzi");
  const [url, init] = spy.mock.calls[0] as [string, RequestInit];
  expect(url).toBe("/api/projects/4/themes/discover");
  expect(init.method).toBe("POST");
  expect(init.credentials).toBe("include");
  await discoverThemes(4, { exclude_spam: false, exclude_duplicates: true });
  expect(spy.mock.calls[1][0]).toBe("/api/projects/4/themes/discover?exclude_spam=false");
  await discoverThemes(4, { exclude_spam: false, exclude_duplicates: false });
  expect(spy.mock.calls[2][0]).toBe("/api/projects/4/themes/discover?exclude_spam=false&exclude_duplicates=false");
});

test("discoverThemes surfaces the server message", async () => {
  const { discoverThemes } = await import("./api");
  vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonRes({ detail: "Progetto non trovato" }, 404));
  await expect(discoverThemes(4)).rejects.toThrow("Progetto non trovato");
});

test("discoverBrands POSTs to /brands/discover; 403 gives an Italian message", async () => {
  const { discoverBrands } = await import("./api");
  const body = { sample: 50, exact: true, brands: [{ name: "Eni", keywords: ["Eni"], mentions: 12, channels: 3 }], method: "statistical" };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonRes(body));
  const res = await discoverBrands(7, { exclude_duplicates: false });
  expect(res.brands[0].mentions).toBe(12);
  const [url, init] = spy.mock.calls[0] as [string, RequestInit];
  expect(url).toBe("/api/projects/7/brands/discover?exclude_duplicates=false");
  expect(init.method).toBe("POST");
  spy.mockResolvedValue(jsonRes({ detail: "Forbidden" }, 403));
  await expect(discoverBrands(7)).rejects.toThrow("Solo un amministratore");
  spy.mockResolvedValue(jsonRes({}, 500));
  await expect(discoverBrands(7)).rejects.toThrow("discoverBrands failed: 500");
});
