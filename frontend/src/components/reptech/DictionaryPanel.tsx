import { useCallback, useEffect, useRef, useState } from "react";
import { Download, Trash2, Upload } from "lucide-react";
import { DictionaryUpload, deleteDictionary, dictionaryFileUrl, listDictionaries, uploadDictionary } from "@/api";
import { useAuthContext } from "@/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Panel } from "./widgets";

const KIND_LABEL = { enti: "Dizionario Enti", tematico: "Dizionario Tematico" } as const;

/** Caricamento dei dizionari con log (RF-WEB-INTER-OBB-002): file, note (max 200), cestino entro il giorno 10. */
export function DictionaryPanel({ projectId, kind, onChanged }: {
  projectId: number; kind: "enti" | "tematico"; onChanged?: () => void;
}) {
  const { me } = useAuthContext();
  const supervisor = me?.user.role === "admin" || me?.user.role === "owner";
  const [log, setLog] = useState<DictionaryUpload[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [note, setNote] = useState("");
  const [applyNow, setApplyNow] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const refresh = useCallback(() => {
    listDictionaries(projectId, kind).then(setLog).catch(() => setLog([]));
  }, [projectId, kind]);
  useEffect(refresh, [refresh]);

  async function send() {
    if (!file) return;
    setBusy(true); setMsg(null);
    try {
      const up = await uploadDictionary(projectId, kind, file, note, applyNow);
      setMsg(up.status === "valid"
        ? { ok: true, text: `Caricato: valido dal ${new Date(up.effective_from).toLocaleDateString("it-IT")}${up.applied_now ? " (applicato subito — solo demo)" : ""}. Arricchimento avviato.` }
        : { ok: false, text: `File non valido: ${up.errors.join("; ")}` });
      setFile(null); setNote(""); if (input.current) input.current.value = "";
      refresh(); onChanged?.();
    } catch (e) {
      setMsg({ ok: false, text: String((e as Error).message) });
    } finally { setBusy(false); }
  }

  async function remove(id: number) {
    try { await deleteDictionary(projectId, id); refresh(); onChanged?.(); }
    catch (e) { setMsg({ ok: false, text: String((e as Error).message) }); }
  }

  return (
    <Panel title={KIND_LABEL[kind]}
      hint="I caricamenti entro il giorno 10 del mese si applicano dal mese successivo, quelli dopo il 10 dal mese seguente. La cancellazione è possibile solo entro il giorno 10 e prima dell'entrata in vigore.">
      {supervisor ? (
        <div className="mb-4 flex flex-wrap items-end gap-2">
          <input ref={input} type="file" accept=".json,application/json" aria-label={`File ${KIND_LABEL[kind]}`}
            className="text-sm file:mr-2 file:rounded-md file:border file:bg-background file:px-2 file:py-1 file:text-sm"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          <Input value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} placeholder="Note (max 200 caratteri)"
            aria-label="Note di caricamento" className="h-8 w-64" />
          <label className="flex items-center gap-1 text-xs text-muted-foreground" title="Solo per demo: la versione vale dal mese corrente">
            <input type="checkbox" checked={applyNow} onChange={(e) => setApplyNow(e.target.checked)} /> Applica subito (demo)
          </label>
          <Button size="sm" className="h-8 gap-1" disabled={!file || busy} onClick={send}><Upload className="h-3.5 w-3.5" /> Carica</Button>
        </div>
      ) : <p className="mb-3 text-xs text-muted-foreground">Il caricamento è riservato al ruolo Supervisor.</p>}
      {msg && <p className={`mb-3 text-sm ${msg.ok ? "text-pos" : "text-destructive"}`} role="status">{msg.text}</p>}
      {log.length === 0 ? <p className="text-sm text-muted-foreground">Nessun caricamento.</p> : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b text-xs text-muted-foreground">
              <tr><th className="px-2 py-1.5 text-left font-medium">Data e ora</th><th className="px-2 py-1.5 text-left font-medium">Utente</th>
                <th className="px-2 py-1.5 text-left font-medium">File</th><th className="px-2 py-1.5 text-left font-medium">Note</th>
                <th className="px-2 py-1.5 text-left font-medium">Stato</th><th className="px-2 py-1.5" /></tr>
            </thead>
            <tbody>
              {log.map((u) => (
                <tr key={u.id} className={`border-b last:border-0 ${u.deleted ? "opacity-50" : ""}`}>
                  <td className="px-2 py-1.5 whitespace-nowrap">{u.uploaded_at ? new Date(u.uploaded_at + "Z").toLocaleString("it-IT") : "—"}</td>
                  <td className="px-2 py-1.5">{u.user ?? "—"}</td>
                  <td className="px-2 py-1.5"><a className="inline-flex items-center gap-1 text-primary hover:underline" href={dictionaryFileUrl(projectId, u.id)}>
                    <Download className="h-3 w-3" />{u.filename}</a></td>
                  <td className="px-2 py-1.5 text-muted-foreground">{u.note ?? ""}</td>
                  <td className="px-2 py-1.5 text-xs">
                    {u.deleted ? "cancellato" : u.status === "invalid" ? <span className="text-destructive" title={u.errors.join("\n")}>non valido</span>
                      : u.in_force ? <span className="text-pos">in vigore</span>
                      : `dal ${new Date(u.effective_from).toLocaleDateString("it-IT")}`}
                  </td>
                  <td className="px-2 py-1.5 text-right">
                    {supervisor && !u.deleted && (
                      <button type="button" aria-label="Cancella caricamento" disabled={!u.can_delete}
                        title={u.can_delete ? "Cancella" : "Cancellazione possibile solo entro il giorno 10 e prima dell'entrata in vigore"}
                        onClick={() => remove(u.id)} className="text-muted-foreground hover:text-destructive disabled:opacity-30">
                        <Trash2 className="h-3.5 w-3.5" /></button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}
