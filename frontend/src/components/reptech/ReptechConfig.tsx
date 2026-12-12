import { HelpEditor } from "./config/HelpEditor";
import { FieldRulesEditor } from "./config/FieldRulesEditor";
import { AuditLog } from "./config/AuditLog";
import { RetentionPanel } from "./config/RetentionPanel";

export type ConfigTab = "help" | "rules" | "audit" | "retention";

/** Amministrazione (solo RepTech Supervisor): help online, controlli sui campi, registro di sicurezza,
 *  conservazione dei dati. La parte da mostrare la sceglie il menu. */
export function ReptechConfig({ projectId, tab, initialSection }: { projectId: number; tab: ConfigTab; initialSection?: string }) {
  return tab === "help" ? <HelpEditor initialSection={initialSection} />
    : tab === "rules" ? <FieldRulesEditor projectId={projectId} />
    : tab === "audit" ? <AuditLog /> : <RetentionPanel projectId={projectId} />;
}
