import { useState } from "react";
import { changePassword } from "@/api";
import { Button, FormField, InlineMessage, TextInput } from "@/design-system";
import { PasswordRules, passwordProblems } from "@/lib/service";

/** Cambio della password delle utenze locali (RNF-SEC-OBB-003). I campi sono sempre mascherati. */
export function PasswordForm({ rules, onChanged }: { rules?: PasswordRules; onChanged: () => void }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const problems = next ? passwordProblems(next, rules) : [];
  const mismatch = again !== "" && again !== next;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (problems.length || next !== again) return;
    setBusy(true);
    setMsg(null);
    try {
      await changePassword(current, next);
      setCurrent(""); setNext(""); setAgain("");
      setMsg({ ok: true, text: "Password cambiata." });
      onChanged();
    } catch (err) {
      setMsg({ ok: false, text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="max-w-md space-y-3">
      <FormField id="pw-current" label="Password attuale" required>
        <TextInput type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required />
      </FormField>
      <FormField id="pw-new" label="Nuova password" required
        error={problems.length ? `Manca: ${problems.join(", ")}.` : null}
        helper={rules?.strict ? `Almeno ${rules.min_length} caratteri con minuscole, maiuscole, cifre e caratteri speciali; diversa dalle ultime ${rules.history}.` : undefined}>
        <TextInput type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} required />
      </FormField>
      <FormField id="pw-again" label="Ripeti la nuova password" required error={mismatch ? "Le due password non coincidono." : null}>
        <TextInput type="password" autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} required />
      </FormField>
      <div className="flex items-center gap-3">
        <Button type="submit" size="sm" disabled={busy || !current || !next || problems.length > 0 || next !== again}>Cambia password</Button>
        {msg && <InlineMessage tone={msg.ok ? "success" : "error"}>{msg.text}</InlineMessage>}
      </div>
    </form>
  );
}
