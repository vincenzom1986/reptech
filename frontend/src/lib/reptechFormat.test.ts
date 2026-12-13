import { describe, expect, it, test } from "vitest";
import { anomalyText, base64ToBlob, correlationLabel, formatAmount, formatRate, exclusionSummary, formatMinutes, formatPct, interlocutionTimes, languageLabel, languageText, authorStatusText, formatScore, periodLabel, setTopicNames, topicLabel, topicSeriesLabel, scoreMethodText } from "./reptechFormat";

test("formatMinutes", () => {
  expect(formatMinutes(null)).toBe("—");
  expect(formatMinutes(45)).toBe("45 min");
  expect(formatMinutes(60)).toBe("1 h");
  expect(formatMinutes(125)).toBe("2 h 5 min");
  expect(formatMinutes(1440)).toBe("1 g");
  expect(formatMinutes(1620)).toBe("1 g 3 h");
});

test("formatPct / formatScore / labels", () => {
  expect(formatPct(null)).toBe("—");
  expect(formatPct(33.3)).toBe("33,3%");
  expect(formatScore(-0.25)).toBe("-0,25");
  expect(topicLabel("__none__")).toBe("Nessun topic");
  expect(topicLabel("app_home_banking")).toBe("app home banking");
  expect(periodLabel("2026")).toBe("2026");
  expect(periodLabel("2026-05")).toMatch(/mag/);
});

test("topicLabel uses dictionary names when known", () => {
  setTopicNames({ app: "App e home banking" });
  expect(topicLabel("app")).toBe("App e home banking");
  expect(topicLabel("mutui")).toBe("mutui");
  setTopicNames({});
});

test("topicSeriesLabel / exclusionSummary", () => {
  setTopicNames({ truffe: "Truffe e phishing" });
  expect(topicSeriesLabel("truffe")).toBe("Truffe e phishing");
  expect(topicSeriesLabel("__other__")).toBe("Altri ambiti");
  expect(topicSeriesLabel("__none__")).toBe("Nessun ambito");
  setTopicNames({});
  expect(exclusionSummary(null)).toBe("");
  expect(exclusionSummary({ duplicate: 2, roundup: 0, sponsor: 12000 })).toBe("Esclusi: 2 articoli duplicati, 12.000 post sponsorizzati");
  expect(exclusionSummary({ no_title: 3, title_only: 1 })).toBe("Esclusi: 3 articoli senza titolo, 1 articoli con il solo titolo");
});

test("anomalyText", () => {
  expect(anomalyText({ kind: "volume", name: "Banca XYZ", month: "2026-05", value: 6, baseline: 1.2 }))
    .toBe(`Banca XYZ: 6 articoli su tematiche di tutela a ${periodLabel("2026-05")}, contro una media di 1,2 al mese`);
  expect(anomalyText({ kind: "sentiment", name: "Banca XYZ", month: "2026-03", value: -0.8, baseline: 0.4 }))
    .toBe(`Banca XYZ: score medio degli articoli sceso a -0,80 a ${periodLabel("2026-03")} (prima 0,40)`);
});

test("base64ToBlob", async () => {
  const b = base64ToBlob(btoa("ciao"), "text/plain");
  expect(b.size).toBe(4);
  expect(await b.text()).toBe("ciao");
});

test("formatAmount / formatRate / correlationLabel", () => {
  expect(formatAmount(31e9)).toBe("31 mld €");
  expect(formatAmount(4.5e8)).toBe("450 mln €");
  expect(formatAmount(null)).toBe("—");
  expect(formatRate(0.456)).toBe("0,46");
  expect(formatRate(12.34)).toBe("12,3");
  expect(formatRate(154.2)).toBe("154");
  expect(correlationLabel(null)).toMatch(/non calcolabile/);
  expect(correlationLabel(0.82)).toBe("correlazione forte positiva (ρ 0,82)");
  expect(correlationLabel(-0.5)).toBe("correlazione moderata negativa (ρ -0,5)");
  expect(correlationLabel(0.1)).toBe("nessuna correlazione (ρ 0,1)");
});

