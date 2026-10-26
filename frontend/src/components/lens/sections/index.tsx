import type { ComponentType } from "react";
import type { LensSection, SectionCtx } from "../ctx";
import { SintesiSection } from "./SintesiSection";
import { SentimentSection } from "./SentimentSection";
import { ConversazioniSection } from "./ConversazioniSection";
import { ImpattoSection } from "./ImpattoSection";
import { TrafficoSection } from "./TrafficoSection";
import { TemiSection } from "./TemiSection";
import { ReportSection } from "./ReportSection";

// The lens pages, in menu order (Positivo/Neutro/Negativo are tabs of Sentiment, Community of Conversazioni, Trend of Temi e brand).
export const SECTION_COMPONENTS: Record<LensSection, ComponentType<SectionCtx>> = {
  sintesi: SintesiSection,
  sentiment: SentimentSection,
  conversazioni: ConversazioniSection,
  temi: TemiSection,
  impatto: ImpattoSection,
  traffico: TrafficoSection,
  report: ReportSection,
};
