import type { ComponentType } from "react";
import type { LensSection, SectionCtx } from "../ctx";
import { SintesiSection } from "./SintesiSection";
import { PositivoSection } from "./PositivoSection";
import { NeutroSection } from "./NeutroSection";
import { NegativoSection } from "./NegativoSection";
import { ConversazioniSection } from "./ConversazioniSection";
import { CommunitySection } from "./CommunitySection";
import { TrendSection } from "./TrendSection";
import { ImpattoSection } from "./ImpattoSection";
import { TrafficoSection } from "./TrafficoSection";
import { TemiSection } from "./TemiSection";
import { ReportSection } from "./ReportSection";

// The 9 sections of the VeraLab structure, in menu order.
export const SECTION_COMPONENTS: Record<LensSection, ComponentType<SectionCtx>> = {
  sintesi: SintesiSection,
  positivo: PositivoSection,
  neutro: NeutroSection,
  negativo: NegativoSection,
  conversazioni: ConversazioniSection,
  community: CommunitySection,
  trend: TrendSection,
  temi: TemiSection,
  impatto: ImpattoSection,
  traffico: TrafficoSection,
  report: ReportSection,
};
