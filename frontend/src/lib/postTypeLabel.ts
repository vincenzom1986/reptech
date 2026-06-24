const LABELS: Record<string, string> = {
  post: "Post originale",
  reply: "Reply/commento",
  repost: "Repost/share",
  news: "News/articolo",
  unknown: "Altro",
};

export function postTypeLabel(t: string): string {
  return LABELS[t] ?? t;
}