describe("esito interlocuzioni", () => {
  it("ogni esito ha etichetta e colore", async () => {
    const { OUTCOME_ORDER, OUTCOME_LABEL, OUTCOME_COLOR } = await import("./reptechFormat");
    expect(OUTCOME_ORDER.length).toBe(4);
    for (const k of OUTCOME_ORDER) {
      expect(OUTCOME_LABEL[k]).toBeTruthy();
      expect(OUTCOME_COLOR[k]).toMatch(/^hsl\(var\(--/);
    }
  });
});

test("socialAnomalyText", async () => {
  const { socialAnomalyText } = await import("./reptechFormat");
  expect(socialAnomalyText({ kind: "likes", name: "Banca X", month: "2026-05", value: 12500, baseline: 310.4 }))
    .toBe("Banca X: 12.500 like a mag 2026, contro una media di 310,4 al mese");
  expect(socialAnomalyText({ kind: "interlocutions", name: "B", month: "2026-01", value: 40, baseline: 3 })).toContain("40 interlocuzioni");
});

test("confidenceText e toni", async () => {
  const { confidenceText, TONE_COLOR, TONE_LABEL } = await import("./reptechFormat");
  expect(confidenceText(0.9)).toBe("alta (0,90)");
  expect(confidenceText(0.5)).toBe("media (0,50)");
  expect(confidenceText(0.45)).toBe("bassa (0,45)");
  expect(confidenceText(null)).toBe("—");
  expect(Object.keys(TONE_LABEL).sort()).toEqual(Object.keys(TONE_COLOR).sort());
});

describe("interlocutionTimes (RF-SOCIAL-OBB-005)", () => {
  it("elenca solo i tempi presenti, nell'ordine intervento, ente, utente", () => {
    expect(interlocutionTimes({ intervention_minutes: 180, entity_resolution_minutes: 1500, user_confirmation_minutes: 2940 }))
      .toEqual(["intervento dopo 3 h", "risoluzione dichiarata dall'ente dopo 1 g 1 h", "conferma dell'utente dopo 2 g 1 h"]);
    expect(interlocutionTimes({ intervention_minutes: 60, entity_resolution_minutes: null, user_confirmation_minutes: null }))
      .toEqual(["intervento dopo 1 h"]);
  });
  it("nessun tempo, nessuna riga (anche con risposte di versioni precedenti senza i campi)", () => {
    expect(interlocutionTimes({ intervention_minutes: null, entity_resolution_minutes: null, user_confirmation_minutes: null })).toEqual([]);
    expect(interlocutionTimes({})).toEqual([]);
  });
});

describe("lingua del contenuto (RF-SOCIAL-OBB-011)", () => {
  it("«und» si legge «non determinata», gli altri codici restano come sono", () => {
    expect(languageLabel("und")).toBe("non determinata");
    expect(languageLabel("it")).toBe("it");
  });
  it("nel lettore la lingua dedotta è dichiarata come tale", () => {
    expect(languageText("it", "fonte")).toBe("lingua: it");
    expect(languageText("en", "dedotta")).toBe("lingua: en (dedotta dal testo)");
    expect(languageText("und", "dedotta")).toBe("lingua: non determinata");
    expect(languageText("it", null)).toBe("lingua: it");
    expect(languageText(null, null)).toBeNull();
  });
});

test("scoreMethodText: dicitura breve del metodo dello score", () => {
  expect(scoreMethodText("modello")).toBe("dal modello");
  expect(scoreMethodText("valore_atteso")).toBe("valore atteso sulle probabilità");
  expect(scoreMethodText("classe")).toBe("valore della classe");
  expect(scoreMethodText(null)).toBeNull();
  expect(scoreMethodText(undefined)).toBeNull();
  expect(scoreMethodText("altro")).toBeNull();
});

test("authorStatusText: utente privato o account non privato, con il motivo", () => {
  expect(authorStatusText({ is_private_user: true, non_private_reason: null })).toBe("utente privato");
  expect(authorStatusText({ is_private_user: false, non_private_reason: "elenco:testata" })).toBe("account non privato: testata o giornalista");
  expect(authorStatusText({ is_private_user: false, non_private_reason: "elenco:istituzione" })).toBe("account non privato: istituzione");
  expect(authorStatusText({ is_private_user: false, non_private_reason: "elenco:nuova" })).toBe("account non privato: nuova");
  expect(authorStatusText({ is_private_user: false, non_private_reason: "fonte:Business" })).toBe("account non privato (dichiarato dalla fonte: Business)");
  expect(authorStatusText({ is_private_user: false, non_private_reason: "fonte:a:b" })).toBe("account non privato (dichiarato dalla fonte: a:b)");
  expect(authorStatusText({ is_private_user: false, non_private_reason: null })).toBe("account non privato");
  // enti e articoli: la distinzione non si applica
  expect(authorStatusText({ is_private_user: null, non_private_reason: null })).toBeNull();
  expect(authorStatusText({})).toBeNull();
});
