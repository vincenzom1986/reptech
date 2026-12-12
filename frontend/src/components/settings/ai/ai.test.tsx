import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { AiDeployment, AiProfile, LlmKeyStatus, RdiField, RdiStatus, activateAiProfile, deleteAiProfile, saveAiDeployments } from "@/api";
import { ActiveConfigCard } from "@/components/reptech/rdi/RdiActiveConfig";
import { ActiveProfileBadge } from "./AiSettings";
import { ConnectionsTab } from "./ConnectionsTab";
import { DiagnosticsTab } from "./DiagnosticsTab";
import { EnginesTab } from "./EnginesTab";
import { ModelsTab } from "./ModelsTab";
import { ProfilesTab } from "./ProfilesTab";
import { changedKeys, copyName, deploymentOf, editableKeys, engineFields, modelFields, profileSummary, residencyProblems } from "./aiHelpers";

afterEach(() => vi.restoreAllMocks());
const noop = () => {};
const anoop = async () => {};
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const DEPS: AiDeployment[] = [
  { name: "gpt-6-sol", kind: "llm", residency: "eu" },
  { name: "text-embedding-3-large", kind: "embedding", residency: "global" },
];
const F = (key: string, group: string, over: Partial<RdiField> = {}): RdiField =>
  ({ key, group, type: "text", label: `L-${key}`, description: `D-${key}`, default: "", ...over });
const SCHEMA: RdiField[] = [
  F("llm_model", "Modello linguistico (LLM)", { type: "model" }), F("azure_api_base", "Modello linguistico (LLM)"),
  F("azure_api_version", "Modello linguistico (LLM)"),
  F("llm_reasoning_effort", "Modello linguistico (LLM)", { type: "select", options: [{ value: "", label: "Non inviato" }, { value: "none", label: "Nessuno" }] }),
  F("llm_timeout", "Modello linguistico (LLM)", { type: "number", default: 90 }), F("llm_concurrency", "Modello linguistico (LLM)", { type: "number" }),
  F("llm_batch_size", "Modello linguistico (LLM)", { type: "number" }),
  F("sentiment_engine", "Motori", { type: "select", options: [{ value: "auto", label: "Automatico" }] }),
  F("topic_engine", "Motori", { type: "select", options: [{ value: "auto", label: "Automatico" }] }),
  F("llm_topic_names", "Motori", { type: "bool" }),
  F("embedding_model", "Modelli locali", { type: "select", options: [{ value: "azure/text-embedding-3-large", label: "Foundry large" }] }),
  F("tm_sizes", "Topic modeling"), F("seed", "Metriche e riproducibilità", { type: "number" }),
  F("review_margin", "Revisione", { type: "number" }),
];
const VALUES = { llm_model: "azure/gpt-6-sol", llm_reasoning_effort: "none", embedding_model: "azure/text-embedding-3-large",
  sentiment_engine: "auto", topic_engine: "auto", llm_timeout: 90, azure_api_base: "https://x.services.ai.azure.com", azure_api_version: "" };
const DEFAULTS = { ...VALUES, llm_timeout: 60 };

describe("residencyProblems (come il backend)", () => {
  it("deployment Global e non dichiarati, solo per i provider via API", () => {
    expect(residencyProblems(DEPS, VALUES)).toEqual([
      "Embedding «text-embedding-3-large»: deployment Global, i dati possono essere elaborati fuori dall'UE",
    ]);
    expect(residencyProblems([], { llm_model: "azure/GPT-X" })[0]).toBe(
      "Modello LLM «GPT-X»: residenza dei dati non dichiarata (Modelli AI › Connessioni)");
    // nome case-insensitive; i modelli locali e vuoti non contano
    expect(residencyProblems([{ name: "GPT-6-SOL", kind: "llm", residency: "eu" }],
      { llm_model: "azure/gpt-6-sol", embedding_model: "intfloat/multilingual-e5-large" })).toEqual([]);
    expect(residencyProblems([], { llm_model: "", embedding_model: "" })).toEqual([]);
    expect(residencyProblems([], { llm_model: "cohere/embed", embedding_model: "openai/a/b" })).toHaveLength(2);
  });
  it("deploymentOf: parte dopo la prima barra", () => {
    expect(deploymentOf("azure_ai/Cohere-embed/v3")).toBe("Cohere-embed/v3");
    expect(deploymentOf("BAAI/bge-m3")).toBeNull();
    expect(deploymentOf(undefined)).toBeNull();
  });
});

