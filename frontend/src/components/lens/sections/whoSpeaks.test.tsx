import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { WhoState } from "./WhoSpeaksCard";
import { WHO_GROUP_NOTE, WhoSpeaksView } from "./WhoSpeaksCard";
import { AGE_RESULT_WHERE } from "@/components/AgeEstimateCard";

const ready = (age: Partial<{ known: number; eligible: number; total: number; llm_count: number }>, gender: Partial<{ known: number; eligible: number; total: number }>): WhoState => ({
  status: "ready",
  data: {
    age_breakdown: { items: [{ label: "25-34", volume: 60 }, { label: "18-24", volume: 30 }], known: 90, eligible: 100, total: 120, avg_confidence: 0.5, llm_count: 0, ...age },
    gender_breakdown: { items: [{ label: "Donna", volume: 40 }, { label: "Uomo", volume: 30 }], known: 70, eligible: 100, total: 120, ...gender },
  },
});
const html = (state: WhoState, ignored: string[] = []) => renderToStaticMarkup(<WhoSpeaksView state={state} ignored={ignored} onRetry={() => {}} />);

describe("Chi parla", () => {
  it("enough data: h2 title, h3 per panel, bars, coverage in mention, group-estimate note", () => {
    const h = html(ready({}, {}));
    expect(h).toContain("<h2");
    expect(h).toContain(">Chi parla</h2>");
    expect(h).toContain(">Fascia d&#x27;età</h3>");
    expect(h).toContain(">Genere</h3>");
    expect(h).toContain("25-34");
    expect(h).toContain("Donna");
    expect(h).toContain("Copertura: 90% delle 100 mention di autori social");
    expect(h).toContain("20 mention sono fonti web/news");
    expect(h).toContain(WHO_GROUP_NOTE.replace(/'/g, "&#x27;"));
    expect(h).not.toContain("stimata con AI");
    expect(h).not.toMatch(/LLM/);
    // no Card shell and no "?" tooltip button inside the lens card
    expect(h).not.toContain('aria-label="Info"');
  });
  it("AI count in the note when some ages come from the AI", () => {
    expect(html(ready({ llm_count: 1234 }, {}))).toContain("1.234 mention hanno l&#x27;età stimata con AI.");
  });
  it("below 15% coverage: honest state instead of the bars", () => {
    const h = html(ready({ known: 10, eligible: 100 }, { known: 3, eligible: 100 }));
    expect(h).toContain("Età presente solo per il 10% delle 100 mention di autori social: non abbastanza per una stima.");
    expect(h).toContain("Genere presente solo per il 3% delle 100 mention di autori social: non abbastanza per una stima.");
    expect(h).not.toContain("25-34");
    expect(h).not.toContain("Donna");
  });
  it("no social authors at all", () => {
    expect(html(ready({ known: 0, eligible: 0 }, { known: 0, eligible: 0 }))).toContain("Nessun autore social nel periodo.");
  });
  it("loading and error states are readable", () => {
    expect(html({ status: "loading" })).toContain('role="status"');
    expect(html({ status: "loading" })).toContain("Carico età e genere degli autori…");
    const e = html({ status: "error" });
    expect(e).toContain('role="alert"');
    expect(e).toContain("non disponibili in questo momento");
    expect(e).toContain(">Riprova</button>");
  });
  it("filters the server cannot apply are named in the note", () => {
    expect(html(ready({}, {}), ["Tema"])).toContain("Il filtro Tema non si applica a questa scheda");
  });
  it("the Dati page points to this card", () => {
    expect(AGE_RESULT_WHERE).toBe("Dove vedo il risultato? Conversazioni → Promoter e detractor → Chi parla");
  });
});
