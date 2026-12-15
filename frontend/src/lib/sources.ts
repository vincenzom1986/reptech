/** Scelte del pannello Fonti automatiche: RSS, GDELT e i social raccolti con Apify. */

export type SourceChoice = { value: string; label: string; placeholder: string; interval: number };

export const APIFY_PRESETS: { preset: string; label: string; placeholder: string }[] = [
  { preset: "tiktok", label: "TikTok", placeholder: "Parole chiave, es. banca aurora" },
  { preset: "instagram", label: "Instagram", placeholder: "Hashtag o parole chiave, es. #bancaaurora" },
  { preset: "facebook", label: "Facebook", placeholder: "Pagine pubbliche, es. https://www.facebook.com/bancaaurora/" },
  { preset: "x", label: "X / Twitter", placeholder: "Parole chiave, es. \"banca aurora\"" },
  { preset: "linkedin", label: "LinkedIn", placeholder: "Parole chiave, es. banca aurora" },
  { preset: "reddit", label: "Reddit", placeholder: "Parole chiave, es. banca aurora" },
];

export const SOURCE_CHOICES: SourceChoice[] = [
  { value: "rss", label: "Feed RSS/Atom", placeholder: "https://www.testata.it/feed/economia.xml", interval: 60 },
  { value: "gdelt", label: "GDELT (parole chiave)", placeholder: "Parole chiave, es. \"banca aurora\" OR \"credinord\"", interval: 60 },
  // Social a consumo sul credito Apify: di default una raccolta al giorno.
  ...APIFY_PRESETS.map((p) => ({ value: `apify:${p.preset}`, label: `${p.label} (Apify)`, placeholder: p.placeholder, interval: 1440 })),
];

export const isApify = (choice: string) => choice.startsWith("apify:");

export function sourcePayload(choice: string, target: string, name: string, interval: number, maxItems: number) {
  const t = target.trim();
  if (isApify(choice)) {
    const preset = choice.slice("apify:".length);
    const label = APIFY_PRESETS.find((p) => p.preset === preset)?.label ?? preset;
    return { kind: "apify", name: name || `${label}: ${t}`, interval_minutes: interval,
      config: { preset, query: t, max_items: maxItems } };
  }
  if (choice === "gdelt") {
    return { kind: "gdelt", name: name || `GDELT: ${t}`, interval_minutes: interval,
      config: { query: t, language: "it", timespan: "1d" } };
  }
  return { kind: "rss", name: name || t, interval_minutes: interval, config: { url: t } };
}

export function describeSource(s: { kind: string; config: Record<string, unknown> }): string {
  const c = s.config;
  if (s.kind === "gdelt") return `ricerca «${c.query}» · ${c.language} · ultime ${c.timespan}`;
  if (s.kind === "apify") {
    const label = APIFY_PRESETS.find((p) => p.preset === c.preset)?.label ?? String(c.actor ?? c.preset);
    return c.preset === "custom" ? `attore ${c.actor} · max ${c.max_items}` : `${label} · «${c.query}» · max ${c.max_items}`;
  }
  return String(c.url ?? "");
}
