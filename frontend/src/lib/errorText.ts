// The server already says why an invitation failed ("già invitato", "già membro"): show that, not a generic line.
export function inviteErrorMessage(err: unknown): string {
  const { status, detail } = (err ?? {}) as { status?: number; detail?: unknown };
  if (typeof detail === "string" && detail) return detail;
  if (status === 403) return "Solo un amministratore può invitare nuovi membri.";
  return "Invito fallito. Riprova.";
}
