import { useEffect, useState } from "react";
import { bwTokenDelete, bwTokenSave, bwTokenStatus } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function BrandwatchTokenSection({ onChanged }: { onChanged?: () => void } = {}) {
  const [hasToken, setHasToken] = useState(false);
  const [createdAt, setCreatedAt] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  async function refresh() {
    try {
      const s = await bwTokenStatus();
      setHasToken(s.has_token);
      setCreatedAt(s.created_at);
    } catch {}
  }

  useEffect(() => { refresh(); }, []);

  async function handleSave() {
    if (!email.trim() || !password.trim()) return;
    setSaving(true); setError(null); setSuccess(false);
    try {
      await bwTokenSave(email.trim(), password);
      setEmail(""); setPassword("");
      setSuccess(true);
      await refresh();
      onChanged?.();
    } catch (e) {
      setError(String(e));
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete() {
    setError(null);
    try {
      await bwTokenDelete();
      setSuccess(false);
      await refresh();
      onChanged?.();
    } catch (e) {
      setError(String(e));
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Connessione Brandwatch</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-sm text-muted-foreground">
          Inserisci le credenziali del tuo account Brandwatch. Il token viene ottenuto automaticamente e salvato cifrato.
        </p>
        {hasToken && createdAt && (
          <p className="text-xs text-pos font-medium">
            ✓ Connesso — credenziali salvate il {new Date(createdAt).toLocaleDateString("it-IT")}
          </p>
        )}
        <div className="flex flex-col gap-2">
          <input
            type="email"
            className="rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-ring"
            placeholder="Email Brandwatch"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="username"
          />
          <input
            type="password"
            className="rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-ring"
            placeholder={hasToken ? "Password (lascia vuoto per mantenere quella attuale)" : "Password Brandwatch"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
          />
          <div className="flex gap-2">
            <Button size="sm" onClick={handleSave} disabled={saving || !email.trim() || !password.trim()}>
              {saving ? "Connessione…" : hasToken ? "Aggiorna credenziali" : "Connetti"}
            </Button>
            {hasToken && (
              <Button size="sm" variant="outline" onClick={handleDelete}>
                Disconnetti
              </Button>
            )}
          </div>
        </div>
        {success && <p role="status" className="text-xs text-pos">Connesso a Brandwatch.</p>}
        {error && <p className="text-xs text-red-600">{error}</p>}
      </CardContent>
    </Card>
  );
}
