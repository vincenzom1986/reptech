import { Theme } from "@/api";

export function weakSignals(themes: Theme[]): Theme[] {
  return themes.filter((t) => t.weak_signal.is);
}

const EMERGENT_NEW = Number.MAX_SAFE_INTEGER;
const emergentDelta = (t: Theme): number =>
  t.weak_signal.reasons.includes("emerging") && t.delta_volume_pct === null
    ? EMERGENT_NEW
    : (t.delta_volume_pct ?? 0);

export function sortByFocus(themes: Theme[], focus: string): Theme[] {
  const key = (t: Theme): number[] =>
    focus === "brand"
      ? [t.weak_signal.reasons.includes("very_negative") ? 1 : 0, t.sentiment.neg, t.volume]
      : [emergentDelta(t), t.volume];
  return [...themes].sort((a, b) => {
    const ka = key(a);
    const kb = key(b);
    for (let i = 0; i < ka.length; i++) {
      if (kb[i] !== ka[i]) return kb[i] - ka[i];
    }
    return 0;
  });
}

const REASON_LABEL: Record<string, string> = {
  emerging: "Tema emergente",
  very_negative: "Molto negativo",
  high_engagement: "Alto engagement",
};

export function weakSignalLabel(reason: string): string {
  return REASON_LABEL[reason] ?? reason;
}
