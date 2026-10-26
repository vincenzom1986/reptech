import { describe, expect, it } from "vitest";
import { buildConnections, type ConnectionInputs } from "./connections";

const base: ConnectionInputs = { bwToken: false, bwSync: null, sources: [], llmKeys: [], defaultModel: null };
const find = (c: ReturnType<typeof buildConnections>, id: string) => c.flatMap((g) => g.items).find((i) => i.id === id)!;

describe("buildConnections", () => {
  it("has the four families in order", () => {
    expect(buildConnections(base).map((g) => g.title)).toEqual(["Social web listening", "Web analytics", "AI", "Uscite"]);
  });
  it("Brandwatch: no token = todo, token only, token + active sync", () => {
    expect(find(buildConnections(base), "brandwatch").status).toBe("todo");
    expect(find(buildConnections({ ...base, bwToken: true }), "brandwatch")).toMatchObject({ status: "connected", detail: expect.stringContaining("non attiva") });
    const sync = { enabled: true, schedule: "daily" as const, last_synced_at: "2026-10-25T08:00:00Z" };
    expect(find(buildConnections({ ...base, bwToken: true, bwSync: sync }), "brandwatch").detail).toContain("giornaliera");
    const never = { enabled: true, schedule: "daily" as const, last_synced_at: null, next_sync_at: "2026-10-25T19:45:39+00:00" };
    const d = find(buildConnections({ ...base, bwToken: true, bwSync: never }, false, "Europe/Rome"), "brandwatch").detail;
    expect(d).toContain("non ancora eseguita");
    expect(d).toContain("prossima 25/10/2026 20:45");
    expect(d).not.toContain("UTC");
  });
  it("Brandwatch: Italian dates in local time, never ISO", () => {
    const sync = { enabled: true, schedule: "daily" as const, last_synced_at: "2026-10-25T08:00:00", next_sync_at: "2026-10-26T21:06:00+00:00" };
    const d = find(buildConnections({ ...base, bwToken: true, bwSync: sync }, false, "Europe/Rome"), "brandwatch").detail;
    expect(d).toBe("Sincronizzazione giornaliera attiva · ultima sincronizzazione 25/10/2026 09:00 · prossima 26/10/2026 22:06");
  });
  it("automatic sources count only the enabled ones; none = optional, «Non attivo» (not red)", () => {
    const s = [{ enabled: true }, { enabled: false }, { enabled: true }];
    expect(find(buildConnections({ ...base, sources: s }, true), "feeds")).toMatchObject({ status: "connected", detail: "2 fonti attive" });
    expect(find(buildConnections(base, true), "feeds").status).toBe("off");
  });
  it("web analytics cards are never shown as connected", () => {
    const web = buildConnections(base)[1].items;
    expect(web.map((i) => i.status)).toEqual(["soon", "soon", "soon"]);
  });
  it("AI: lists the configured services and the default model", () => {
    const verified = { ok: true, code: "ok", message: "x", at: "2026-10-26T09:00:00" };
    const keys = [{ provider: "openrouter", label: "OpenRouter", configured: true, auth: verified }, { provider: "openai", label: "OpenAI", configured: false }];
    const c = find(buildConnections({ ...base, llmKeys: keys, defaultModel: "openrouter/deepseek/deepseek-chat" }, true), "ai-keys");
    expect(c.status).toBe("connected");
    expect(c.detail).toContain("OpenRouter");
    expect(c.detail).not.toContain("OpenAI");
    expect(find(buildConnections({ ...base, llmKeys: [] }, true), "ai-keys").status).toBe("todo");
  });
  it("no saved Brandwatch access points to Gestisci, not to Impostazioni", () => {
    const d = find(buildConnections({ ...base, bwToken: false }), "brandwatch").detail;
    expect(d).toContain("premi Gestisci");
    expect(d).not.toContain("Impostazioni");
  });
  it("unknown status (a failed call) is shown as unknown, not as todo", () => {
    expect(find(buildConnections({ ...base, bwToken: null }), "brandwatch").status).toBe("unknown");
  });
  it("manage: Brandwatch always, feeds and AI keys only for admins; no go on moved cards", () => {
    for (const admin of [false, true]) {
      const bw = find(buildConnections({ ...base, bwToken: null }, admin), "brandwatch");
      expect(bw.manage).toBe("brandwatch");
      expect(bw.go).toBeUndefined();
      expect(find(buildConnections(base, admin), "brandwatch").manage).toBe("brandwatch");
    }
    for (const [id, m] of [["feeds", "feeds"], ["ai-keys", "ai-keys"]] as const) {
      const off = find(buildConnections(base), id);
      expect(off.manage).toBeUndefined();
      expect(off.go).toBeUndefined();
      expect(off.status).toBe("restricted");
      const on = find(buildConnections(base, true), id);
      expect(on.manage).toBe(m);
      expect(on.go).toBeUndefined();
    }
  });
  it("ai-default is read-only: no go", () => {
    expect(find(buildConnections({ ...base, defaultModel: "x/y" }), "ai-default").go).toBeUndefined();
    expect(find(buildConnections(base), "ai-default").go).toBeUndefined();
  });
  it("sprinklr, apify and export keep their go", () => {
    const c = buildConnections(base);
    expect(find(c, "sprinklr").go).toBe("dati");
    expect(find(c, "apify").go).toBe("dati");
    expect(find(c, "export").go).toBe("report");
  });
  it("non-admin: feeds and ai-keys are restricted whatever the inputs, with no manage/go", () => {
    for (const inp of [{ ...base, sources: null, llmKeys: null }, base, { ...base, sources: [{ enabled: true }], llmKeys: [{ provider: "x", label: "X", configured: true }] }]) {
      for (const id of ["feeds", "ai-keys"]) {
        const c = find(buildConnections(inp, false), id);
        expect(c.status).toBe("restricted");
        expect(c.detail).toBe("Le gestiscono gli amministratori dell'organizzazione");
        expect(c.manage).toBeUndefined();
        expect(c.go).toBeUndefined();
      }
    }
  });
  it("admin: unchanged (unknown on a failed call, real status otherwise)", () => {
    expect(find(buildConnections({ ...base, sources: null, llmKeys: null }, true), "feeds").status).toBe("unknown");
    expect(find(buildConnections({ ...base, sources: null, llmKeys: null }, true), "ai-keys").status).toBe("unknown");
    expect(find(buildConnections(base, true), "feeds").status).toBe("off");
  });
  it("brands card: last of the listening group, states for admins", () => {
    const items = buildConnections(base, true)[0].items;
    expect(items[items.length - 1].id).toBe("brands");
    expect(find(buildConnections({ ...base, trackedBrands: [] }, true), "brands")).toMatchObject({ status: "off", detail: "Nessun brand: aggiungili o fatti proporre dai dati", manage: "brands", title: "Brand tracciati" });
    expect(find(buildConnections({ ...base, trackedBrands: [{ name: "Eni" }, { name: "Enel" }] }, true), "brands")).toMatchObject({ status: "connected", detail: "2 brand: Eni, Enel", manage: "brands" });
    expect(find(buildConnections({ ...base, trackedBrands: null }, true), "brands").status).toBe("unknown");
    expect(find(buildConnections(base, true), "brands").status).toBe("unknown");
  });
  it("brands card: non-admin is restricted whatever trackedBrands is", () => {
    for (const tb of [null, [], [{ name: "Eni" }]] as ({ name: string }[] | null)[]) {
      const c = find(buildConnections({ ...base, trackedBrands: tb }, false), "brands");
      expect(c.status).toBe("restricted");
      expect(c.detail).toBe("Le gestiscono gli amministratori dell'organizzazione");
      expect(c.manage).toBeUndefined();
      expect(c.go).toBeUndefined();
    }
  });
  it("AI card states whether the AI is on", () => {
    const keys = [{ provider: "openrouter", label: "OpenRouter", configured: true, auth: { ok: true, code: "ok", message: "x", at: "2026-10-26T09:00:00" } }];
    const off = find(buildConnections({ ...base, llmKeys: keys, aiEnabled: false }, true), "ai-keys");
    expect(off).toMatchObject({ status: "off", detail: "AI spenta · Chiavi: OpenRouter · 1 chiave verificata" });
    const on = find(buildConnections({ ...base, llmKeys: keys, aiEnabled: true }, true), "ai-keys");
    expect(on).toMatchObject({ status: "connected", detail: "AI accesa · Chiavi: OpenRouter · 1 chiave verificata" });
    expect(find(buildConnections({ ...base, llmKeys: [], aiEnabled: false }, true), "ai-keys").detail).toContain("AI spenta");
  });
});

