import { expect, test } from "vitest";
import { DEFAULT_BRANDING } from "./branding";
import { loginCopy } from "./loginCopy";

test("the default product says what it does and who it is for", () => {
  const c = loginCopy(DEFAULT_BRANDING);
  expect(c.headline).toBe("Trasforma gli export di Brandwatch, Sprinklr e Apify in sentiment, temi e report");
  expect(c.subtitle).toContain("social listening");
});
test("another brand never inherits the Research.Insight promise", () => {
  const c = loginCopy({ name: "RepTech", tagline: "reputazione degli enti vigilati" });
  expect(c.headline).toBe("Accedi a RepTech");
  expect(c.subtitle).toBe("reputazione degli enti vigilati");
  expect(c.headline).not.toContain("Brandwatch");
});
test("a brand without a tagline gets an empty subtitle, not a made-up one", () => {
  expect(loginCopy({ name: "Acme", tagline: "" }).subtitle).toBe("");
});
