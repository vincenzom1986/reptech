import { useState } from "react";
import { Button } from "@/components/ui/button";
import { HelpEditor } from "./config/HelpEditor";
import { FieldRulesEditor } from "./config/FieldRulesEditor";
import { AuditLog } from "./config/AuditLog";

/** Configurazione (solo RepTech Supervisor): help online, controlli sui campi, registro di sicurezza. */
export function ReptechConfig({ projectId, initialSection }: { projectId: number; initialSection?: string }) {
  const [tab, setTab] = useState<"help" | "rules" | "audit">("help");
  return (
    <div className="space-y-4">
      <div className="flex gap-1" role="group" aria-label="Parti della configurazione">
        <Button size="sm" className="h-8" variant={tab === "help" ? "default" : "outline"} aria-pressed={tab === "help"} onClick={() => setTab("help")}>Help online</Button>
        <Button size="sm" className="h-8" variant={tab === "rules" ? "default" : "outline"} aria-pressed={tab === "rules"} onClick={() => setTab("rules")}>Controlli sui campi</Button>
        <Button size="sm" className="h-8" variant={tab === "audit" ? "default" : "outline"} aria-pressed={tab === "audit"} onClick={() => setTab("audit")}>Registro di sicurezza</Button>
      </div>
      {tab === "help" ? <HelpEditor initialSection={initialSection} />
        : tab === "rules" ? <FieldRulesEditor projectId={projectId} /> : <AuditLog />}
    </div>
  );
}
