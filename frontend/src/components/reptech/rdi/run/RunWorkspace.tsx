import { type ReactNode, useEffect, useRef, useState } from "react";
import type { RdiPreview, RdiRun, RdiSettingsResponse, RdiVersion } from "@/api";
import { cancelRdiRun, downloadRdi, generateRdiSynthetic, getRdiRun, getRdiSettings, previewRdi, retryRdiRun, startRdiRehearsal, startRdiRun } from "@/api";
import { ErrorBlock, InlineMessage, TableSkeleton } from "@/design-system";
import { saveBlob } from "@/lib/reptechFormat";
import { BottomBar, StepScrollArea } from "./BottomBar";
import { DataStepView, DataSummary } from "./DataStep";
import { DeliveryStep } from "./DeliveryStep";
import { ProcessingView } from "./ProcessingStep";
import { ReviewStep } from "./ReviewStep";
import { RunHeader } from "./RunHeader";
import { type Draft, RUN_KEYS, buildOverrides, canStart, draftFiles, emptyDraft, kitDraft, switchSource } from "./draft";
import { ACTIVE } from "./format";
import { type ActionId, STEPS, type Step, bottomBar, initialStep } from "./steps";
import { type ReviewTarget, backToReview, llmModelName, navTarget, reviewMountKey, startReasonFor,
  startRunPolling } from "./workspace";

const msg = (e: unknown) => String((e as Error)?.message ?? e);

/** Area di lavoro a tutta altezza: intestazione con stepper, area del passo che scorre, barra in basso con soli pulsanti.
 *  Chi la monta le dà `key` sul giro: un giro diverso (anche quello creato da «Riprova») è un'area nuova. */
