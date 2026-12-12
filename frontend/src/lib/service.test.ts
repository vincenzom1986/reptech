import { describe, expect, it } from "vitest";
import { noticeMailOutcome, dateTimeIt, expiryText, importSummary, noticeFormError, noticeText, passwordProblems, samlErrorMessage, underNotice } from "./service";

describe("avvisi di manutenzione", () => {
  it("mostra inizio e fine in ora italiana", () => {
    expect(dateTimeIt("2026-12-17T21:00:00Z")).toBe("17/12/2026 alle 22:00");
    expect(dateTimeIt("2026-07-01T22:30:00Z")).toBe("02/07/2026 alle 00:30");
    expect(noticeText({ starts_at: "2026-12-17T21:00:00Z", ends_at: "2026-12-17T23:00:00Z", state: "programmato" }))
      .toBe("Manutenzione programmata: il servizio non sarà disponibile dal 17/12/2026 alle 22:00 al 18/12/2026 alle 00:00 (ora italiana).");
    expect(noticeText({ starts_at: "2026-12-17T21:00:00Z", ends_at: "2026-12-17T23:00:00Z", state: "in corso" })).toMatch(/^Manutenzione in corso/);
  });
  it("controlla le date del modulo e il preavviso di 24 ore", () => {
    const now = new Date("2026-12-12T10:00:00");
    expect(noticeFormError("", "2026-12-13T10:00", now)).toMatch(/Indica/);
    expect(noticeFormError("2026-12-14T10:00", "2026-12-14T09:00", now)).toMatch(/successiva/);
    expect(noticeFormError("2026-12-10T10:00", "2026-12-11T10:00", now)).toMatch(/già conclusa/);
    expect(noticeFormError("2026-12-14T10:00", "2026-12-14T12:00", now)).toBeNull();
    expect(underNotice("2026-12-13T09:00", now)).toBe(true);
    expect(underNotice("2026-12-13T11:00", now)).toBe(false);
  });
});

describe("e-mail ai referenti", () => {
  const base = { no_contacts: false, no_mail: false, emailed_to: 2, email_failed: [] as string[] };
  it("dice se è partita davvero", () => {
    expect(noticeMailOutcome(base)).toEqual({ ok: true, text: "E-mail inviata a 2 referenti." });
    expect(noticeMailOutcome({ ...base, emailed_to: 1, email_failed: ["x@banca.it"] })).toEqual({ ok: false, text: "E-mail inviata a 1 referente; non recapitata a: x@banca.it." });
    expect(noticeMailOutcome({ ...base, no_mail: true, emailed_to: 0 }).text).toMatch(/non è configurata/);
    expect(noticeMailOutcome({ ...base, no_contacts: true, emailed_to: 0 }).text).toMatch(/Nessun referente/);
  });
});

describe("esito dei flussi", () => {
  it("riassume solo le voci diverse da zero", () => {
    expect(importSummary({ kind: "users", outcome: "partial", counts: { created: 3, updated: 1, deactivated: 0, unchanged: 0, errors: 2 } }))
      .toBe("3 nuovi, 1 variato, 2 righe scartate");
    expect(importSummary({ kind: "roles", outcome: "ok", counts: { assigned: 1, removed: 2, unchanged: 5, errors: 0 } }))
      .toBe("1 ruolo assegnato, 2 ruoli tolti, 5 invariati");
    expect(importSummary({ kind: "users", outcome: "ok", counts: {} })).toBe("Nessuna variazione");
    expect(importSummary({ kind: "roles", outcome: "rejected", counts: { errors: 1 } })).toMatch(/respinto/);
  });
});

describe("password", () => {
  const rules = { strict: true, min_length: 15, history: 15, max_age_days: 60 };
  it("elenca le regole non rispettate", () => {
    expect(passwordProblems("corta", rules)).toEqual(["almeno 15 caratteri", "una lettera maiuscola", "una cifra", "un carattere speciale"]);
    expect(passwordProblems("Una-Password-Lunga-1!", rules)).toEqual([]);
    expect(passwordProblems("x", { ...rules, strict: false })).toEqual([]);
    expect(passwordProblems("x", undefined)).toEqual([]);
  });
  it("dice quando scade", () => {
    expect(expiryText({ days_left: 4 })).toBe("La password scade tra 4 giorni.");
    expect(expiryText({ days_left: 1 })).toBe("La password scade domani.");
    expect(expiryText({ days_left: 0 })).toBe("La password scade oggi.");
  });
});

describe("accesso federato", () => {
  it("traduce i codici di errore senza dettagli tecnici", () => {
    expect(samlErrorMessage(null)).toBeNull();
    expect(samlErrorMessage("norole")).toMatch(/ruolo/);
    expect(samlErrorMessage("signature")).toMatch(/non riuscito/);
  });
});