describe("profileSummary", () => {
  it("una riga leggibile", () => {
    expect(profileSummary(VALUES)).toBe("LLM gpt-6-sol · ragionamento: nessuno · embedding text-embedding-3-large · motori auto/auto");
    expect(profileSummary({ llm_model: "", embedding_model: "intfloat/multilingual-e5-large", sentiment_engine: "local", topic_engine: "local" }))
      .toBe("nessun LLM · embedding multilingual-e5-large (locale) · motori local/local");
    expect(profileSummary({ llm_model: "azure/x", llm_reasoning_effort: "", embedding_model: "" })).toContain("ragionamento: non inviato · embedding: solo TF-IDF");
  });
});

describe("altri aiuti", () => {
  it("copia, campi per scheda, chiavi modificate", () => {
    expect(copyName("Prova 17/12 – consigliato", ["prova 17/12 – consigliato (copia)"])).toBe("Prova 17/12 – consigliato (copia 2)");
    expect(modelFields(SCHEMA).map((f) => f.key)).toEqual(["llm_model", "llm_reasoning_effort", "llm_timeout", "llm_concurrency", "llm_batch_size", "llm_topic_names", "embedding_model"]);
    expect(engineFields(SCHEMA).map((f) => f.key)).toEqual(["sentiment_engine", "topic_engine", "tm_sizes", "seed", "review_margin"]);
    expect(editableKeys(SCHEMA)).not.toContain("azure_api_base");
    expect(changedKeys({ a: 1, b: "" }, { a: 2 }, ["a", "b"])).toEqual(["a"]);
  });
});

describe("API ai-config", () => {
  it("nomi dei profili codificati nell'URL e dettaglio 422/409 come errore", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async () => json({ values: {}, active_profile: "x" }));
    await activateAiProfile("Prova 17/12 – consigliato");
    expect(spy.mock.calls[0][0]).toBe(`/api/ai-config/profiles/${encodeURIComponent("Prova 17/12 – consigliato")}/activate`);
    spy.mockImplementation(async () => json({ detail: "Il profilo attivo non si può eliminare: attivane prima un altro" }, 409));
    await expect(deleteAiProfile("A/B")).rejects.toThrow("Il profilo attivo non si può eliminare");
    expect(spy.mock.calls[1][0]).toBe("/api/ai-config/profiles/A%2FB");
    spy.mockImplementation(async () => json({ detail: "Deployment «x» ripetuto" }, 422));
    await expect(saveAiDeployments(DEPS)).rejects.toThrow("Deployment «x» ripetuto");
    expect(JSON.parse((spy.mock.calls[2][1] as RequestInit).body as string)).toEqual({ deployments: DEPS });
  });
});

const KEYS: LlmKeyStatus[] = [
  { provider: "azure", label: "Azure", configured: true, source: "db", hint: "…abcd", updated_at: "2026-12-10T10:00:00Z" },
  { provider: "anthropic", label: "Anthropic", configured: false, source: null, hint: null, updated_at: null },
];

