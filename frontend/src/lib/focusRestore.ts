/** Remember the focused element now; the returned function gives focus back to it (used when a dialog closes). */
export function rememberFocus(doc: Document = document): () => void {
  const prev = doc.activeElement as HTMLElement | null;
  return () => { if (prev && typeof prev.focus === "function") prev.focus(); };
}
