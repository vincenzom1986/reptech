const LABELS: Record<string, string> = {
  brandwatch: "Brandwatch",
  sprinklr: "Sprinklr",
  apify: "Apify",
  rss: "RSS",
  gdelt: "GDELT",
};

export function sourceLabel(tool: string | null | undefined): string {
  const key = (tool ?? "").trim();
  if (!key) return "Import file";
  return LABELS[key.toLowerCase()] ?? key;
}
