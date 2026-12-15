import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { EngineParams } from "@/api";
import { ENGINE_PARAM_FIELDS, EngineParamsDraft, EngineParamsForm, parseAuthorTypes, parseDays } from "./EngineParamsCard";

// Niente jsdom nel progetto: si verifica il markup (etichette, messaggi, stati ARIA) con il render server.
const DEFAULTS = { response_window_days: 7, reiteration_window_days: 7, resolution_window_days: 14,
  non_private_author_types: ["business", "media"] };
const LIMITS = { response_window_days: { min: 1, max: 90 }, reiteration_window_days: { min: 1, max: 90 },
  resolution_window_days: { min: 1, max: 90 },
  non_private_author_types: { type: "list" as const, max_items: 50, max_length: 64 } };
const base: EngineParams = { params: DEFAULTS, defaults: DEFAULTS, limits: LIMITS, applied: DEFAULTS,
  pending_recalc: false, pending_reasons: [], updated_by: null, updated_at: null, editable: true };
const PARAMETRI = { id: "parametri" as const, label: "parametri modificati" };
const REGOLE = { id: "regole" as const, label: "regole del motore aggiornate" };
const noop = () => {};

function form(draft: EngineParamsDraft, data: EngineParams = base, msg: { ok: boolean; text: string } | null = null) {
  const errors = { ...Object.fromEntries(ENGINE_PARAM_FIELDS.map((f) => [f.key,
    parseDays(f.label, draft[f.key], data.limits[f.key].min, data.limits[f.key].max).error])),
    non_private_author_types: parseAuthorTypes(draft.non_private_author_types, 50, 64).error } as Record<keyof EngineParamsDraft, string | null>;
  return renderToStaticMarkup(
    <EngineParamsForm data={data} draft={draft} errors={errors} onChange={noop} onSubmit={noop} saving={false} msg={msg} />);
}
const OK: EngineParamsDraft = { response_window_days: "7", reiteration_window_days: "7", resolution_window_days: "14",
  non_private_author_types: "business\nmedia" };

describe("parseDays", () => {
  it("accetta solo interi tra minimo e massimo", () => {
    expect(parseDays("Finestra", "1", 1, 90)).toEqual({ value: 1, error: null });
    expect(parseDays("Finestra", " 90 ", 1, 90)).toEqual({ value: 90, error: null });
    for (const bad of ["0", "91", "2.5", "abc", "", "-3"]) {
      expect(parseDays("Finestra", bad, 1, 90)).toEqual({ value: null, error: "«Finestra»: inserire un numero intero tra 1 e 90." });
    }
  });
});

describe("parseAuthorTypes", () => {
  it("un valore per riga o separati da virgola, senza maiuscole, spazi né ripetizioni", () => {
    expect(parseAuthorTypes(" Business \nMEDIA, brand\n\nbusiness", 50, 64)).toEqual({ value: ["business", "media", "brand"], error: null });
    expect(parseAuthorTypes("", 50, 64)).toEqual({ value: [], error: null });       // lista vuota: la fonte non conta
    expect(parseAuthorTypes(" \n , ", 50, 64)).toEqual({ value: [], error: null });
  });
  it("troppi valori o un valore troppo lungo: errore", () => {
    const troppi = Array.from({ length: 51 }, (_, i) => `tipo${i}`).join("\n");
    expect(parseAuthorTypes(troppi, 50, 64)).toEqual({ value: null, error: "«Tipi di account non privati»: al massimo 50 valori, ciascuno di al massimo 64 caratteri." });
    expect(parseAuthorTypes("x".repeat(65), 50, 64).value).toBeNull();
    expect(parseAuthorTypes("x".repeat(64), 50, 64).error).toBeNull();
  });
});

