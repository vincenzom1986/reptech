import { expect, test } from "vitest";
import { checkField } from "./fieldRules";

const T = { label: "Ricerca nei contenuti", kind: "text" as const };
const Y = { label: "Anno del report", kind: "int" as const };

test("stessi messaggi del server", () => {
  expect(checkField({ ...T, rule: { min: 2 } }, "a")).toBe("«Ricerca nei contenuti» deve contenere almeno 2 caratteri.");
  expect(checkField({ ...T, rule: { required: true } }, " ")).toBe("«Ricerca nei contenuti» è obbligatorio.");
  expect(checkField({ ...T, rule: { min: 2 } }, "")).toBeNull();
  expect(checkField({ ...T, rule: { pattern: "[a-z]+", message: "Solo lettere" } }, "abc1")).toBe("Solo lettere");
  expect(checkField({ ...T, rule: { pattern: "[a-z]+" } }, "abc")).toBeNull();
  expect(checkField({ ...Y, rule: {} }, 2025.5)).toBe("«Anno del report» deve essere un numero intero.");
  expect(checkField({ ...Y, rule: { min: 2000 } }, 1999)).toBe("«Anno del report» deve essere almeno 2000.");
  expect(checkField({ label: "Score", kind: "number", rule: { min: -1, max: 1 } }, "0,5")).toBeNull();
  expect(checkField({ label: "Score", kind: "number", rule: { min: -1, max: 1 } }, "2")).toBe("«Score» deve essere al massimo 1.");
  expect(checkField({ ...T, rule: { allowed: ["truffe", "conti"] } }, "mutui")).toBe("«Ricerca nei contenuti» deve essere uno di: truffe, conti.");
});
