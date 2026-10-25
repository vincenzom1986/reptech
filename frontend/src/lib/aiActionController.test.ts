import { describe, expect, it, vi } from "vitest";
import type { AiEstimate } from "@/api";
import { createAiActionController, type AiPhase } from "./aiActionController";

const est: AiEstimate = { feature: "themes", model: "m", calls: 1, tokens_in: 10, tokens_out_max: 5, cost_eur: 0.01, priced: true, approx: false, cap_warning: false, spent_month_eur: 0, cap_eur: null };
const tick = () => new Promise((r) => setTimeout(r, 0));
function setup(estimate = vi.fn().mockResolvedValue(est)) {
  const onRun = vi.fn();
  const phases: AiPhase[] = [];
  const c = createAiActionController({ estimate, onRun, onChange: (p) => phases.push(p) });
  return { c, estimate, onRun, phases };
}

describe("createAiActionController", () => {
  it("click -> estimating -> confirm; the action does not run yet", async () => {
    const { c, estimate, onRun } = setup();
    c.click();
    expect(c.phase().kind).toBe("estimating");
    await tick();
    expect(c.phase()).toEqual({ kind: "confirm", estimate: est });
    expect(estimate).toHaveBeenCalledTimes(1);
    expect(onRun).not.toHaveBeenCalled();
  });
  it("estimate error: message shown and onRun NEVER called (even on proceed)", async () => {
    const { c, onRun } = setup(vi.fn().mockRejectedValue(new Error("Stima rifiutata")));
    c.click(); await tick();
    expect(c.phase()).toEqual({ kind: "error", message: "Stima rifiutata" });
    c.proceed();
    expect(onRun).not.toHaveBeenCalled();
  });
  it("Annulla: no onRun and no further request", async () => {
    const { c, estimate, onRun } = setup();
    c.click(); await tick();
    c.cancel();
    expect(c.phase().kind).toBe("idle");
    expect(onRun).not.toHaveBeenCalled();
    expect(estimate).toHaveBeenCalledTimes(1);
  });
  it("Procedi runs exactly once, even on a double click", async () => {
    const { c, onRun } = setup();
    c.click(); await tick();
    c.proceed(); c.proceed();
    expect(onRun).toHaveBeenCalledTimes(1);
    expect(c.phase().kind).toBe("idle");
  });
  it("Esc closes without running", async () => {
    const { c, onRun } = setup();
    c.click(); await tick();
    c.cancel(); // Dialog.onClose (Esc / backdrop / X) is wired to cancel
    c.proceed();
    expect(onRun).not.toHaveBeenCalled();
  });
  it("a second click while estimating (or while the dialog is open) is ignored", async () => {
    const { c, estimate } = setup();
    c.click(); c.click();
    await tick();
    c.click();
    expect(estimate).toHaveBeenCalledTimes(1);
  });
  it("params changed while estimating: the late estimate is discarded", async () => {
    let resolve!: (e: AiEstimate) => void;
    const { c, onRun } = setup(vi.fn().mockReturnValue(new Promise<AiEstimate>((r) => { resolve = r; })));
    c.click();
    c.invalidate();
    resolve(est); await tick();
    expect(c.phase().kind).toBe("idle");
    c.proceed();
    expect(onRun).not.toHaveBeenCalled();
  });
  it("params changed while the dialog is open: it closes and Procedi cannot run", async () => {
    const { c, onRun } = setup();
    c.click(); await tick();
    c.invalidate();
    expect(c.phase().kind).toBe("idle");
    c.proceed();
    expect(onRun).not.toHaveBeenCalled();
  });
  it("after an error a new click retries", async () => {
    const estimate = vi.fn().mockRejectedValueOnce(new Error("x")).mockResolvedValue(est);
    const { c } = setup(estimate);
    c.click(); await tick();
    c.click(); await tick();
    expect(c.phase().kind).toBe("confirm");
  });
});