describe("EngineParamsForm", () => {
  it("mostra la lista dei tipi di account non privati, un valore per riga, con i valori in uso", () => {
    const html = form(OK);
    expect(html).toContain('<label for="eng-non_private_author_types"');
    expect(html).toContain("Tipi di account non privati");
    expect(html.match(/<textarea /g)?.length).toBe(1);
    expect(html).toContain('name="non_private_author_types"');
    expect(html).toContain(">business\nmedia</textarea>");
    expect(html).toContain("un valore per riga");
    expect(html).toContain("In uso nei dati: business, media.");
    const vuota = form(OK, { ...base, applied: { ...DEFAULTS, non_private_author_types: [] } });
    expect(vuota).toContain("In uso nei dati: nessuno.");
  });
  it("lista non valida: messaggio annunciato e campo marcato", () => {
    const html = form({ ...OK, non_private_author_types: "x".repeat(65) });
    expect(html.match(/role="alert"/g)?.length).toBe(1);
    expect(html).toContain('id="eng-non_private_author_types-err"');
    expect(html).toContain('aria-describedby="eng-non_private_author_types-hint eng-non_private_author_types-err"');
    expect(html).toContain("«Tipi di account non privati»: al massimo 50 valori");
  });
  it("lista salvata ma non ancora applicata: l'avviso riporta i tipi in uso", () => {
    const html = form({ ...OK, non_private_author_types: "brand" },
      { ...base, params: { ...DEFAULTS, non_private_author_types: ["brand"] }, pending_recalc: true, pending_reasons: [PARAMETRI] });
    expect(html).toContain("non sono ancora applicati");
    expect(html).toContain("tipi di account non privati: business, media");
  });
  it("mostra i tre campi etichettati con i valori, i limiti e l'avviso sul ricalcolo", () => {
    const html = form(OK);
    expect(html).toContain('aria-label="Parametri del motore"');
    expect(html).toContain('<label for="eng-response_window_days"');
    expect(html).toContain("Finestra di risposta – giorni");
    expect(html).toContain("Finestra di reiterazione – giorni");
    expect(html).toContain("Finestra dell&#x27;esito – giorni");
    expect(html.match(/<input /g)?.length).toBe(3);
    expect(html).toContain('name="resolution_window_days" inputMode="numeric"');
    expect(html).toContain('value="14"');
    expect(html).toContain("Da 1 a 90; predefinito 14. In uso nei dati: 14 giorni.");
    expect(html).toContain("cambiano solo con «Ricalcola»");
    expect(html).not.toContain('role="alert"');
    expect(html).toContain(">Salva<");
  });
  it("valore non valido: messaggio annunciato e campo marcato", () => {
    const html = form({ ...OK, reiteration_window_days: "0", resolution_window_days: "abc" });
    expect(html.match(/role="alert"/g)?.length).toBe(2);
    expect(html).toContain('id="eng-reiteration_window_days-err"');
    expect(html).toContain('aria-describedby="eng-reiteration_window_days-hint eng-reiteration_window_days-err"');
    expect(html.match(/aria-invalid="true"/g)?.length).toBe(2);
    expect(html).toContain("«Finestra di reiterazione – giorni»: inserire un numero intero tra 1 e 90.");
  });
  it("valori salvati ma non ancora applicati: avviso che serve «Ricalcola» con i valori in uso", () => {
    const saved = { ...DEFAULTS, reiteration_window_days: 3 };
    const html = form({ ...OK, reiteration_window_days: "3" },
      { ...base, params: saved, pending_recalc: true, pending_reasons: [PARAMETRI], updated_by: "Anna", updated_at: "2026-12-12T10:00:00" });
    expect(html).toContain('role="status"');
    expect(html).toContain("non sono ancora applicati");
    expect(html).toContain("reiterazione 7 giorni");
    expect(html).toContain("Premi «Ricalcola»");
    expect(html).toContain('value="3"');
    expect(html).toContain("Ultima modifica di Anna");
  });
  it("dati da ricalcolare per le regole del motore: avviso con il motivo, senza parlare di valori salvati", () => {
    const html = form(OK, { ...base, pending_recalc: true, pending_reasons: [REGOLE] });
    expect(html).toContain('role="status"');
    expect(html).toContain("Dati da ricalcolare: regole del motore aggiornate.");
    expect(html).toContain("Premi «Ricalcola»");
    expect(html).not.toContain("non sono ancora applicati");
  });
  it("più motivi insieme", () => {
    const html = form(OK, { ...base, pending_recalc: true, pending_reasons: [REGOLE, PARAMETRI,
      { id: "elenco", label: "elenco account non privati modificato" }] });
    expect(html).toContain("Dati da ricalcolare: regole del motore aggiornate, parametri modificati, elenco account non privati modificato.");
    expect(html).toContain("non sono ancora applicati");
  });
  it("esito del salvataggio annunciato", () => {
    expect(form(OK, base, { ok: true, text: "Parametri salvati." })).toContain('<span role="status" class="text-xs text-pos">Parametri salvati.</span>');
    expect(form(OK, base, { ok: false, text: "Errore" })).toContain('<span role="alert"');
  });
  it("sola lettura per chi non è Supervisore: campi disattivati, niente «Salva»", () => {
    const html = form(OK, { ...base, editable: false });
    expect(html).not.toContain(">Salva<");
    expect(html.match(/disabled=""/g)?.length).toBe(4);     // tre finestre e la lista dei tipi di account
    expect(html).toContain("Solo il RepTech Supervisor può modificare i parametri.");
  });
});