describe("AI card spend", () => {
  const keys = [{ provider: "openrouter", label: "OpenRouter", configured: true, auth: { ok: true, code: "ok", message: "x", at: "2026-10-26T09:00:00" } }];
  const on = (aiStatus?: object) => find(buildConnections({ ...base, llmKeys: keys, aiEnabled: true, aiStatus: aiStatus as never }, true), "ai-keys").detail;
  it("shows the month spend when on and known", () => {
    expect(on({ spent_month_eur: 1.2 })).toBe("AI accesa · Chiavi: OpenRouter · 1 chiave verificata · speso questo mese: 1,20 €");
  });
  it("with a cap: «su 20,00 €»", () => {
    expect(on({ spent_month_eur: 1.2, cap_eur: 20 })).toBe("AI accesa · Chiavi: OpenRouter · 1 chiave verificata · speso questo mese: 1,20 € su 20,00 €");
  });
  it("unknown spend or no aiStatus: unchanged", () => {
    expect(on()).toBe("AI accesa · Chiavi: OpenRouter · 1 chiave verificata");
    expect(on({ cap_eur: 20 })).toBe("AI accesa · Chiavi: OpenRouter · 1 chiave verificata");
  });
  it("off: no spend appended", () => {
    const off = find(buildConnections({ ...base, llmKeys: keys, aiEnabled: false, aiStatus: { spent_month_eur: 1.2 } as never }, true), "ai-keys").detail;
    expect(off).toBe("AI spenta · Chiavi: OpenRouter · 1 chiave verificata");
  });
});