export function RunWorkspace({ runId, onExit, onOpenRun, onRehearsalStarted }: {
  runId: number | null; onExit: () => void; onOpenRun: (id: number) => void;
  /** Prova generale avviata dal passo Dati: si torna all'elenco con la prova generale aperta. */
  onRehearsalStarted?: () => void;
}) {
  const [run, setRun] = useState<RdiRun | null>(null);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [step, setStep] = useState<Step>(0);
  const placed = useRef(false);
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const [preview, setPreview] = useState<RdiPreview | null>(null);
  const [previewBusy, setPreviewBusy] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const previewSeq = useRef(0);
  const [startError, setStartError] = useState<string | null>(null);
  const [settings, setSettings] = useState<RdiSettingsResponse | null>(null);
  const [version, setVersion] = useState<RdiVersion>("corrected");
  const [target, setTarget] = useState<ReviewTarget | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {                                            // giro esistente: lettura e aggiornamento finché è attivo
    if (runId === null) return;
    placed.current = false;
    return startRunPolling(runId, {
      get: getRdiRun,
      onRun: (r) => {
        setRun(r); setLoadErr(null);
        if (!placed.current) { setStep(initialStep(r)); placed.current = true; }
      },
      onError: setLoadErr,
      setTimer: (fn, ms) => setTimeout(fn, ms),
      clearTimer: (h) => clearTimeout(h),
    });
  }, [runId]);

  const active = !!run && ACTIVE.includes(run.status);
  useEffect(() => {                                            // orologio dell'intestazione e dell'elaborazione
    if (!active) return;
    setNow(Date.now());
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [active]);

  useEffect(() => {                                            // nuovo giro: configurazione in uso
    if (runId !== null) return;
    getRdiSettings().then((s) => { setSettings(s); setDraft((d) => ({ ...d, opts: Object.fromEntries(RUN_KEYS.map((k) => [k, s.values[k]])) })); })
      // senza configurazione non c'è nulla da confermare: il giro può partire lo stesso, il server usa il profilo attivo
      .catch((e) => { setErr(`Configurazione non disponibile: ${msg(e)}`); setDraft((d) => ({ ...d, configOk: true })); });
  }, [runId]);

  /** Cambio di passo da barra o intestazione. `keepTarget` solo per «Torna alla revisione» su un caso:
   *  altrimenti la Revisione si riapre dal primo caso da rivedere, non sull'ultimo caso aperto dalla Consegna.
   *  Il fuoco sul passo Revisione lo mette ReviewStep al montaggio: cambiando passo l'area (con `key={step}`) si rimonta. */
  const go = (to: Step, keepTarget = false) => {
    if (to === step) return;
    if (!keepTarget) setTarget(null);
    setErr(null);
    setStep(to);
  };

  /** Anteprima dei file: vale solo l'ultima richiesta (si scartano le risposte di file già sostituiti). */
  const readPreview = (useCols: boolean) => {
    const f = draftFiles(draft);
    if (!f) return;
    const seq = ++previewSeq.current;
    setPreviewBusy(true); setPreviewError(null);
    previewRdi(f, useCols ? draft.trainCols : undefined, useCols ? draft.testCols : undefined)
      .then((p) => {
        if (seq !== previewSeq.current) return;
        setPreview(p);
        if (!useCols) setDraft((d) => ({ ...d, trainCols: p.train?.colonne ?? {}, testCols: p.test?.colonne ?? {}, colsTouched: false }));
      })
      .catch((e) => { if (seq === previewSeq.current) setPreviewError(`Lettura dei file non riuscita: ${msg(e)}`); })
      .finally(() => { if (seq === previewSeq.current) setPreviewBusy(false); });
  };
  useEffect(() => {                                            // anteprima appena ci sono i tre file
    setStartError(null);
    if (draftFiles(draft)) readPreview(false);
    else { previewSeq.current++; setPreview(null); setPreviewError(null); setPreviewBusy(false); }
  }, [draft.train, draft.test, draft.taxonomy, draft.golden]);              // eslint-disable-line react-hooks/exhaustive-deps

  const wrap = (p: Promise<unknown>, prefix = "") => {
    setBusy(true); setErr(null);
    p.catch((e) => setErr(`${prefix}${msg(e)}`)).finally(() => setBusy(false));
  };
  const act = (id: ActionId) => {
    const to = navTarget(id, step, run);
    if (to !== null) { go(to); return; }
    switch (id) {
      case "cancel-draft": onExit(); break;
      case "start": {
        const f = draftFiles(draft);
        if (!f) break;
        // 422/409 del backend (es. «Giro con dati reali bloccato: …»): il `detail` è il messaggio dell'errore.
        setBusy(true); setStartError(null);
        startRdiRun(f, buildOverrides(draft), draft.label || undefined)
          .then((r) => onOpenRun(r.id))
          .catch((e) => setStartError(msg(e)))
          .finally(() => setBusy(false));
        break;
      }
      case "stop":
        if (run) wrap(cancelRdiRun(run.id).then((r) => { if (r.id === runId) setRun(r); }), "Interruzione non riuscita: ");
        break;
      case "retry": if (run) wrap(retryRdiRun(run.id).then((r) => onOpenRun(r.id)), "«Riprova» non riuscito: "); break;
      case "download-all":
        if (run) wrap(downloadRdi(run.id, undefined, version).then(({ blob, name }) => saveBlob(blob, name)), "Download non riuscito: ");
        break;
      default: break;
    }
  };

  let body: ReactNode;
  if (runId !== null && !run) {
    body = loadErr ? <ErrorBlock message={loadErr} /> : <TableSkeleton rows={6} label="Caricamento del giro" />;
  } else if (step === 0 || !run) {
    body = run ? <DataSummary run={run} /> : (
      <DataStepView draft={draft} onChange={(p) => { setStartError(null); setDraft((d) => ({ ...d, ...p })); }} preview={preview} previewBusy={previewBusy}
        onSource={(s) => { setStartError(null); setDraft((d) => switchSource(d, s)); }}
        previewError={previewError} onRetryPreview={() => readPreview(false)} startError={startError}
        settings={settings} busy={busy} onReread={() => readPreview(true)}
        onSynthetic={(p) => wrap(generateRdiSynthetic(p).then((k) => setDraft((d) => kitDraft(d, k, k.label))), "Dati sintetici non generati: ")}
        onRehearsal={() => wrap(startRdiRehearsal(true).then(() => (onRehearsalStarted ?? onExit)()), "Prova generale non avviata: ")} />);
  } else if (step === 1) {
    body = <ProcessingView run={run} now={now} />;
  } else if (step === 2) {
    body = <ReviewStep key={reviewMountKey(target)} runId={run.id} initialTask={target?.task} initialPost={target?.post}
      llmModel={llmModelName(run)} />;
  } else {
    body = <DeliveryStep runId={run.id} version={version} onVersion={setVersion}
      onBackToReview={(task, post) => { const b = backToReview(task, post); setTarget(b.target); go(b.step, true); }} />;
  }

  const bar = bottomBar(step, run, { canStart: canStart(draft, preview), busy,
    startReason: startReasonFor(draft, preview, previewBusy, previewError) });
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <RunHeader run={run} draftLabel={draft.label} step={step} onStep={(s) => go(s)} onBack={onExit} now={now} />
      {/* L'area che scorre viene prima della barra e non la contiene: la barra non copre mai il contenuto. */}
      {/* `key` sul passo: ogni passo si apre dall'inizio, non alla posizione di scorrimento del precedente. */}
      <StepScrollArea key={step} label={`Passo ${STEPS[step]}`}>
        {err && <InlineMessage tone="error" className="mb-4">{err}</InlineMessage>}
        {loadErr && run && <InlineMessage tone="error" className="mb-4">{`Aggiornamento del giro non riuscito: ${loadErr}`}</InlineMessage>}
        {body}
      </StepScrollArea>
      <BottomBar bar={bar} onAction={act} />
    </div>
  );
}
