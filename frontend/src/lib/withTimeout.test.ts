import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { TimeoutError, withTimeout } from "./withTimeout";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

test("passes the value through when the promise settles in time", async () => {
  await expect(withTimeout(Promise.resolve(42), 1000)).resolves.toBe(42);
});
test("rejects with a TimeoutError when the promise never settles", async () => {
  const p = withTimeout(new Promise<number>(() => {}), 1000);
  const assertion = expect(p).rejects.toBeInstanceOf(TimeoutError);
  await vi.advanceTimersByTimeAsync(1001);
  await assertion;
});
test("keeps the original error when the promise fails before the deadline", async () => {
  await expect(withTimeout(Promise.reject(new Error("boom")), 1000)).rejects.toThrow("boom");
});
test("does not leave a pending timer behind after success", async () => {
  await withTimeout(Promise.resolve(1), 1000);
  expect(vi.getTimerCount()).toBe(0);
});
