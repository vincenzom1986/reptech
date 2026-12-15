import { describe, expect, it } from "vitest";
import type { RdiOption } from "@/api";
import { closeTopics, requiredAncestors, toggleClosed } from "./reviewKeys";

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
});
