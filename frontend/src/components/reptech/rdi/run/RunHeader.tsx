import type { RdiRun } from "@/api";
import { PageHeader, StatusBadge, typography } from "@/design-system";
import { cn } from "@/lib/utils";
import { ACTIVE, STATUS_LABEL, STATUS_VARIANT, elapsed } from "./format";
import { Stepper } from "./Stepper";
import type { Step } from "./steps";

export function runSubtitle(run: RdiRun | null): string {
  if (!run) return "Imposta il giro, scegli i dati (file della Banca o sintetici), controllali e avvia l'elaborazione";
  return [`Training ${run.files.train}`, `test ${run.files.test}`, `tassonomia ${run.files.taxonomy}`,
    run.profile ? `profilo ${run.profile}` : ""].filter(Boolean).join(" · ");
}

export function RunHeader({ run, draftLabel, step, onStep, onBack, now }: {
  run: RdiRun | null; draftLabel: string; step: Step; onStep: (s: Step) => void; onBack: () => void; now?: number;
}) {
  const time = run ? elapsed(run, now) : "";
  return (
    <PageHeader band title={run ? run.label || `Giro n. ${run.id}` : draftLabel || "Nuovo giro"} subtitle={runSubtitle(run)}
      breadcrumb={
        <nav aria-label="Percorso" className={typography.caption}>
          <button type="button" className="hover:underline" onClick={onBack}>Classificazione testi</button>
          <span aria-hidden="true"> › </span>
          <span>{run ? `Giro n. ${run.id}` : "Nuovo giro"}</span>
        </nav>}
      actions={<>
        {run?.real_data && <StatusBadge variant="warning">Dati reali</StatusBadge>}
        {run && <StatusBadge variant={STATUS_VARIANT[run.status]} dot={ACTIVE.includes(run.status)}>{STATUS_LABEL[run.status]}</StatusBadge>}
        {time && <span className={cn(typography.caption, "tabular-nums")}>{`⏱ ${time} dall'inizio`}</span>}
      </>}>
      <Stepper current={step} run={run} onStep={onStep} />
    </PageHeader>
  );
}
