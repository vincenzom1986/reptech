import { describe, expect, it } from "vitest";
import type { RdiOption } from "@/api";
import { closeTopics, requiredAncestors, toggleClosed, topicRows } from "./reviewKeys";

/** Mutui ← Surroga (propaga) ← Tasso surroga (propaga); Carte ← Frodi carte (non propaga); altri senza padre. */
const OPTS: RdiOption[] = [
  { value: "Mutui", label: "Mutui", parent: null, propagate: false },
  { value: "Surroga", label: "Surroga", parent: "Mutui", propagate: true },
  { value: "Tasso surroga", label: "Tasso surroga", parent: "Surroga", propagate: true },
  { value: "Carte", label: "Carte", parent: null, propagate: false },
  { value: "Frodi carte", label: "Frodi carte", parent: "Carte", propagate: false },
  { value: "Conti", label: "Conti", parent: null }, { value: "Prestiti", label: "Prestiti", parent: null },
  { value: "App", label: "App", parent: null },
];

describe("topic: chiusura parent_is_a come Taxonomy.close del backend", () => {
  it("genitori obbligatori risalendo finché la catena propaga", () => {
    expect(requiredAncestors(OPTS, "Tasso surroga")).toEqual(["Surroga", "Mutui"]);
    expect(requiredAncestors(OPTS, "Surroga")).toEqual(["Mutui"]);
    expect(requiredAncestors(OPTS, "Frodi carte")).toEqual([]);
    expect(requiredAncestors(OPTS, "Ignoto")).toEqual([]);
  });
  it("chiusura senza duplicati, nell'ordine della tassonomia", () => {
    expect(closeTopics(OPTS, ["Tasso surroga", "Carte"])).toEqual(["Mutui", "Surroga", "Tasso surroga", "Carte"]);
    expect(closeTopics(OPTS, ["Frodi carte"])).toEqual(["Frodi carte"]);
    expect(closeTopics(OPTS, [])).toEqual([]);
  });
  it("attiva/disattiva: aggiunge i padri, non toglie un padre richiesto, non supera 5 con i padri", () => {
    expect(toggleClosed(OPTS, [], "Tasso surroga")).toEqual(["Mutui", "Surroga", "Tasso surroga"]);
    expect(toggleClosed(OPTS, ["Mutui", "Surroga"], "Mutui")).toEqual(["Mutui", "Surroga"]);         // richiesto da Surroga
    expect(toggleClosed(OPTS, ["Mutui", "Surroga"], "Surroga")).toEqual(["Mutui"]);
    expect(toggleClosed(OPTS, ["Carte", "Conti", "Prestiti"], "Tasso surroga")).toEqual(["Carte", "Conti", "Prestiti"]); // 3 + 3 > 5
    expect(toggleClosed(OPTS, ["Carte", "Conti", "Prestiti"], "Surroga")).toEqual(["Mutui", "Surroga", "Carte", "Conti", "Prestiti"]);
    expect(toggleClosed(OPTS, ["Mutui", "Carte", "Conti", "Prestiti", "App"], "Frodi carte")).toEqual(["Mutui", "Carte", "Conti", "Prestiti", "App"]);
  });
  it("righe: spuntate, padri bloccati con il motivo, figli con un testo chiaro", () => {
    const rows = topicRows(OPTS, ["Mutui", "Surroga", "Carte"]);              // il valore arriva già chiuso dal server
    const by = Object.fromEntries(rows.map((r) => [r.value, r]));
    expect(rows.map((r) => r.value)).toEqual(OPTS.map((o) => o.value));
    expect(by.Mutui).toEqual({ value: "Mutui", label: "Mutui", child: false, checked: true, locked: true, disabled: true,
      reason: "aggiunto perché c'è Surroga", hint: null });
    expect(by.Surroga).toEqual({ value: "Surroga", label: "Surroga", child: true, checked: true, locked: false, disabled: false,
      reason: null, hint: "sotto Mutui · sceglierlo aggiunge anche Mutui" });
    expect(by["Tasso surroga"].hint).toBe("sotto Surroga · sceglierlo aggiunge anche Surroga e Mutui");
    expect(by["Frodi carte"]).toMatchObject({ checked: false, disabled: false, hint: "sotto Carte" });
  });
  it("righe al limite: chi porterebbe oltre 5 (anche per i padri) è disattivato e dice perché", () => {
    const four = topicRows(OPTS, ["Carte", "Frodi carte", "Conti", "Prestiti"]);
    const by4 = Object.fromEntries(four.map((r) => [r.value, r]));
    expect(by4.Surroga).toMatchObject({ disabled: true, reason: "Con i topic padre obbligatori (Mutui) si supererebbero i 5 topic" });
    expect(by4.App).toMatchObject({ disabled: false, reason: null });
    const five = topicRows(OPTS, ["Carte", "Frodi carte", "Conti", "Prestiti", "App"]);
    expect(five.find((r) => r.value === "Mutui")).toMatchObject({ disabled: true, reason: "Massimo 5 topic: togline uno per sceglierne un altro" });
    expect(five.find((r) => r.value === "App")).toMatchObject({ checked: true, disabled: false });
    expect(five.filter((r) => r.disabled).map((r) => r.value)).toEqual(["Mutui", "Surroga", "Tasso surroga"]);
  });
});
