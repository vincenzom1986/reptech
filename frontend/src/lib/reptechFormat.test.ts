import { expect, test } from "vitest";
import { anomalyText, base64ToBlob, exclusionSummary, formatMinutes, formatPct, formatScore, periodLabel, setTopicNames, topicLabel, topicSeriesLabel } from "./reptechFormat";

test("formatMinutes", () => {
  expect(formatMinutes(null)).toBe("—");
  expect(formatMinutes(45)).toBe("45 min");
  expect(formatMinutes(60)).toBe("1 h");
  expect(formatMinutes(125)).toBe("2 h 5 min");
  expect(formatMinutes(1440)).toBe("1 g");
  expect(formatMinutes(1620)).toBe("1 g 3 h");
});

test("formatPct / formatScore / labels", () => {
  expect(formatPct(null)).toBe("—");
  expect(formatPct(33.3)).toBe("33,3%");
  expect(formatScore(-0.25)).toBe("-0,25");
  expect(topicLabel("__none__")).toBe("Nessun topic");
  expect(topicLabel("app_home_banking")).toBe("app home banking");
  expect(periodLabel("2026")).toBe("2026");
  expect(periodLabel("2026-05")).toMatch(/mag/);
});

test("topicLabel uses dictionary names when known", () => {
  setTopicNames({ app: "App e home banking" });
  expect(topicLabel("app")).toBe("App e home banking");
  expect(topicLabel("mutui")).toBe("mutui");
  setTopicNames({});
});

test("topicSeriesLabel / exclusionSummary", () => {
  setTopicNames({ truffe: "Truffe e phishing" });
  expect(topicSeriesLabel("truffe")).toBe("Truffe e phishing");
  expect(topicSeriesLabel("__other__")).toBe("Altri ambiti");
  expect(topicSeriesLabel("__none__")).toBe("Nessun ambito");
  setTopicNames({});
  expect(exclusionSummary(null)).toBe("");
  expect(exclusionSummary({ duplicate: 2, roundup: 0, sponsor: 12000 })).toBe("Esclusi: 2 articoli duplicati, 12.000 post sponsorizzati");
});

test("anomalyText", () => {
  expect(anomalyText({ kind: "volume", name: "Banca XYZ", month: "2026-05", value: 6, baseline: 1.2 }))
    .toBe(`Banca XYZ: 6 articoli su tematiche di tutela a ${periodLabel("2026-05")}, contro una media di 1,2 al mese`);
  expect(anomalyText({ kind: "sentiment", name: "Banca XYZ", month: "2026-03", value: -0.8, baseline: 0.4 }))
    .toBe(`Banca XYZ: score medio degli articoli sceso a -0,80 a ${periodLabel("2026-03")} (prima 0,40)`);
});

test("base64ToBlob", async () => {
  const b = base64ToBlob(btoa("ciao"), "text/plain");
  expect(b.size).toBe(4);
  expect(await b.text()).toBe("ciao");
});
