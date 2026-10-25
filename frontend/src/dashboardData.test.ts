import { expect, test } from "vitest";
import { readFileSync } from "node:fs";
import { sentimentChartData } from "./dashboardData";
import type { AnalyticsSummary } from "./api";

test("sentimentChartData maps and drops empty slices", () => {
  const s = { sentiment_breakdown: { positive: 2, neutral: 0, negative: 1, unknown: 0 } } as AnalyticsSummary;
  const data = sentimentChartData(s);
  expect(data).toEqual([
    { name: "Positivo", value: 2 },
    { name: "Negativo", value: 1 },
  ]);
});

test("dashboard does not eager-load the word cloud", () => {
  const source = readFileSync(new URL("./components/dashboard/Dashboard.tsx", import.meta.url), "utf8");
  expect(source).not.toContain("getWordCloud");
  expect(source).toContain("<WordCloud projectId={projectId} filters={filters}");
});

test("dashboard loads the summary in lite mode and defers audience details", () => {
  const source = readFileSync(new URL("./components/dashboard/Dashboard.tsx", import.meta.url), "utf8");
  expect(source).toContain("getAnalyticsOverview(projectId, filters)");
  expect(source).toContain("getAnalyticsSummary(projectId, filters, { lite: true })");
  expect(source).toContain("<AudienceDetails projectId={projectId} filters={filters}");
  expect(source).not.toContain("summary.top_authors_enriched");
  expect(source).not.toContain("summary.top_influencers");
});

test("word cloud layout library is loaded on demand", () => {
  const source = readFileSync(new URL("./components/dashboard/WordCloud.tsx", import.meta.url), "utf8");
  expect(source).not.toContain('import cloud from "d3-cloud"');
  expect(source).toContain('import("d3-cloud")');
});

test("index settings fetches config only after opening", () => {
  const source = readFileSync(new URL("./components/dashboard/IndexSettings.tsx", import.meta.url), "utf8");
  expect(source).toContain("const [open, setOpen] = useState(false)");
  expect(source).toContain("if (!open)");
  expect(source).toContain("Modifica impostazioni");
});

test("app code-splits heavy sections", () => {
  const source = readFileSync(new URL("./App.tsx", import.meta.url), "utf8");
  expect(source).toContain('lazy(() => import("@/components/dashboard/Dashboard")');
  // Temi now lives in the lens workspace; its section still loads the panel lazily
  const temi = readFileSync(new URL("./components/lens/sections/TemiSection.tsx", import.meta.url), "utf8");
  expect(temi).toContain('lazy(() => import("@/components/themes/ThemesPanel")');
  expect(source).not.toContain('import { Dashboard } from "@/components/dashboard/Dashboard"');
  expect(source).not.toContain('import { ThemesPanel } from "@/components/themes/ThemesPanel"');
});

test("peak details are not auto-loaded on dashboard render", () => {
  const interactions = readFileSync(new URL("./components/dashboard/InteractionsOverTime.tsx", import.meta.url), "utf8");
  const sentiment = readFileSync(new URL("./components/dashboard/SentimentOverTime.tsx", import.meta.url), "utf8");

  expect(interactions).not.toContain("useEffect");
  expect(interactions).toContain("Mostra post del picco");
  expect(sentiment).not.toContain("useEffect");
  expect(sentiment).toContain("Mostra post rappresentativo");
});
