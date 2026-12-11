import { useCallback, useEffect, useMemo, useState } from "react";
import { ShieldCheck } from "lucide-react";
import {
  AiConfigResponse, AiDeployment, LlmKeyStatus, RdiSettingsResponse, RdiStatus, RdiValues, activateAiProfile, deleteAiProfile,
  getAiConfig, getRdiSettings, getRdiStatus, listLlmKeys, saveAiDeployments, saveAiProfile, saveRdiSettings, testAiDeployment,
} from "@/api";
import { Button, ErrorBlock, PageHeader, StatusBadge, TableSkeleton, UnderlineTabPanel, UnderlineTabs } from "@/design-system";
import { CONNECTION_KEYS, DeploymentChecks, changedKeys, editableKeys, pick } from "./aiHelpers";
import { ConnectionsTab } from "./ConnectionsTab";
import { DiagnosticsTab } from "./DiagnosticsTab";
import { EnginesTab, SaveBar } from "./EnginesTab";
import { ModelsTab } from "./ModelsTab";
import { ProfilesTab } from "./ProfilesTab";

export type AiTab = "connections" | "models" | "engines" | "profiles" | "diagnostics";
export const AI_TABS: { key: AiTab; label: string }[] = [
  { key: "connections", label: "Connessioni" },
  { key: "models", label: "Modelli" },
  { key: "engines", label: "Motori RDI" },
  { key: "profiles", label: "Profili" },
  { key: "diagnostics", label: "Diagnostica" },
];

const errText = (e: unknown) => (e instanceof Error ? e.message : String(e));

export function ActiveProfileBadge({ name, modified }: { name: string | null; modified: boolean }) {
  if (!name) return <StatusBadge variant="neutral">Nessun profilo attivo</StatusBadge>;
  return <StatusBadge variant={modified ? "warning" : "info"} dot>Profilo: {name}{modified ? " · modificato" : ""}</StatusBadge>;
}

/** Impostazioni › Intelligenza artificiale (solo amministratori). Carica i dati e orchestra le schede,
 *  che sono componenti di sola presentazione. */
