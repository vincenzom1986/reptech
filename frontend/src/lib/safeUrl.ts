/** Returns the normalized URL only for http(s) links, otherwise null: post URLs come from imported
 * files and must never be rendered as javascript:, data: or other executable schemes. */
export function safeHttpUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const u = new URL(value.trim());
    return u.protocol === "http:" || u.protocol === "https:" ? u.href : null;
  } catch {
    return null;
  }
}
