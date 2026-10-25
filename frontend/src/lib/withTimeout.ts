export class TimeoutError extends Error {
  constructor(public readonly ms: number) { super(`timeout after ${ms} ms`); this.name = "TimeoutError"; }
}

/** A slow or lost request must end in an explicit error, never in a spinner or skeleton that lasts forever. */
export function withTimeout<T>(promise: Promise<T>, ms: number): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(() => reject(new TimeoutError(ms)), ms);
    promise.then(
      (v) => { clearTimeout(timer); resolve(v); },
      (e) => { clearTimeout(timer); reject(e); },
    );
  });
}
