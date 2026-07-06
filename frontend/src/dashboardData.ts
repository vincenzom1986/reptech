import { AnalyticsOverview } from "./api";

export interface SentimentSlice { name: string; value: number }

export function sentimentChartData(s: Pick<AnalyticsOverview, "sentiment_breakdown">): SentimentSlice[] {
  const b = s.sentiment_breakdown;
  return [
    { name: "Positivo", value: b.positive },
    { name: "Neutro", value: b.neutral },
    { name: "Negativo", value: b.negative },
    { name: "N/D", value: b.unknown },
  ].filter((slice) => slice.value > 0);
}
