/** Dopo un rilascio una pagina già aperta cerca pezzi (chunk) con i nomi della versione vecchia, che il
 * server non ha più: la sezione non si apre. In quel caso si ricarica la pagina una volta (non in loop). */
export const STALE_CHUNK_KEY = "stale-chunk-reload";
const MIN_INTERVAL_MS = 60_000;

export function shouldReloadForStaleChunk(last: string | null, now: number): boolean {
  const t = Number(last);
  return !last || !Number.isFinite(t) || now - t > MIN_INTERVAL_MS;
}

export function installStaleChunkReload(win: Window = window): void {
  win.addEventListener("vite:preloadError", (event) => {
    const store = win.sessionStorage;
    if (!shouldReloadForStaleChunk(store.getItem(STALE_CHUNK_KEY), Date.now())) return;
    store.setItem(STALE_CHUNK_KEY, String(Date.now()));
    event.preventDefault();
    win.location.reload();
  });
}
