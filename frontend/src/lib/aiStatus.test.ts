import { describe, expect, it } from "vitest";
import { aiActionState } from "./aiStatus";
import type { AiStatus } from "@/api";

const st = (p: Partial<AiStatus>): AiStatus => ({ enabled: false, has_provider: false, providers: [], can_manage: false, ...p });

describe("aiActionState", () => {
  it("null = loading", () => expect(aiActionState(null)).toBe("loading"));
  it("off + admin = hint", () => expect(aiActionState(st({ can_manage: true }))).toBe("hint"));
  it("off + non admin = hidden", () => expect(aiActionState(st({}))).toBe("hidden"));
  it("on = ready", () => expect(aiActionState(st({ enabled: true, has_provider: true }))).toBe("ready"));
});

import { afterEach, vi } from "vitest";
import { loadAiStatus, publishAiStatus, resetAiStatus } from "./aiStatus";

describe("AI status cache and logout", () => {
  afterEach(() => vi.restoreAllMocks());
  it("resetAiStatus drops the cached status so the next user fetches their own", async () => {
    const mine = st({ enabled: true, has_provider: true, can_manage: true });
    publishAiStatus(mine);
    expect(await loadAiStatus()).toBe(mine); // served from the cache, no request
    const other = st({});
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify(other), { status: 200, headers: { "Content-Type": "application/json" } }),
    );
    resetAiStatus();
    expect(await loadAiStatus()).toEqual(other);
    expect(spy).toHaveBeenCalledTimes(1);
  });
});

import { aiChipModel, compactChip } from "./aiStatus";

describe("aiChipModel", () => {
  const admin = { can_manage: true };
  it("null status: nothing (no wrong flash while loading)", () => expect(aiChipModel(null)).toBeNull());
  it("off: «AI spenta», link only for who can manage", () => {
    expect(aiChipModel(st(admin))).toEqual({ label: "AI spenta", tone: "off", href: true });
    expect(aiChipModel(st({}))).toEqual({ label: "AI spenta", tone: "off", href: false });
  });
  it("on without spend data: «AI accesa»", () => {
    expect(aiChipModel(st({ ...admin, enabled: true }))).toEqual({ label: "AI accesa", tone: "on", href: true });
  });
  it("on with spend: euros with two decimals", () => {
    expect(aiChipModel(st({ ...admin, enabled: true, spent_month_eur: 1.2 }))?.label).toBe("AI accesa · 1,20 € questo mese");
  });
  it("unpriced calls are appended, singular and plural", () => {
    expect(aiChipModel(st({ ...admin, enabled: true, spent_month_eur: 1.2, unpriced_calls_month: 3 }))?.label)
      .toBe("AI accesa · 1,20 € questo mese · 3 chiamate senza prezzo");
    expect(aiChipModel(st({ ...admin, enabled: true, spent_month_eur: 1.2, unpriced_calls_month: 1 }))?.label).toContain("1 chiamata senza prezzo");
    expect(aiChipModel(st({ ...admin, enabled: true, unpriced_calls_month: 0 }))?.label).toBe("AI accesa");
  });
  it("cap exceeded: warn tone", () => {
    expect(aiChipModel(st({ ...admin, enabled: true, spent_month_eur: 25, cap_exceeded: true })))
      .toEqual({ label: "AI accesa · tetto del mese raggiunto", tone: "warn", href: true });
  });
  it("member: never sees amounts, plain text, but still sees the cap state", () => {
    expect(aiChipModel(st({ enabled: true, spent_month_eur: 1.2, unpriced_calls_month: 2 }))).toEqual({ label: "AI accesa", tone: "on", href: false });
    expect(aiChipModel(st({ enabled: true, cap_exceeded: true }))).toEqual({ label: "AI accesa · tetto del mese raggiunto", tone: "warn", href: false });
  });
  it("off ignores a stale cap flag", () => expect(aiChipModel(st({ cap_exceeded: true }))?.tone).toBe("off"));
});

describe("compactChip", () => {
  it("keeps only the short state as label and the full text as detail", () => {
    const m = aiChipModel(st({ can_manage: true, enabled: true, spent_month_eur: 1.2, unpriced_calls_month: 3 }))!;
    expect(compactChip(m)).toEqual({ ...m, label: "AI accesa", detail: "AI accesa \u00b7 1,20 \u20ac questo mese \u00b7 3 chiamate senza prezzo" });
  });
  it("off and member states are unchanged", () => {
    expect(compactChip(aiChipModel(st({}))!)).toEqual({ label: "AI spenta", tone: "off", href: false, detail: "AI spenta" });
  });
  it("cap reached: visible label differs from the normal state, tone stays warn, detail keeps the reason", () => {
    const c = compactChip(aiChipModel(st({ enabled: true, cap_exceeded: true }))!);
    expect(c.label).toBe("AI \u00b7 tetto raggiunto");
    expect(c.tone).toBe("warn");
    expect(c.detail).toContain("tetto del mese raggiunto");
  });
});
