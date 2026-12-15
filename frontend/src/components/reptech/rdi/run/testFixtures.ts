import type { RdiCase, RdiCounts, RdiDelivery, RdiPreview, RdiReview, RdiRun } from "@/api";

export const counts = (over: Partial<RdiCounts> = {}): RdiCounts => ({
  sentiment: { cases: 3, reviewed: 1, corrected: 1 }, topic: { cases: 2, reviewed: 0, corrected: 0 },
  topic_modeling: { cases: 1, reviewed: 0, corrected: 0 }, ...over,
});

export const run = (over: Partial<RdiRun> = {}): RdiRun => ({
  id: 7, label: "Prova 17/12 – dataset Banca", status: "done", created_at: "2026-12-17T09:00:00Z",
  started_at: "2026-12-17T09:00:00Z", finished_at: "2026-12-17T09:18:42Z", requested_by: "a@b.it",
  files: { train: "training.xlsx", test: "test.csv", taxonomy: "tassonomia.json" }, has_golden: false,
  stage: "completato", frac: 1, error: null, engines: { sentiment_engine: "auto", topic_engine: "auto", llm_model: "azure/gpt" },
  profile: "Prova 17/12", real_data: true, log: ["lettura", "Task 1 — sentiment: 3 casi incerti segnati per la revisione"],
  live: { incerti: { sentiment: 3, topic: 2, topic_modeling: 1 }, llm: { chiamate: 120, errori: 2, secondi_medi: 1.4 } },
  summary: { ok: true, secondi: 1122, sentiment: { motore: "llm+locale" }, topic_analysis: { motore: "llm+locale" },
    topic_modeling: { metodo: "bertopic", numero_topic: 12 }, validazione: [{ file: "predizioni_classificazione.csv", ok: true, errori: [] }],
    dati: { train: 3000, test: 3000 }, tassonomia: {}, revisione: { sentiment: 3, topic: 2, topic_modeling: 1 } },
  ...over,
});

export const sentimentCase = (over: Partial<RdiCase> = {}): RdiCase => ({
  index: 4, post_id: "p4", text: "Il mutuo? Una favola, come no.", model: "positivo", uncertainty: 0.92, disagreement: true,
  reasons: ["margine", "disaccordo"], decision: null,
  evidence: { probabilities: { positivo: 0.46, negativo: 0.38, neutro: 0.16 }, margin: 0.08,
    local: { label: "positivo", probability: 0.46 }, llm: { label: "negativo" }, rationale: "Tono ironico sul mutuo",
    similar: [{ text: "Che favola la banca", label: "negativo", similarity: 0.81 }] },
  ...over,
});

export const topicCase = (over: Partial<RdiCase> = {}): RdiCase => ({
  index: 2, post_id: "p2", text: "Surroga del mutuo bloccata", model: ["Mutui", "Surroga"], uncertainty: 0.97,
  disagreement: false, reasons: ["vicino alla soglia"], decision: null,
  evidence: { candidates: [{ topic: "Surroga", probability: 0.52, threshold: 0.5 }, { topic: "Carte", probability: 0.41, threshold: 0.45 }],
    llm_topics: ["Surroga"], inherited: ["Mutui"], rationale: null, similar: [] },
  ...over,
});

export const tmCase = (over: Partial<RdiCase> = {}): RdiCase => ({
  index: 9, post_id: "p9", text: "Filiale chiusa ad agosto", model: -1, uncertainty: 1, disagreement: false,
  reasons: ["outlier"], decision: null,
  evidence: { topic: { id: -1, name: "outlier", keywords: [], similarity: null },
    nearest: [{ id: 3, name: "Filiali e orari", keywords: ["filiale", "orari"], similarity: 0.41 }],
    representatives: [{ post_id: "p1", text: "Orari della filiale ridotti" }] },
  ...over,
});

export const review = (over: Partial<RdiReview> = {}): RdiReview => ({
  task: "sentiment", label: "Task 1 — sentiment", available: true, message: null,
  criterion: "margine fra le due classi più probabili sotto 0.15, oppure motore locale e LLM in disaccordo", found: 3,
  cases: [sentimentCase(), sentimentCase({ post_id: "p5", index: 5, disagreement: false, reasons: ["margine"], uncertainty: 0.9,
    decision: { value: "neutro", confirmed_model: false, note: null, decided_by: "a@b.it", created_at: null } }),
    sentimentCase({ post_id: "p6", index: 6, uncertainty: 0.88 })],
  options: [{ value: "negativo", label: "negativo" }, { value: "neutro", label: "neutro" }, { value: "positivo", label: "positivo" }],
  counts: counts(), rationale: { status: "ok", requested: 5, received: 5 }, ...over,
});

export const delivery = (over: Partial<RdiDelivery> = {}): RdiDelivery => ({
  version: "corrected", available: true, message: null, counts: counts(),
  validation: [{ file: "predizioni_classificazione.csv", ok: true, errori: [] }, { file: "assegnazioni_topic_modeling.csv", ok: true, errori: [] },
    { file: "descrizione_topic_modeling.csv", ok: true, errori: [] }],
  golden: null, tm_names: { "3": "Filiali e orari" },
  files: ["assegnazioni_topic_modeling.csv", "descrizione_topic_modeling.csv", "metodologia.md", "metodologia.pdf", "predizioni_classificazione.csv", "report.json"],
  ...over,
});

export const preview = (over: Partial<RdiPreview> = {}): RdiPreview => ({
  ok: true, errors: [],
  taxonomy: { name: "tassonomia.json", topic: 3, macro_topic: 2, specificazioni: 1, con_propagazione: 1, profondita_max: 2, avvisi: [],
    nodi: [{ nome: "Mutui", padre: null, propagazione: false }, { nome: "Surroga", padre: "Mutui", propagazione: true },
      { nome: "Carte", padre: null, propagazione: false }] },
  train: { name: "training.xlsx", formato: "xlsx", separatore: null, codifica: null, intestazione: ["ID", "Post", "Sent", "Topic"],
    colonne: { id: "ID", text: "Post", sentiment: "Sent", topic: "Topic" }, righe: 3000, avvisi: [], avvisi_totali: 0,
    esempi: Array.from({ length: 6 }, (_, i) => ({ id: `t${i}`, testo: `post di prova ${i}`, sentiment: "neutro", topic: ["Carte"] })),
    sentiment: { negativo: 1500, positivo: 900, neutro: 600 }, topic_piu_frequenti: [["Carte", 800], ["Mutui", 600]], senza_topic: 400 },
  test: { name: "test.csv", formato: "csv", separatore: ";", codifica: "utf-8", intestazione: ["id", "testo"],
    colonne: { id: "id", text: "testo" }, righe: 3000, avvisi: [], avvisi_totali: 0,
    esempi: [{ id: "x1", testo: "un post", sentiment: null, topic: null }] },
  ...over,
});