describe("schede di Modelli AI", () => {
  it("Connessioni: Foundry, deployment con residenza, altri provider", () => {
    const html = renderToStaticMarkup(<ConnectionsTab draft={VALUES} onDraft={noop}
      keys={KEYS} onKeysChanged={noop} deployments={DEPS} checks={{ "gpt-6-sol": { ok: true, latency_ms: 420 } }}
      onTestDeployment={noop} onSaveDeployments={anoop} />);
    for (const t of ["Azure AI Foundry", "Vuoto = 2025-04-01-preview", "Prova connessione", "Chiave Azure AI Foundry", "Configurata",
      "Deployment", "Data Zone UE", "Global", "420 ms", "Raggiungibile", "Non provato", "Altri provider", "Anthropic", "Aggiungi"]) expect(html).toContain(t);
    expect(html).toContain('for="ai-azure_api_base"');
    expect(html).toContain("non usarlo con il materiale della Banca");
    const empty = renderToStaticMarkup(<ConnectionsTab draft={{}} onDraft={noop}
      keys={[]} onKeysChanged={noop} deployments={[]} checks={{}} onTestDeployment={noop} onSaveDeployments={anoop} />);
    expect(empty).toContain("Nessun deployment dichiarato");
  });
  it("Modelli: campi dello schema e avviso di residenza", () => {
    const html = renderToStaticMarkup(<ModelsTab settings={{ schema: SCHEMA, defaults: DEFAULTS }} models={[]} draft={VALUES} deployments={DEPS} onChange={noop} />);
    expect(html).toContain('role="alert"');
    expect(html).toContain("deployment Global");
    expect(html).toContain("Prova modello");
    expect(html).toContain('for="ai-llm_model"');
    expect(html).toContain("Ripristina predefinito (60)");
    expect(html).not.toContain("L-azure_api_base");
    const ok = renderToStaticMarkup(<ModelsTab settings={{ schema: SCHEMA, defaults: DEFAULTS }} models={[]} draft={VALUES}
      deployments={[DEPS[0], { ...DEPS[1], residency: "eu" }]} onChange={noop} />);
    expect(ok).not.toContain('role="alert"');
  });
  it("Motori RDI: gruppi rimanenti, senza i nomi dei topic", () => {
    const html = renderToStaticMarkup(<EnginesTab settings={{ schema: SCHEMA, defaults: DEFAULTS }} models={[]} draft={VALUES} onChange={noop} />);
    for (const t of ["Motori", "Topic modeling", "Metriche e riproducibilità", "L-sentiment_engine", "L-seed"]) expect(html).toContain(t);
    expect(html).not.toContain("L-llm_topic_names");
  });
  it("Profili: riepilogo, stato attivo/modificato, eliminazione disabilitata per l'attivo", () => {
    const profiles: AiProfile[] = [
      { name: "Prova 17/12 – consigliato", description: "consigliato", values: VALUES, updated_by: "sistema", updated_at: "2026-12-10T10:00:00Z" },
      { name: "Foundry spento", description: "piano B", values: { llm_model: "", embedding_model: "" }, updated_by: null, updated_at: null },
    ];
    const html = renderToStaticMarkup(<ProfilesTab profiles={profiles} active="Prova 17/12 – consigliato" activeModified current={VALUES}
      onSave={anoop} onActivate={anoop} onDelete={anoop} />);
    expect(html).toContain("Attivo · modificato");
    expect(html).toContain("LLM gpt-6-sol · ragionamento: nessuno");
    expect(html).toContain("Salva impostazioni correnti come profilo");
    expect(html).toMatch(/<button[^>]*disabled=""[^>]*aria-label="Elimina Prova 17\/12 – consigliato"/);
    expect(html).not.toMatch(/<button[^>]*disabled=""[^>]*aria-label="Elimina Foundry spento"/);
    expect(renderToStaticMarkup(<ActiveProfileBadge name="X" modified={false} />)).toContain("Profilo: X");
  });
  it("Diagnostica: worker, Foundry, conformità, prova generale", () => {
    const status: RdiStatus = { worker: { online: true, seen_at: "2026-12-10T10:00:00Z", age_seconds: 5,
      info: { env: { python: "3.12.1", torch: "2.5.0" }, embedding_in_cache: { "intfloat/multilingual-e5-large": true, "BAAI/bge-m3": false } } },
      inline: false, queue: { queued: 1, running: 0 }, llm: { model: null, key_configured: true }, embedding_model: null };
    const html = renderToStaticMarkup(<DiagnosticsTab status={status} deployments={DEPS} checks={{ "gpt-6-sol": { ok: false, error: "401" } }}
      problems={[]} testingAll={false} onTestAll={noop} onGoRehearsal={noop} />);
    for (const t of ["Online", "intfloat/multilingual-e5-large", "da scaricare", "3.12.1", "Prova tutti", "Errore", "401",
      "Configurazione utilizzabile con dati reali", "Vai alla Prova generale"]) expect(html).toContain(t);
    const bad = renderToStaticMarkup(<DiagnosticsTab status={null} deployments={[]} checks={{}} problems={["Embedding «x»: deployment Global"]}
      testingAll={false} onTestAll={noop} />);
    expect(bad).toContain('role="alert"');
    expect(bad).not.toContain("Configurazione utilizzabile con dati reali");
  });
  it("Valutazione su dataset: configurazione in sola lettura con il collegamento alle impostazioni", () => {
    const html = renderToStaticMarkup(<ActiveConfigCard canEdit onOpenSettings={noop}
      config={{ activeProfile: "Foundry spento", modified: false, values: VALUES, problems: [] }} />);
    expect(html).toContain("Foundry spento");
    expect(html).toContain("Apri Modelli AI");
    expect(html).toContain("LLM gpt-6-sol");
    expect(html).not.toContain("<input");
    const member = renderToStaticMarkup(<ActiveConfigCard canEdit={false} config={{ activeProfile: null, modified: false, values: VALUES, problems: null }} />);
    expect(member).not.toContain("Apri Impostazioni");
    expect(member).toContain("un amministratore");
  });
});

describe("barra di salvataggio unica", () => {
  it("conta le modifiche, sta fuori dall'area che scorre e si disattiva senza modifiche", async () => {
    const { SaveBar } = await import("./EnginesTab");
    const two = renderToStaticMarkup(<SaveBar changed={2} saving={false} msg={null} onSave={() => {}} onReset={() => {}} />);
    expect(two).toContain("2 modifiche non salvate");
    expect(two).toContain("shrink-0");
    expect(two).not.toContain("sticky");
    const none = renderToStaticMarkup(<SaveBar changed={0} saving={false} msg={null} onSave={() => {}} onReset={() => {}} />);
    expect(none).toContain("Nessuna modifica");
    expect(none.match(/disabled=""/g)?.length).toBe(2);
  });
});
