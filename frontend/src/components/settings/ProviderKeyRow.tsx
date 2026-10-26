import { useEffect, useState } from "react";
import { LlmKeyStatus, deleteLlmKey, setLlmKey, testLlmKey, verifyLlmKey } from "@/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { authLine, keyHealth, keyWarnings, requestLine } from "@/lib/keyStatus";

type Busy = null | "save" | "verify" | "test" | "remove";

const HEALTH_TEXT = { ok: "Valida", problem: "Problema", unverified: "Da verificare", none: "Nessuna chiave" } as const;
const HEALTH_CLS = { ok: "bg-pos/15 text-pos", problem: "bg-neg/10 text-neg", unverified: "bg-amber-100 text-amber-900", none: "bg-muted text-muted-foreground" } as const;

/** Pure view of one service key (testable without a browser). */
export function ProviderKeyView({ status, value, onValue, busy, error, onSave, onVerify, onTest, onRemove, timeZone }: {
  status: LlmKeyStatus; value: string; onValue: (v: string) => void; busy: Busy; error?: string | null;
  onSave: () => void; onVerify: () => void; onTest: () => void; onRemove: () => void; timeZone?: string;
}) {
  const health = keyHealth(status);
  const auth = authLine(status, timeZone);
  const req = requestLine(status, timeZone);
  const warnings = keyWarnings(status);
  const name = status.label;
  return (
    <div className="space-y-2 rounded-lg border border-border p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="font-medium">{name}</div>
        <div className="flex items-center gap-2 text-xs">
          <span className="text-muted-foreground">
            {status.configured ? `Chiave salvata nell'app${status.hint ? ` (${status.hint})` : ""}` : "Nessuna chiave salvata"}
          </span>
          {status.configured && <span className={`rounded-full px-2 py-0.5 font-semibold ${HEALTH_CLS[health]}`}>{HEALTH_TEXT[health]}</span>}
        </div>
      </div>
      {auth && (auth.tone === "error"
        ? <p role="alert" className="text-xs text-neg">{auth.text}</p>
        : <p className={`text-xs ${auth.tone === "ok" ? "text-pos" : "text-muted-foreground"}`}>{auth.text}</p>)}
      {req && (req.tone === "error"
        ? <p role="alert" className="text-xs text-neg">{req.text}</p>
        : <p className="text-xs text-pos">{req.text}</p>)}
      {warnings.map((w) => <p key={w} className="text-xs font-medium text-amber-900">Attenzione: {w}</p>)}
      <div className="flex flex-wrap items-center gap-2 pt-1">
        <Input
          type="password"
          aria-label={`Nuova chiave di ${name}`}
          placeholder={status.configured ? "incolla una nuova chiave per sostituirla" : "incolla la chiave"}
          className="max-w-xs"
          value={value}
          onChange={(e) => onValue(e.target.value)}
        />
        <Button type="button" onClick={onSave} disabled={busy !== null || !value.trim()} aria-label={`Salva la chiave di ${name}`}>
          {busy === "save" ? "Salvo e verifico…" : "Salva"}
        </Button>
        {status.configured && (
          <>
            <Button type="button" variant="outline" onClick={onVerify} disabled={busy !== null} aria-label={`Verifica la chiave di ${name}`}>
              {busy === "verify" ? "Verifico…" : "Verifica"}
            </Button>
            <Button type="button" variant="outline" onClick={onTest} disabled={busy !== null} aria-label={`Prova una richiesta con la chiave di ${name}`}>
              {busy === "test" ? "Provo…" : "Prova una richiesta"}
            </Button>
          </>
        )}
        {status.source === "db" && (
          <Button type="button" variant="outline" onClick={onRemove} disabled={busy !== null} aria-label={`Rimuovi la chiave di ${name}`}>Rimuovi</Button>
        )}
      </div>
      {status.configured && (
        <p className="text-xs text-muted-foreground">
          «Verifica» controlla la chiave senza spendere. «Prova una richiesta» fa una richiesta vera al modello: costa pochissimo.
        </p>
      )}
      {error && <p role="alert" className="text-xs text-neg">{error}</p>}
    </div>
  );
}

/** One service key: save (the server verifies it right away), verify for free, try a real request, remove. */
export function ProviderKeyRow({ status, onChanged }: { status: LlmKeyStatus; onChanged: () => void }) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState<Busy>(null);
  const [error, setError] = useState<string | null>(null);
  // the answer of the last action, shown at once; the parent's reload brings the same data back
  const [shown, setShown] = useState<LlmKeyStatus>(status);
  useEffect(() => setShown(status), [status]);

  async function run(kind: Exclude<Busy, null>, fn: () => Promise<LlmKeyStatus | null>, fallback: string) {
    setBusy(kind); setError(null);
    try {
      const next = await fn();
      if (next) setShown(next);
      onChanged();
    } catch (e) {
      setError(e instanceof Error && e.message && !/ failed: \d+$/.test(e.message) ? e.message : fallback);
    } finally { setBusy(null); }
  }

  return (
    <ProviderKeyView
      status={shown} value={value} onValue={setValue} busy={busy} error={error}
      onSave={() => value.trim() && run("save", async () => { const s = await setLlmKey(status.provider, value.trim()); setValue(""); return s; }, "Salvataggio non riuscito. Riprova.")}
      onVerify={() => run("verify", () => verifyLlmKey(status.provider), "Verifica non riuscita. Riprova.")}
      onTest={() => run("test", async () => ({ ...shown, request: await testLlmKey(status.provider) }), "Richiesta di prova non riuscita. Riprova.")}
      onRemove={() => run("remove", async () => { await deleteLlmKey(status.provider); return null; }, "Rimozione non riuscita. Riprova.")}
    />
  );
}
