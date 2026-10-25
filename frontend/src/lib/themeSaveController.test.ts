import { describe, expect, it, vi } from "vitest";
import { ThemeValidationError, type ThemesStatus } from "@/api";
import { createThemeSaveController, type SavePhase } from "./themeSaveController";

const st = (store_valid: boolean): ThemesStatus => ({ has_taxonomy: true, source: "manual", store_valid, rebuilding: !store_valid });
const last = <T,>(a: T[]) => a[a.length - 1];
const flush = () => new Promise((r) => setTimeout(r, 0));

function make(over: Partial<Parameters<typeof createThemeSaveController>[0]> = {}) {
  const phases: SavePhase[] = [];
  const onSaved = vi.fn();
  const save = vi.fn().mockResolvedValue({});
  const status = vi.fn().mockResolvedValue(st(true));
  const sleep = vi.fn().mockResolvedValue(undefined);
  const c = createThemeSaveController({ save, status, sleep, onChange: (p) => phases.push(p), onSaved, ...over });
  return { c, phases, onSaved, save, status, sleep };
}

describe("themeSaveController", () => {
  it("success: saves, polls until store_valid, then onSaved once", async () => {
    const m = make({});
    m.status.mockResolvedValueOnce(st(false)).mockResolvedValueOnce(st(false)).mockResolvedValueOnce(st(true));
    await m.c.save();
    expect(m.save).toHaveBeenCalledTimes(1);
    expect(m.status).toHaveBeenCalledTimes(3);
    expect(m.sleep).toHaveBeenCalledWith(2000);
    expect(m.phases.map((p) => p.kind)).toEqual(["saving", "applying", "done"]);
    expect(m.onSaved).toHaveBeenCalledTimes(1);
  });

  it("422: invalid phase with errors, no polling, no onSaved", async () => {
    const errs = [{ theme: 0, keyword: null, code: "name_empty", text: "x" }];
    const m = make({ save: vi.fn().mockRejectedValue(new ThemeValidationError("no", errs)) });
    await m.c.save();
    expect(last(m.phases)).toEqual({ kind: "invalid", message: "no", errors: errs });
    expect(m.status).not.toHaveBeenCalled();
    expect(m.onSaved).not.toHaveBeenCalled();
  });

  it("other save error: error phase, no polling", async () => {
    const m = make({ save: vi.fn().mockRejectedValue(new Error("boom")) });
    await m.c.save();
    expect(last(m.phases)).toEqual({ kind: "error", message: "boom" });
    expect(m.status).not.toHaveBeenCalled();
  });

  it("timeout after 10 minutes of polling, then retry resumes polling", async () => {
    const m = make({});
    m.status.mockResolvedValue(st(false));
    await m.c.save();
    expect(last(m.phases)?.kind).toBe("timeout");
    expect(m.status).toHaveBeenCalledTimes(300); // 600s / 2s
    expect(m.onSaved).not.toHaveBeenCalled();
    m.status.mockReset(); m.status.mockResolvedValue(st(true));
    await m.c.retry();
    expect(last(m.phases)?.kind).toBe("done");
    expect(m.save).toHaveBeenCalledTimes(1); // retry does NOT save again
    expect(m.onSaved).toHaveBeenCalledTimes(1);
  });

  it("cancel (unmount) stops polling and never calls onSaved", async () => {
    let release!: () => void;
    const gate = new Promise<void>((r) => { release = r; });
    const m = make({ sleep: vi.fn().mockImplementation(() => gate) });
    m.status.mockResolvedValue(st(false));
    const p = m.c.save();
    await flush();
    m.c.cancel();
    release();
    await p;
    const calls = m.status.mock.calls.length;
    await flush();
    expect(m.status.mock.calls.length).toBe(calls);
    expect(m.onSaved).not.toHaveBeenCalled();
    expect(m.phases.some((p) => p.kind === "done")).toBe(false);
  });

  it("double click runs the save once", async () => {
    const m = make({});
    const a = m.c.save();
    const b = m.c.save();
    await Promise.all([a, b]);
    expect(m.save).toHaveBeenCalledTimes(1);
    expect(m.onSaved).toHaveBeenCalledTimes(1);
  });

  it("a status error while polling keeps polling (transient)", async () => {
    const m = make({});
    m.status.mockRejectedValueOnce(new Error("net")).mockResolvedValueOnce(st(true));
    await m.c.save();
    expect(last(m.phases)?.kind).toBe("done");
  });
});

describe("themeSaveController: failed rebuild / still rebuilding", () => {
  it("rebuilding -> not rebuilding with store_valid false ends in done (no 10-minute wait)", async () => {
    const m = make({});
    m.status
      .mockResolvedValueOnce({ has_taxonomy: true, source: "manual", store_valid: false, rebuilding: true })
      .mockResolvedValueOnce({ has_taxonomy: true, source: "manual", store_valid: false, rebuilding: false });
    await m.c.save();
    expect(m.status).toHaveBeenCalledTimes(2);
    expect(last(m.phases)).toEqual({ kind: "done" });
    expect(m.onSaved).toHaveBeenCalledTimes(1);
  });
  it("still rebuilding keeps polling", async () => {
    const m = make({ timeoutMs: 6000, pollMs: 2000 });
    m.status.mockResolvedValue({ has_taxonomy: true, source: "manual", store_valid: false, rebuilding: true });
    await m.c.save();
    expect(m.status).toHaveBeenCalledTimes(3);
    expect(last(m.phases)).toEqual({ kind: "timeout" });
    expect(m.onSaved).not.toHaveBeenCalled();
  });
});
