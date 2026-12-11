import { useState } from "react";
import { useAuthContext } from "@/auth";
import { Card, CardContent, CardHeader, PageHeader, UnderlineTabPanel, UnderlineTabs } from "@/design-system";
import { takeNavIntent } from "@/lib/navIntent";
import { AiSettings } from "./ai/AiSettings";
import { MembersSection } from "./MembersSection";

type Tab = "org" | "ai";

/** Impostazioni: fascia d'intestazione con le schede; «Intelligenza artificiale» solo per admin/owner. */
export function SettingsPanel({ onNavigate }: { onNavigate?: (section: "rt-rdi", tab?: string) => void }) {
  const { me } = useAuthContext();
  const canManage = !!me && (me.user.role === "owner" || me.user.role === "admin");
  const [tab, setTab] = useState<Tab>(() => (takeNavIntent("settings") === "ai" ? "ai" : "org"));
  const current: Tab = canManage ? tab : "org";
  const tabs = canManage
    ? [{ key: "org" as const, label: "Organizzazione" }, { key: "ai" as const, label: "Intelligenza artificiale" }]
    : [{ key: "org" as const, label: "Organizzazione" }];

  return (
    // la fascia bianca va da bordo a bordo: annulla il margine interno (p-6) dell'area principale
    <div className="-m-6 min-h-full">
      <PageHeader band title="Impostazioni" subtitle="Organizzazione, membri e intelligenza artificiale">
        <UnderlineTabs idPrefix="settings" ariaLabel="Sezioni delle impostazioni" tabs={tabs} value={current} onChange={setTab}
          className="-mx-6 border-b-0 px-6" />
      </PageHeader>
      <UnderlineTabPanel idPrefix="settings" value={current} className="space-y-6 p-6">
        {current === "org" && (canManage && me ? <MembersSection me={me} /> : (
          <Card>
            <CardHeader title="Organizzazione" />
            <CardContent>
              <p className="text-sm text-muted-foreground">Solo i responsabili dell'organizzazione gestiscono membri e chiavi.</p>
            </CardContent>
          </Card>
        ))}
        {current === "ai" && <AiSettings onGoRehearsal={onNavigate ? () => onNavigate("rt-rdi", "rehearsal") : undefined} />}
      </UnderlineTabPanel>
    </div>
  );
}
