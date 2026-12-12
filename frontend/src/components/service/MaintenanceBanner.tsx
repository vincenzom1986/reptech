import { useEffect, useState } from "react";
import { Wrench } from "lucide-react";
import { getCurrentNotices } from "@/api";
import { Notice, noticeText } from "@/lib/service";

/** Avvisi di indisponibilità per manutenzione, in cima a ogni pagina (RNF-LIV-OBB-002): data e ora di
 *  inizio e di fine. Si aggiorna ogni 10 minuti; se la lettura fallisce non mostra nulla. */
export function MaintenanceBanner({ reloadKey = 0 }: { reloadKey?: number }) {
  const [notices, setNotices] = useState<Notice[]>([]);
  useEffect(() => {
    let alive = true;
    const load = () => getCurrentNotices().then((n) => alive && setNotices(n)).catch(() => undefined);
    load();
    const t = window.setInterval(load, 10 * 60 * 1000);
    return () => { alive = false; window.clearInterval(t); };
  }, [reloadKey]);
  return <NoticeList notices={notices} />;
}

export function NoticeList({ notices }: { notices: Notice[] }) {
  if (!notices.length) return null;
  return (
    <div role="status" aria-label="Avvisi di manutenzione" className="border-b border-[hsl(var(--warn)/0.5)] bg-[hsl(var(--warn)/0.12)] px-6 py-2 text-sm">
      {notices.map((n) => (
        <p key={n.id} className="flex items-start gap-2">
          <Wrench className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span><strong className="font-medium">{noticeText(n)}</strong>{n.message && <> {n.message}</>}</span>
        </p>
      ))}
    </div>
  );
}
