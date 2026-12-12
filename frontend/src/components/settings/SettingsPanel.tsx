import { useAuthContext } from "@/auth";
import { Card, CardContent, CardHeader, PageHeader } from "@/design-system";
import { MembersSection } from "./MembersSection";

/** Organizzazione: membri e ruoli. Le chiavi dei modelli sono in «Modelli AI». */
export function SettingsPanel({ title = "Organizzazione" }: { title?: string }) {
  const { me } = useAuthContext();
  const canManage = !!me && (me.user.role === "owner" || me.user.role === "admin");

  return (
    // la fascia bianca va da bordo a bordo: annulla il margine interno (p-6) dell'area principale
    <div className="-m-6 min-h-full">
      <PageHeader band title={title} subtitle="Membri e ruoli dell'organizzazione" />
      <div className="space-y-6 p-6">
        {canManage && me ? <MembersSection me={me} /> : (
          <Card>
            <CardHeader title="Organizzazione" />
            <CardContent>
              <p className="text-sm text-muted-foreground">Solo i responsabili dell'organizzazione gestiscono membri e chiavi.</p>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
