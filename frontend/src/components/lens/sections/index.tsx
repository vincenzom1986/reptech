import type { ComponentType } from "react";
import type { LensSection, SectionCtx } from "../ctx";

// PLACEHOLDER: each section is implemented by the sections agent and registered here.
const Soon: ComponentType<SectionCtx> = () => <p className="text-sm text-muted-foreground">Sezione in costruzione.</p>;

export const SECTION_COMPONENTS: Record<LensSection, ComponentType<SectionCtx>> = {
  sintesi: Soon, positivo: Soon, neutro: Soon, negativo: Soon, conversazioni: Soon, community: Soon, trend: Soon, impatto: Soon, report: Soon,
};
