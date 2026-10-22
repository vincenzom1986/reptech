import { useEffect, useState } from "react";
import { bwTokenDelete, bwTokenSave, bwTokenStatus } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function BrandwatchTokenSection() {
  const [hasToken, setHasToken] = useState(false);
  const [createdAt, setCreatedAt] = useState<string | null>(null);
  const [value, setValue] = useState("");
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
    if (!value.trim()) return;
    setSaving(true); setError(null); setSuccess(false);
    try {
      await bwTokenSave(value.trim());
      setValue("");
      setSuccess(true);
      await refresh();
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
      await refresh();
    } catch (e) {
      setError(String(e));
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Il tuo token Brandwatch</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-sm text-muted-foreground">
          Inserisci il tuo bearer token personale Brandwatch. È cifrato e usato solo per le tue import.
        </p>
        {hasToken && createdAt && (
          <p className="text-xs text-muted-foreground">
            Token attivo dal: {new Date(createdAt).toLocaleDateString("it-IT")}
          </p>
        )}
        <div className="flex gap-2">
          <input
            type="password"
            className="flex-1 rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-ring"
            placeholder={hasToken ? "Sostituisci token…" : "Incolla il token BW…"}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
          <Button size="sm" onClick={handleSave} disabled={saving || !value.trim()}>
            {saving ? "Salvo…" : "Salva"}
          </Button>
          {hasToken && (
            <Button size="sm" variant="outline" onClick={handleDelete}>
              Rimuovi
            </Button>
          )}
        </div>
        {success && <p className="text-xs text-green-600">Token salvato.</p>}
        {error && <p className="text-xs text-red-600">{error}</p>}
      </CardContent>
    </Card>
  );
}
