import type { Sentiment } from "@/lib/lens";

// Sentiment colors come from the design tokens (--pos/--neu/--neg), never from hard-coded hex.
export const SENT_COLOR: Record<Sentiment, string> = {
  positive: "hsl(var(--pos))",
  neutral: "hsl(var(--neu-lens))",
  negative: "hsl(var(--neg))",
};
export const ACCENT_GRADIENT = "linear-gradient(90deg, hsl(var(--primary)), hsl(var(--primary-2)))";
/** Background of a small sentiment chip with text: the darker text tokens for pos/neg, so white text reaches 4.5:1
 *  (white on --pos is 3.4:1, on --neg 3.9:1: too little for 11px text); the neutral tint keeps dark text (5.5:1). */
export const SENT_CHIP_BG: Record<Sentiment, string> = {
  positive: "hsl(var(--pos-text))",
  neutral: "hsl(var(--neu-lens))",
  negative: "hsl(var(--neg-text))",
};
/** Text on a sentiment chip (on SENT_CHIP_BG): white on the dark pos/neg, dark on the neutral tint (contrast). */
export const SENT_CHIP_TEXT: Record<Sentiment, string> = {
  positive: "#fff",
  neutral: "hsl(var(--neu-text))",
  negative: "#fff",
};
