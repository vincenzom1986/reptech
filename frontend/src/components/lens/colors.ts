import type { Sentiment } from "@/lib/lens";

// Sentiment colors come from the design tokens (--pos/--neu/--neg), never from hard-coded hex.
export const SENT_COLOR: Record<Sentiment, string> = {
  positive: "hsl(var(--pos))",
  neutral: "hsl(var(--neu-lens))",
  negative: "hsl(var(--neg))",
};
export const ACCENT_GRADIENT = "linear-gradient(90deg, hsl(var(--primary)), hsl(var(--primary-2)))";
/** Text on a sentiment-coloured chip: white on the saturated pos/neg, dark on the light neutral tint (contrast). */
export const SENT_CHIP_TEXT: Record<Sentiment, string> = {
  positive: "#fff",
  neutral: "hsl(var(--neu-text))",
  negative: "#fff",
};
