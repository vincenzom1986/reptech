import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";

// The native date input shows mm/dd/yyyy in a browser set to English: every date field uses DateFieldIt (gg/mm/aaaa).
function files(dir: string): string[] {
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    return statSync(p).isDirectory() ? files(p) : /\.tsx$/.test(n) && !/\.test\.tsx$/.test(n) ? [p] : [];
  });
}
test("no <input type=\"date\"> left in the app", () => {
  const root = join(__dirname, "..");
  const bad = files(root).filter((f) => /type=["']date["']/.test(readFileSync(f, "utf8")));
  expect(bad).toEqual([]);
});
