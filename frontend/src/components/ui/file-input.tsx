import { useEffect, useRef } from "react";
import { Upload } from "lucide-react";
import { Button } from "@/components/ui/button";

/** Selettore di file in italiano (RNF-ACC-OBB-004): il campo nativo del browser mostrerebbe
 *  "Choose File / No file chosen" nella lingua del browser. Il pulsante è raggiungibile da tastiera. */
export function FileInput({ accept, label, file, onFile, buttonLabel = "Scegli file", showName = true }: {
  accept?: string; label: string; file: File | null; onFile: (f: File | null) => void;
  /** testo del pulsante (es. «Sostituisci file» quando il file c'è già) */
  buttonLabel?: string;
  /** false quando chi lo usa mostra già il nome del file */
  showName?: boolean;
}) {
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => { if (!file && ref.current) ref.current.value = ""; }, [file]);   // si può riscegliere lo stesso file
  return (
    <span className="inline-flex items-center gap-2 text-sm">
      <input ref={ref} type="file" accept={accept} className="sr-only" tabIndex={-1} aria-hidden="true"
        onChange={(e) => onFile(e.target.files?.[0] ?? null)} />
      <Button type="button" size="sm" variant="outline" className="h-8 gap-1" aria-label={`${label}: ${buttonLabel.toLowerCase()}`}
        onClick={() => ref.current?.click()}>
        <Upload className="h-3.5 w-3.5" /> {buttonLabel}
      </Button>
      {showName && <span className="text-muted-foreground" aria-live="polite">{file ? file.name : "Nessun file selezionato"}</span>}
    </span>
  );
}
