import { describe, expect, it } from "vitest";
import { parseHelpBody } from "./helpText";

describe("parseHelpBody", () => {
  it("separa paragrafi ed elenchi", () => {
    expect(parseHelpBody("Intro riga\nsegue.\n\n- uno\n- due\n\nFine.")).toEqual([
      { kind: "p", text: "Intro riga segue." },
      { kind: "ul", items: ["uno", "due"] },
      { kind: "p", text: "Fine." },
    ]);
  });
  it("paragrafo seguito da elenco nello stesso blocco e voce su più righe", () => {
    expect(parseHelpBody("Titolo:\n- a\n  continua\n- b")).toEqual([
      { kind: "p", text: "Titolo:" },
      { kind: "ul", items: ["a continua", "b"] },
    ]);
  });
  it("testo vuoto → nessun blocco", () => {
    expect(parseHelpBody("  \n\n ")).toEqual([]);
  });
});
