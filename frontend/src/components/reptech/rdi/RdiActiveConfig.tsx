import { useEffect, useState } from "react";
import { Settings2 } from "lucide-react";
import { RdiValues, getAiConfig, getRdiSettings } from "@/api";
import { useAuthContext } from "@/auth";
import { Button, Card, CardContent, CardHeader, ErrorBlock, StatusBadge, TableSkeleton, typography } from "@/design-system";
import { profileSummary } from "@/components/settings/ai/aiHelpers";

export interface ActiveConfig { activeProfile: string | null; modified: boolean; values: RdiValues; problems: string[] | null }

/** Configurazione in uso (sola lettura): la modifica è in Impostazioni › Intelligenza artificiale. */
export function ActiveConfigCard({ config, canEdit, onOpenSettings }: { config: ActiveConfig; canEdit: boolean; onOpenSettings?: () => void }) {
  return (
    <Card>
      <CardHeader title="Configurazione in uso" description="Valori di partenza di ogni nuova valutazione; nel passo «Opzioni e avvio» si cambiano per il singolo giro."
        actions={canEdit && onOpenSettings ? (
          <Button size="sm" className="h-8 gap-1" onClick={onOpenSettings}>
            <Settings2 className="h-3.5 w-3.5" /> Apri Impostazioni › Intelligenza artificiale</Button>) : undefined} />
      <CardContent className="space-y-3 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          <span className={typography.label}>Profilo</span>
          {config.activeProfile
            ? <StatusBadge variant={config.modified ? "warning" : "info"} dot>{config.activeProfile}{config.modified ? " · modificato" : ""}</StatusBadge>
            : <StatusBadge variant="neutral">{config.problems === null ? "Non visibile" : "Nessun profilo attivo"}</StatusBadge>}
        </div>
        <p><span className={`${typography.label} mr-2`}>Riepilogo</span>{profileSummary(config.values)}</p>
        {config.problems && config.problems.length > 0 && (
          <div role="alert" className="text-warn">
            <p className="font-medium">Non utilizzabile con dati reali:</p>
            <ul className="list-disc pl-5">{config.problems.map((p) => <li key={p}>{p}</li>)}</ul>
          </div>
        )}
        {!canEdit && <p className={typography.caption}>Le impostazioni le modifica un amministratore dell'organizzazione.</p>}
      </CardContent>
    </Card>
  );
}

export function RdiActiveConfig({ onOpenSettings }: { onOpenSettings?: () => void }) {
  const { me } = useAuthContext();
  const admin = !!me && (me.user.role === "owner" || me.user.role === "admin");
  const [cfg, setCfg] = useState<ActiveConfig | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    setErr(null);
    const load = admin
      ? getAiConfig().then((c) => ({ activeProfile: c.active_profile, modified: c.active_modified, values: c.current, problems: c.residency_problems }))
      : getRdiSettings().then((s) => ({ activeProfile: null, modified: false, values: s.values, problems: null }));
    load.then(setCfg).catch((e) => setErr(String(e.message ?? e)));
  }, [admin, reload]);
  if (err) return <ErrorBlock message={err} onRetry={() => setReload((x) => x + 1)} />;
  if (!cfg) return <TableSkeleton rows={2} />;
  return <ActiveConfigCard config={cfg} canEdit={admin} onOpenSettings={onOpenSettings} />;
}
