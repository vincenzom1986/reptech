import { useState } from "react";
import { LlmKeyStatus, deleteLlmKey, setLlmKey, testLlmKey } from "@/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function ProviderKeyRow({ status, onChanged }: { status: LlmKeyStatus; onChanged: () => void }) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [test, setTest] = useState<{ ok: boolean; error?: string } | null>(null);

  async function save() {
    if (!value.trim()) return;
    setBusy(true);
    try { await setLlmKey(status.provider, value.trim()); setValue(""); setTest(null); onChanged(); }
    finally { setBusy(false); }
  }
  async function remove() {
    setBusy(true);
    try { await deleteLlmKey(status.provider); setTest(null); onChanged(); }
    finally { setBusy(false); }
  }
  async function check() {
    setBusy(true);
    try { setTest(await testLlmKey(status.provider)); }
    finally { setBusy(false); }
  }

  return (
    <div className="rounded-lg border border-border p-4">
      <div className="flex items-center justify-between">
        <div className="font-medium">{status.label}</div>
        <div className="text-xs">
          {status.configured ? (
            <span className="text-emerald-600">
              ✓ configurato{status.source === "env" ? " · da .env" : " · in-app"}{status.hint ? ` (${status.hint})` : ""}
            </span>
          ) : (
            <span className="text-muted-foreground">non configurato</span>
          )}
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Input
          type="password"
          placeholder="incolla la chiave API"
          className="max-w-xs"
          value={value}
          onChange={(e) => setValue(e.target.value)}
        />
        <Button onClick={save} disabled={busy || !value.trim()}>Salva</Button>
        <Button variant="outline" onClick={check} disabled={busy || !status.configured}>Testa</Button>
        {status.source === "db" && (
          <Button variant="outline" onClick={remove} disabled={busy}>Rimuovi</Button>
        )}
      </div>
      {test && (
        <p className={`mt-2 text-xs ${test.ok ? "text-emerald-600" : "text-red-600"}`}>
          {test.ok ? "✓ Chiave valida" : `✗ ${test.error ?? "Test fallito"}`}
        </p>
      )}
    </div>
  );
}
