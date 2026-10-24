import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { ExternalLink } from "lucide-react";
import { AnalyticsFilters, Mention, listMentionsFiltered } from "@/api";
import { SlideDrawer } from "@/components/ui/slide-drawer";
import { Skeleton } from "@/components/ui/skeleton";
import { formatInt } from "@/lib/formatNumber";
import { PostsFilter, describePostsFilter, interactionsOf } from "@/lib/postsQuery";
import { sentimentTone } from "@/lib/sentimentTone";
import { safeHttpUrl } from "@/lib/safeUrl";

export interface OpenPostsArgs {
  filter: PostsFilter;
  title?: string;
  /** Azione extra nell'intestazione del drawer, es. «Filtra tutta la dashboard su questo canale». */
  action?: { label: string; run: () => void };
}

interface PostsDrawerApi { openPosts: (args: OpenPostsArgs) => void }

const PostsDrawerContext = createContext<PostsDrawerApi | null>(null);

/** null fuori dalla Dashboard: i widget restano non cliccabili invece di rompersi. */
export function usePostsDrawer(): PostsDrawerApi | null {
  return useContext(PostsDrawerContext);
}

const PAGE = 25;
const TONE: Record<string, string> = {
  pos: "bg-pos/15 text-pos", neg: "bg-neg/15 text-neg", neu: "bg-muted text-muted-foreground", na: "text-muted-foreground",
};

export function PostsDrawerProvider({ projectId, filters, children }: {
  projectId: number; filters: AnalyticsFilters; children: ReactNode;
}) {
  const [req, setReq] = useState<OpenPostsArgs | null>(null);
  const [items, setItems] = useState<Mention[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  const requestId = useRef(0);

  const openPosts = useCallback((args: OpenPostsArgs) => setReq(args), []);
  const close = useCallback(() => setReq(null), []);

  const load = useCallback((offset: number) => {
    if (!req) return;
    const id = ++requestId.current;
    setLoading(true);
    setError(false);
    listMentionsFiltered(projectId, req.filter, filters, { limit: PAGE, offset })
      .then((page) => {
        if (id !== requestId.current) return;
        setTotal(page.total);
        setItems((prev) => (offset === 0 ? page.items : [...prev, ...page.items]));
      })
      .catch(() => { if (id === requestId.current) setError(true); })
      .finally(() => { if (id === requestId.current) setLoading(false); });
  }, [req, projectId, filters]);

  const loadRef = useRef(load);
  loadRef.current = load;
  const key = req ? JSON.stringify([projectId, req.filter, filters]) : null;
  useEffect(() => {
    setItems([]);
    setTotal(0);
    setError(false);
    if (key === null) { requestId.current++; setLoading(false); return; }
    loadRef.current(0);
  }, [key]);

  const title = req ? (req.title ?? describePostsFilter(req.filter)) : "Post";
  const firstLoad = loading && items.length === 0;

  return (
    <PostsDrawerContext.Provider value={{ openPosts }}>
      {children}
      <SlideDrawer open={req !== null} onClose={close} title={title}>
        {req && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-medium tabular-nums" aria-live="polite">
                {firstLoad ? "Carico…" : `${formatInt(total)} post`}
              </span>
              {req.action && (
                <button type="button" onClick={() => { req.action?.run(); close(); }}
                  className="rounded-md border border-border px-2 py-1 text-xs font-medium text-primary hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                  {req.action.label}
                </button>
              )}
            </div>
            <p className="text-xs text-muted-foreground">Rispetta i filtri attivi della dashboard (periodo, brand, spam e duplicati).</p>
            {req.filter.q && (
              <p className="text-xs text-muted-foreground">
                Ricerca per testo contenuto: il totale può superare il conteggio del widget, perché include anche le parole che contengono il termine.
              </p>
            )}
            {error && <p className="text-sm text-neg">Post non disponibili.</p>}
            {firstLoad ? (
              <div className="space-y-2">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-20 rounded-lg" />)}</div>
            ) : items.length === 0 && !error ? (
              <p className="text-sm text-muted-foreground">Nessun post per questi filtri.</p>
            ) : (
              <ul className="space-y-2">
                {items.map((m) => <PostItem key={m.id} m={m} />)}
              </ul>
            )}
            {items.length < total && (
              <button type="button" disabled={loading} onClick={() => load(items.length)}
                className="rounded-md border border-border px-3 py-1.5 text-xs font-medium hover:bg-muted disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                {loading ? "Carico…" : `Carica altri (${formatInt(total - items.length)})`}
              </button>
            )}
          </div>
        )}
      </SlideDrawer>
    </PostsDrawerContext.Provider>
  );
}

function PostItem({ m }: { m: Mention }) {
  const s = sentimentTone(m.sentiment);
  const text = m.text ?? "";
  const inter = interactionsOf(m);
  return (
    <li className="space-y-1 rounded-lg border border-border p-3 text-sm">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
        <span className="font-medium text-foreground">{m.author_handle ?? m.author_name ?? "(sconosciuto)"}</span>
        <span>{m.published_at?.slice(0, 10) ?? "data n/d"}</span>
        {m.channel && <span>{m.channel}</span>}
        <span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${TONE[s.tone]}`}>{s.label}</span>
      </div>
      <p className="whitespace-pre-wrap break-words">{text.length > 200 ? `${text.slice(0, 200)}…` : text || "(senza testo)"}</p>
      <div className="flex items-center gap-3 text-xs text-muted-foreground">
        <span className="tabular-nums">{formatInt(inter)} interazioni</span>
        {safeHttpUrl(m.url) && (
          <a href={safeHttpUrl(m.url) ?? undefined} target="_blank" rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-primary underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
            apri <ExternalLink className="h-3 w-3" aria-hidden="true" />
          </a>
        )}
      </div>
    </li>
  );
}
