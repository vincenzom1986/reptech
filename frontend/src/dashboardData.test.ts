import { expect, test } from "vitest";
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
