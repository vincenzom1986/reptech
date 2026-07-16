import { expect, test } from "vitest";
import { wrapLabel } from "./wrapLabel";

test("testo corto resta una riga", () => {
  expect(wrapLabel("Accise", 20)).toEqual(["Accise"]);
  expect(wrapLabel("Gioco d'azzardo", 20)).toEqual(["Gioco d'azzardo"]);
});

test("spezza su due righe per parole", () => {
  expect(wrapLabel("Gioco d'azzardo e regolamentazione", 18)).toEqual([
    "Gioco d'azzardo e",
    "regolamentazione",
  ]);
});

test("non scarta parole che ci starebbero sull'ultima riga (regressione)", () => {
  // Bug: dopo la penultima riga la parola successiva veniva scartata e sostituita
  // da "…" → "e export" diventava "e…". Ora la seconda riga si riempie per intero.
  expect(wrapLabel("Commercio internazionale e export", 24, 2)).toEqual([
    "Commercio internazionale",
    "e export",
  ]);
  expect(wrapLabel("Cooperazione internazionale doganale", 24, 2)).toEqual([
    "Cooperazione",
    "internazionale doganale",
  ]);
});

test("tronca con ellissi se eccede le righe consentite", () => {
  const out = wrapLabel("Cooperazione internazionale doganale globale estesa", 14, 2);
  expect(out.length).toBe(2);
  expect(out[1].endsWith("…")).toBe(true);
  out.forEach((l) => expect(l.length).toBeLessThanOrEqual(14));
});

test("parola singola piu' lunga della riga viene troncata", () => {
  expect(wrapLabel("Iperlunghissimaparolaunica", 10, 1)).toEqual(["Iperlungh…"]);
});

test("stringa vuota → nessuna riga", () => {
  expect(wrapLabel("", 10)).toEqual([]);
  expect(wrapLabel("   ", 10)).toEqual([]);
});
