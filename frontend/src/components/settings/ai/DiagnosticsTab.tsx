import { ArrowRight, CircleCheck, PlugZap } from "lucide-react";
import type { AiDeployment, RdiStatus } from "@/api";
import { Button, Card, CardContent, CardHeader, EmptyState, InlineMessage, StatusBadge, typography } from "@/design-system";
import { CheckBadge, ResidencyBadge } from "./DeploymentsCard";
import { DeploymentChecks, formatWhen } from "./aiHelpers";
import { ResidencyWarning } from "./ModelsTab";

/** Versioni mostrate per prime (le altre restano nel dettaglio). */
const KEY_ENV = ["python", "torch", "sentence_transformers", "transformers", "sklearn", "scikit-learn", "bertopic", "litellm", "image"];

export function WorkerCard({ status, error }: { status: RdiStatus | null; error?: string | null }) {
  const w = status?.worker;
  const cache = Object.entries(w?.info?.embedding_in_cache ?? {});
  const env = Object.entries(w?.info?.env ?? {}).filter(([, v]) => v);
  const env1 = [...env.filter(([k]) => KEY_ENV.includes(k)), ...env.filter(([k]) => !KEY_ENV.includes(k))].slice(0, 10);
  return (
    <Card>
      <CardHeader title="Worker ML" description="Il processo che esegue i giri della valutazione su dataset."
        actions={!status ? null : status.inline ? <StatusBadge variant="info">Nel server web (sviluppo)</StatusBadge>
          : w?.online ? <StatusBadge variant="success" dot>Online</StatusBadge> : <StatusBadge variant="danger" dot>Offline</StatusBadge>} />
      <CardContent className="space-y-3 text-sm">
        {error && <InlineMessage tone="error">Stato non disponibile: {error}</InlineMessage>}
        {!status && !error && <p className="text-muted-foreground">Stato non ancora letto: usa «Verifica tutto».</p>}
        {status && (
          <>
            <p>Ultimo segnale: {w?.seen_at ? `${formatWhen(w.seen_at)}${w.age_seconds !== undefined ? ` (${w.age_seconds} s fa)` : ""}` : "mai"}
              {" "}· in coda {status.queue.queued}, in corso {status.queue.running}</p>
            <div>
              <p className={typography.label}>Embedding nella cache del worker</p>
              {cache.length === 0 ? <p className="text-muted-foreground">Nessuna informazione</p> : (
                <ul className="mt-1 flex flex-wrap gap-1.5">
                  {cache.map(([m, ok]) => <li key={m}><StatusBadge variant={ok ? "success" : "neutral"}>{m}{ok ? "" : " · da scaricare"}</StatusBadge></li>)}
                </ul>
              )}
            </div>
            {env1.length > 0 && (
              <div>
                <p className={typography.label}>Versioni</p>
                <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-4 gap-y-0.5 text-xs">
                  {env1.map(([k, v]) => <div key={k} className="contents"><dt className="text-muted-foreground">{k}</dt><dd className="font-mono">{v}</dd></div>)}
                </dl>
              </div>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

export interface DiagnosticsTabProps {
  status: RdiStatus | null;
  statusError?: string | null;
  deployments: AiDeployment[];
  checks: DeploymentChecks;
  problems: string[];
  testingAll: boolean;
  onTestAll: () => void;
  onGoRehearsal?: () => void;
}

export function DiagnosticsTab({ status, statusError, deployments, checks, problems, testingAll, onTestAll, onGoRehearsal }: DiagnosticsTabProps) {
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <WorkerCard status={status} error={statusError} />
      <Card>
        <CardHeader title="Azure AI Foundry" description="Una chiamata minima a ogni deployment dichiarato: raggiungibilità e latenza."
          actions={<Button size="sm" variant="outline" className="h-8 gap-1" disabled={testingAll || deployments.length === 0} onClick={onTestAll}>
            <PlugZap className="h-3.5 w-3.5" /> {testingAll ? "Prove in corso…" : "Prova tutti"}</Button>} />
        <CardContent>
          {deployments.length === 0 ? <EmptyState title="Nessun deployment dichiarato" description="Aggiungili nella scheda Connessioni." /> : (
            <ul className="divide-y divide-border text-sm">
              {deployments.map((d) => (
                <li key={d.name} className="flex flex-wrap items-center gap-2 py-2">
                  <span className="font-medium">{d.name}</span>
                  <span className="text-xs text-muted-foreground">{d.kind === "llm" ? "LLM" : "Embedding"}</span>
                  <ResidencyBadge residency={d.residency} />
                  <span className="ml-auto flex items-center gap-2">
                    {checks[d.name]?.latency_ms !== undefined && !checks[d.name]?.running && <span className="text-xs tabular-nums text-muted-foreground">{checks[d.name]!.latency_ms} ms</span>}
                    <CheckBadge check={checks[d.name]} />
                  </span>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
      <div className="space-y-6">
        {problems.length ? <ResidencyWarning problems={problems} /> : (
          <Card>
            <CardHeader title="Conformità" />
            <CardContent>
              <p role="status" className="flex items-center gap-2 text-sm text-pos"><CircleCheck className="h-4 w-4" aria-hidden="true" /> Configurazione utilizzabile con dati reali</p>
            </CardContent>
          </Card>
        )}
      </div>
      <Card>
        <CardHeader title="Prova generale" description="Kit di prova con golden, anche con Foundry spento: verifica l'intera catena prima del giorno della prova." />
        <CardContent>
          <Button size="sm" className="h-8 gap-1" onClick={onGoRehearsal} disabled={!onGoRehearsal}>
            Vai alla Prova generale <ArrowRight className="h-3.5 w-3.5" /></Button>
        </CardContent>
      </Card>
    </div>
  );
}
