import { expect, test } from "vitest";
import { formatMinutes, formatPct, formatScore, periodLabel, setTopicNames, topicLabel } from "./reptechFormat";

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