export function AiSettings({ initialTab = "connections", onGoRehearsal }: { initialTab?: AiTab; onGoRehearsal?: () => void }) {
  const [tab, setTab] = useState<AiTab>(initialTab);
  const [config, setConfig] = useState<AiConfigResponse | null>(null);
  const [settings, setSettings] = useState<RdiSettingsResponse | null>(null);
  const [draft, setDraft] = useState<RdiValues>({});
  const [keys, setKeys] = useState<LlmKeyStatus[]>([]);
  const [keysError, setKeysError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [status, setStatus] = useState<RdiStatus | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [checks, setChecks] = useState<DeploymentChecks>({});
  const [testingAll, setTestingAll] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [reload, setReload] = useState(0);

  const loadKeys = useCallback(() => {
    listLlmKeys().then((k) => { setKeys(k); setKeysError(null); }).catch(() => setKeysError("Impossibile caricare lo stato delle chiavi."));
  }, []);
  const loadConfig = useCallback(() => getAiConfig().then(setConfig), []);
  useEffect(() => {
    setLoadError(null);
    Promise.all([getAiConfig(), getRdiSettings()])
      .then(([c, s]) => { setConfig(c); setSettings(s); setDraft(s.values); })
      .catch((e) => setLoadError(errText(e)));
    loadKeys();
    getRdiStatus().then(setStatus).catch((e) => setStatusError(errText(e)));
  }, [reload, loadKeys]);

  const edKeys = useMemo(() => (settings ? editableKeys(settings.schema) : []), [settings]);
  if (loadError) return <ErrorBlock message={loadError} onRetry={() => setReload((x) => x + 1)} />;
  if (!config || !settings) return <TableSkeleton rows={5} label="Caricamento delle impostazioni di intelligenza artificiale" />;

  const saved = settings.values;
  const dirty = changedKeys(draft, saved, edKeys).length > 0;
  const connectionDirty = changedKeys(draft, saved, CONNECTION_KEYS).length > 0;
  const setField = (k: string, v: string | number | boolean) => { setDraft((d) => ({ ...d, [k]: v })); setSaveMsg(null); };

  /** Salva solo le chiavi indicate, lasciando le altre bozze in sospeso. */
  const persist = async (ks: string[]) => {
    const r = await saveRdiSettings({ ...saved, ...pick(draft, ks) });
    setSettings({ ...settings, values: r.values });
    setDraft((d) => ({ ...d, ...pick(r.values, ks) }));
    await loadConfig().catch(() => undefined);
  };
  const saveEditable = () => {
    setSaving(true); setSaveMsg(null);
    persist(edKeys).then(() => setSaveMsg({ ok: true, text: "Impostazioni salvate" }))
      .catch((e) => setSaveMsg({ ok: false, text: errText(e) })).finally(() => setSaving(false));
  };
  const resetEditable = () => { setDraft((d) => ({ ...d, ...pick(saved, edKeys) })); setSaveMsg(null); };

  const testOne = async (d: AiDeployment) => {
    setChecks((c) => ({ ...c, [d.name]: { ...c[d.name], ok: false, running: true } }));
    const r = await testAiDeployment(d.name, d.kind).catch((e) => ({ ok: false, error: errText(e) }));
    setChecks((c) => ({ ...c, [d.name]: { ...r, running: false } }));
  };
  const testAll = async () => {
    setTestingAll(true);
    await Promise.all(config.deployments.map(testOne));
    setTestingAll(false);
  };
  const verifyAll = async () => {
    setTab("diagnostics");
    setStatusError(null);
    await Promise.all([testAll(), getRdiStatus().then(setStatus).catch((e) => setStatusError(errText(e)))]);
  };
  const reloadAll = async () => {
    const [c, s] = await Promise.all([getAiConfig(), getRdiSettings()]);
    setConfig(c); setSettings(s);
    setDraft((d) => ({ ...s.values, ...pick(d, CONNECTION_KEYS.filter((k) => d[k] !== saved[k])) }));
  };

  return (
    <div className="space-y-6">
      <PageHeader level={2} title="Intelligenza artificiale" subtitle="Connessioni, modelli e motori della valutazione su dataset"
        actions={<>
          <ActiveProfileBadge name={config.active_profile} modified={config.active_modified} />
          <Button size="sm" variant="outline" className="h-8 gap-1" disabled={testingAll} onClick={verifyAll}>
            <ShieldCheck className="h-3.5 w-3.5" /> {testingAll ? "Verifica in corso…" : "Verifica tutto"}</Button>
        </>} />
      <UnderlineTabs idPrefix="ai" ariaLabel="Sezioni dell'intelligenza artificiale" tabs={AI_TABS} value={tab} onChange={setTab} />
      <UnderlineTabPanel idPrefix="ai" value={tab}>
        {tab === "connections" && (
          <ConnectionsTab draft={draft} onDraft={setField} connectionDirty={connectionDirty} onSaveConnection={() => persist(CONNECTION_KEYS)}
            keys={keys} keysError={keysError} onKeysChanged={loadKeys} deployments={config.deployments} checks={checks}
            onTestDeployment={testOne}
            onSaveDeployments={async (list) => { const r = await saveAiDeployments(list); setConfig({ ...config, deployments: r.deployments }); await loadConfig(); }} />
        )}
        {tab === "models" && <ModelsTab settings={settings} models={settings.models} draft={draft} deployments={config.deployments} onChange={setField} />}
        {tab === "engines" && <EnginesTab settings={settings} models={settings.models} draft={draft} onChange={setField} />}
        {(tab === "models" || tab === "engines") && <SaveBar dirty={dirty} saving={saving} msg={saveMsg} onSave={saveEditable} onReset={resetEditable} />}
        {tab === "profiles" && (
          <ProfilesTab profiles={config.profiles} active={config.active_profile} activeModified={config.active_modified} current={saved}
            onSave={async (d, orig) => { await saveAiProfile({ ...d, original_name: orig }); await loadConfig(); }}
            onActivate={async (name) => { await activateAiProfile(name); await reloadAll(); }}
            onDelete={async (name) => { await deleteAiProfile(name); await loadConfig(); }} />
        )}
        {tab === "diagnostics" && (
          <DiagnosticsTab status={status} statusError={statusError} deployments={config.deployments} checks={checks}
            problems={config.residency_problems} testingAll={testingAll} onTestAll={testAll} onGoRehearsal={onGoRehearsal} />
        )}
      </UnderlineTabPanel>
    </div>
  );
}
