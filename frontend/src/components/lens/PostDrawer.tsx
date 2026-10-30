import { formatDay } from "@/lib/dateIt";
import { useEffect, useMemo, useRef, useState } from "react";
import { getLensPosts } from "@/api";
import { Skeleton } from "@/components/ui/skeleton";
import { formatInt } from "@/lib/formatNumber";
import type { LensPost, LensRow } from "@/lib/lens/types";
import { safeHttpUrl } from "@/lib/safeUrl";
import { SENT_CHIP_BG, SENT_CHIP_TEXT } from "./colors";
import { DRAWER_LIMIT, DrawerSort, SentimentFilter, countLine, parentLinkLabel, postLinkLabel, searchNote, searchPosts, selectRows, threadLine } from "./drawerLogic";
import { SearchBox } from "./SearchBox";

const LABEL = { positive: "Positivo", neutral: "Neutro", negative: "Negativo" } as const;
const PILL = "inline-block rounded-full bg-muted px-2 py-0.5 text-[11px] font-medium text-foreground";
const SELECT = "h-8 rounded-[9px] border border-input bg-background px-2 text-[12.5px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

export interface DrawerState { title: string; rows: LensRow[] }

function PostCard({ p }: { p: LensPost }) {
  const url = safeHttpUrl(p.url);
  const line = threadLine(p);
  return (
    <article className="my-2.5 rounded-xl border border-border bg-card p-3">
      <div className="flex flex-wrap items-center gap-2 text-[11.5px] text-muted-foreground">
        <b className="text-foreground">{p.a || "(autore n.d.)"}</b>
        <span>{formatDay(p.d)} · {p.p}</span>
      </div>
      <p className="mt-0.5 text-[11.5px] text-muted-foreground">
        {line.text}
        {line.postUrl && <> · <a href={line.postUrl} target="_blank" rel="noopener noreferrer" aria-label={parentLinkLabel(p)} className="font-semibold text-[hsl(var(--primary-2))] hover:underline">apri il post</a></>}
      </p>
      <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11.5px]">
        {p.s && <span className="inline-block rounded-full px-2 py-0.5 text-[11px] font-semibold" style={{ background: SENT_CHIP_BG[p.s], color: SENT_CHIP_TEXT[p.s] }}>{LABEL[p.s]}</span>}
        {p.themes.map((t) => <span key={`t-${t}`} className={PILL}>{t}</span>)}
        {p.brands.map((b) => <span key={`b-${b}`} className={PILL}>{b}</span>)}
      </div>
      <p className="my-2 whitespace-pre-wrap text-[13.5px] leading-relaxed">{p.text || "(testo non disponibile)"}</p>
      {p.reply && (
        <p className="rounded-lg bg-muted px-2.5 py-2 text-xs text-muted-foreground">
          In risposta a: {p.parent?.x ? p.parent.x.slice(0, 260) : "(testo del post non nel dataset)"}
        </p>
      )}
      <div className="mt-1 flex flex-wrap items-center gap-3 text-[11.5px] text-muted-foreground">
        <span>Reach {formatInt(p.reach)}</span>
        <span>Impatto {formatInt(p.interactions)}</span>
        {url && <a href={url} target="_blank" rel="noopener noreferrer" aria-label={postLinkLabel(p)} className="font-semibold text-[hsl(var(--primary-2))] hover:underline">Apri il post <span aria-hidden="true">↗</span></a>}
      </div>
    </article>
  );
}

/** Right-hand panel with the posts behind a clicked number. Esc / click outside / ✕ close it; focus returns to the opener. */
export function PostDrawer({ projectId, state, onClose }: { projectId: number; state: DrawerState | null; onClose: () => void }) {
  const open = state !== null;
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<DrawerSort>("i");
  const [sent, setSent] = useState<SentimentFilter>("");
  const [posts, setPosts] = useState<LensPost[] | null>(null);
  const [error, setError] = useState(false);
  const panelRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const opener = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!open) return;
    opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setQ(""); setSort("i"); setSent("");
    closeRef.current?.focus();
    return () => { opener.current?.focus?.(); };
  }, [open, state]);

  const sel = useMemo(() => selectRows(state?.rows ?? [], sent, sort), [state, sent, sort]);
  const topKey = sel.top.map((r) => r.id).join(",");

  useEffect(() => {
    if (!open || sel.top.length === 0) { setPosts([]); return; }
    let alive = true;
    setPosts(null); setError(false);
    getLensPosts(projectId, sel.top.map((r) => r.id))
      .then((ps) => { if (alive) setPosts(ps); })
      .catch(() => { if (alive) { setPosts([]); setError(true); } });
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, projectId, topKey]);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") { e.stopPropagation(); onClose(); return; }
    if (e.key !== "Tab" || !panelRef.current) return;
    const f = panelRef.current.querySelectorAll<HTMLElement>("button, a[href], input, select, [tabindex]:not([tabindex='-1'])");
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  };

  if (!state) return null;
  const visible = posts ? searchPosts(posts, q) : [];
  const note = searchNote(q, sel.sorted.length);
  return (
    <div className="fixed inset-0 z-40" onKeyDown={onKeyDown}>
      <div className="absolute inset-0 bg-foreground/40" onClick={onClose} aria-hidden="true" />
      <div ref={panelRef} role="dialog" aria-modal="true" aria-labelledby="lens-drawer-title"
        className="absolute right-0 top-0 flex h-full w-[min(640px,100%)] flex-col bg-background shadow-2xl">
        <div className="relative border-b border-border px-5 pb-3 pt-5">
          <button ref={closeRef} type="button" onClick={onClose} aria-label="Chiudi"
            className="absolute right-4 top-3 grid h-8 w-8 place-items-center rounded-lg text-2xl leading-none text-muted-foreground hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">×</button>
          <h2 id="lens-drawer-title" className="mb-1 mr-10 text-lg font-bold">{state.title}</h2>
          <p className="text-[12.5px] text-muted-foreground" aria-live="polite">{countLine(sel.sorted.length, sel.counts, DRAWER_LIMIT)}</p>
          <div className="mt-2.5 flex flex-wrap items-center gap-2">
            <SearchBox value={q} onChange={setQ} placeholder="Cerca nel testo o nell'autore" ariaLabel="Cerca nelle mention" />
            <select className={SELECT} value={sort} onChange={(e) => setSort(e.target.value as DrawerSort)} aria-label="Ordina per">
              <option value="i">Ordina: impatto</option><option value="r">Ordina: reach</option><option value="d">Ordina: data</option>
            </select>
            <select className={SELECT} value={sent} onChange={(e) => setSent(e.target.value as SentimentFilter)} aria-label="Filtra per sentiment">
              <option value="">Tutti i sentiment</option><option value="positive">Positivi</option><option value="neutral">Neutri</option><option value="negative">Negativi</option>
            </select>
          </div>
          {note && <p className="mt-1.5 text-xs text-muted-foreground">{note}</p>}
        </div>
        <div className="flex-1 overflow-auto bg-muted/40 px-5 pb-8 pt-2">
          {posts === null && <div className="space-y-3 pt-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-24 rounded-xl" />)}</div>}
          {error && <p className="pt-3 text-sm text-destructive" role="alert">Impossibile caricare le mention.</p>}
          {posts !== null && !error && visible.length === 0 && <p className="pt-3 text-sm text-muted-foreground">Nessuna mention con questi filtri.</p>}
          {visible.map((p) => <PostCard key={p.id} p={p} />)}
        </div>
      </div>
    </div>
  );
}