describe("AI keys health on the cards", () => {
  const at = "2026-10-26T09:00:00";
  const okAuth = { ok: true, code: "ok", message: "x", at };
  const bad = { ok: false, code: "invalid", message: "x", at };
  const k = (provider: string, label: string, auth: typeof okAuth | null) => ({ provider, label, configured: true, auth });
  const card = (llmKeys: ReturnType<typeof k>[], extra: object = {}) => find(buildConnections({ ...base, llmKeys, aiEnabled: true, ...extra }, true), "ai-keys");
  it("«Collegato» only with at least one key verified", () => {
    expect(card([k("openrouter", "OpenRouter", okAuth)]).status).toBe("connected");
  });
  it("saved but never verified: «Da verificare»", () => {
    const c = card([k("openrouter", "OpenRouter", null)]);
    expect(c.status).toBe("verify");
    expect(c.detail).toContain("1 da verificare");
  });
  it("a refused key: «Problema», with the counts as text", () => {
    const c = card([k("gemini", "Google Gemini", okAuth), k("openrouter", "OpenRouter", okAuth), k("anthropic", "Anthropic (Claude)", bad)]);
    expect(c.status).toBe("problem");
    expect(c.detail).toContain("2 chiavi verificate · 1 con problemi");
  });
  it("keys_problem from /ai/status counts too", () => {
    expect(card([k("openrouter", "OpenRouter", okAuth)], { aiStatus: { keys_problem: true } }).status).toBe("problem");
  });
  it("default model follows the health of its service key", () => {
    const dm = (auth: typeof okAuth | null) => find(buildConnections({ ...base, llmKeys: [k("openrouter", "OpenRouter", auth)], defaultModel: "openrouter/deepseek/deepseek-chat" }, true), "ai-default");
    expect(dm(okAuth)).toMatchObject({ status: "connected", detail: "openrouter/deepseek/deepseek-chat · chiave di OpenRouter verificata" });
    expect(dm(null)).toMatchObject({ status: "verify", detail: "openrouter/deepseek/deepseek-chat · chiave di OpenRouter da verificare" });
    expect(dm(bad)).toMatchObject({ status: "problem", detail: "openrouter/deepseek/deepseek-chat · la chiave di OpenRouter ha un problema" });
    // keys unknown (non-admin): unchanged
    expect(find(buildConnections({ ...base, llmKeys: null, defaultModel: "x/y" }), "ai-default")).toMatchObject({ status: "connected", detail: "x/y" });
  });
});

describe("own accounts card", () => {
  const base2: ConnectionInputs = { bwToken: true, bwSync: null, sources: [], llmKeys: [], defaultModel: null };
  const card = (i: Partial<ConnectionInputs>, admin = true) => buildConnections({ ...base2, ...i }, admin)[0].items.find((x) => x.id === "own-accounts")!;
  it("off when the list is empty, connected with the count, unknown when not loaded, restricted for members", () => {
    expect(card({ ownAccounts: [] })).toMatchObject({ title: "Account del brand", status: "off", manage: "own-accounts" });
    expect(card({ ownAccounts: ["veralab", "overskin"] })).toMatchObject({ status: "connected", detail: "2 account: @veralab, @overskin" });
    expect(card({}).status).toBe("unknown");
    const m = card({ ownAccounts: ["veralab"] }, false);
    expect(m.status).toBe("restricted");
    expect(m.manage).toBeUndefined();
  });
});
