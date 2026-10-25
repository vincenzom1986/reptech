import { Branding, DEFAULT_BRANDING } from "./branding";

// The first thing a visitor sees must say what the app does and for whom. The promise is specific to the
// default product; a rebranded instance (BRAND_NAME) gets a neutral headline and its own tagline.
export function loginCopy(brand: Branding): { headline: string; subtitle: string } {
  if (brand.name === DEFAULT_BRANDING.name) {
    return {
      headline: "Trasforma gli export di Brandwatch, Sprinklr e Apify in sentiment, temi e report",
      subtitle: "Per chi fa social listening e comunicazione: indici di reputazione, temi e un report pronto per il management.",
    };
  }
  return { headline: `Accedi a ${brand.name}`, subtitle: brand.tagline || "" };
}
