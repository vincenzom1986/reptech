import { useCallback, useEffect, useRef, useState } from "react";
import { bwTokenStatus, getAiModels, getAiStatus, getIndexConfig, listLlmKeys, listSources } from "@/api";
import { Button } from "@/components/ui/button";
import { LensCard } from "@/components/lens/LensCard";
import { useAuthContext } from "@/auth";
import { buildConnections, type ConnectionInputs, type ConnectionItem, type ConnectionManage, type ConnectionStatus, type ConnectionTarget } from "@/lib/connections";
import { SourcesPanel } from "@/components/sources/SourcesPanel";
import { AiKeysManager } from "./AiKeysManager";
import { BrandwatchManager } from "./BrandwatchManager";
import { BrandsManager } from "./BrandsManager";
import { toggleOpen } from "./connectionsState";

const LOADING: ConnectionInputs = { aiEnabled: null, bwToken: null, bwSync: null, sources: null, llmKeys: null, defaultModel: null, trackedBrands: null };

const STATUS: Record<ConnectionStatus, { label: string; cls: string }> = {
  connected: { label: "Collegato", cls: "bg-pos/15 text-pos" },
  todo: { label: "Da collegare", cls: "bg-neg/10 text-neg" },
  manual: { label: "Import da file", cls: "bg-muted text-muted-foreground" },
  soon: { label: "In arrivo", cls: "bg-muted text-muted-foreground" },
  restricted: { label: "Gestito da admin", cls: "bg-muted text-muted-foreground" },
  unknown: { label: "Stato non disponibile", cls: "bg-muted text-muted-foreground" },
};
const GO_LABEL: Record<ConnectionTarget, string> = { dati: "Apri Dati", report: "Apri Report" };

export const panelId = (m: ConnectionManage) => `connection-panel-${m}`;

function Card({ item, open, onGo, onManage }: { item: ConnectionItem; open: boolean; onGo: (t: ConnectionTarget) => void; onManage: (m: ConnectionManage) => void }) {
  const s = STATUS[item.status];
  return (
    <div className="flex min-w-0 flex-col gap-2 rounded-xl border border-border bg-background p-4">
      <div className="flex items-start justify-between gap-2">
        <h4 className="text-sm font-semibold">{item.title}</h4>
        <span className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ${s.cls}`}>{s.label}</span>
      </div>
      <p className="text-[13px]">{item.detail}</p>
      <p className="text-xs text-muted-foreground">Alimenta: {item.feeds}</p>
      {item.manage && (
        <Button type="button" size="sm" variant="outline" className="mt-auto self-start" aria-expanded={open} aria-controls={open ? panelId(item.manage) : undefined} onClick={() => onManage(item.manage!)}>
          Gestisci
        </Button>
      )}
      {item.go && <Button type="button" size="sm" variant="outline" className="mt-auto self-start" onClick={() => onGo(item.go!)}>{GO_LABEL[item.go]}</Button>}
    </div>
  );
}

const PANEL_TITLE: Record<ConnectionManage, string> = { brandwatch: "Brandwatch API", feeds: "Feed e fonti automatiche", "ai-keys": "Chiavi dei modelli AI", brands: "Brand tracciati" };

/** Tools > Collegamenti: where the data and the AI come from, with the real state of each connection. */
export function ConnectionsPage({ projectId, onGo, focus = null, onCollected }: { projectId: number; onGo: (t: ConnectionTarget) => void; focus?: ConnectionManage | null; onCollected?: () => void }) {
  const { me } = useAuthContext();
  const isAdmin = me?.user.role === "owner" || me?.user.role === "admin";
  const [inputs, setInputs] = useState<ConnectionInputs>(LOADING);
  const [open, setOpen] = useState<ConnectionManage | null>(focus);
  const alive = useRef(true);
  const load = useCallback(() => {
    // one failed call must not break the page: that card just says "stato non disponibile"
    // listSources and listLlmKeys are admin-only: a non-admin call would be a 403 (and an access.denied audit event)
    const skip = <T,>() => Promise.reject<T>(new Error("restricted"));
    Promise.allSettled([bwTokenStatus(), getIndexConfig(projectId), isAdmin ? listSources(projectId) : skip<Awaited<ReturnType<typeof listSources>>>(), isAdmin ? listLlmKeys() : skip<Awaited<ReturnType<typeof listLlmKeys>>>(), getAiModels(), getAiStatus()]).then(([tok, cfg, src, keys, models, ai]) => {
      if (!alive.current) return;
      const sync = cfg.status === "fulfilled" ? cfg.value.bw_sync : undefined;
      setInputs({
        aiEnabled: ai.status === "fulfilled" ? ai.value.enabled : null,
        aiStatus: ai.status === "fulfilled" ? { spent_month_eur: ai.value.spent_month_eur, cap_eur: ai.value.cap_eur } : null,
        bwToken: tok.status === "fulfilled" ? tok.value.has_token : null,
        bwSync: sync ? { enabled: sync.enabled, schedule: sync.schedule, last_synced_at: sync.last_synced_at, next_sync_at: sync.next_sync_at } : null,
        sources: src.status === "fulfilled" ? src.value : null,
        llmKeys: keys.status === "fulfilled" ? keys.value : null,
        defaultModel: models.status === "fulfilled" ? models.value.default : null,
        trackedBrands: cfg.status === "fulfilled" ? (cfg.value.tracked_brands ?? []).map((b) => ({ name: b.name })) : null,
      });
    });
  }, [projectId, isAdmin]);
  useEffect(() => { alive.current = true; load(); return () => { alive.current = false; }; }, [load]);

  // arriving with a target (e.g. from a "go to Collegamenti" link): open that panel and bring it into view
  useEffect(() => { if (focus) setOpen(focus); }, [focus]);
  useEffect(() => {
    if (!open || open !== focus) return;
    const el = document.getElementById(panelId(open));
    if (el && typeof el.scrollIntoView === "function") el.scrollIntoView({ block: "start" });
  }, [open, focus]);

  const onManage = (m: ConnectionManage) => {
    // a panel is being closed or replaced: re-read the card statuses
    if (open !== null) load();
    setOpen(toggleOpen(open, m));
  };

  const groups = buildConnections(inputs, isAdmin);
  return (
    <div className="space-y-4">
      {groups.map((g) => {
        const panel = g.items.some((it) => it.manage === open) ? open : null;
        return (
          <LensCard key={g.id} title={g.title}>
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {g.items.map((it) => <Card key={it.id} item={it} open={!!it.manage && it.manage === open} onGo={onGo} onManage={onManage} />)}
            </div>
            {panel && (
              <div id={panelId(panel)} role="region" aria-label={PANEL_TITLE[panel]} className="mt-4 space-y-3 rounded-xl border border-border bg-card p-4">
                <h4 className="text-sm font-semibold">{PANEL_TITLE[panel]}</h4>
                {panel === "brandwatch" && <BrandwatchManager projectId={projectId} />}
                {panel === "feeds" && <SourcesPanel projectId={projectId} collapsible={false} onCollected={onCollected} />}
                {panel === "ai-keys" && <AiKeysManager />}
                {panel === "brands" && <BrandsManager projectId={projectId} onChanged={load} />}
              </div>
            )}
          </LensCard>
        );
      })}
    </div>
  );
}
