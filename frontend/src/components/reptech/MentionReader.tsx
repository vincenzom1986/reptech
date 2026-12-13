import { useState } from "react";
import { ExternalLink, Reply } from "lucide-react";
import { MentionQuery, ReptechFilters, ReptechMention, ReptechMentionKind, listReptechMentions } from "@/api";
import { Button } from "@/components/ui/button";
import { authorStatusText, formatMinutes, formatScore, interlocutionTimes, languageText, scoreMethodText, SCORE_METHOD_HINT, MATCH_METHOD_LABEL, OUTCOME_COLOR, OUTCOME_LABEL, OUTCOME_TEXT, TONE_COLOR, TONE_LABEL, TONE_TEXT, chipStyle, confidenceText, SENTIMENT_COLORS, SENTIMENT_SHORT, topicLabel } from "@/lib/reptechFormat";
import { Panel } from "./widgets";
import { useReptech } from "./useReptech";
import { FieldMessage } from "./FieldMessage";
import { useFieldRules } from "./useFieldRules";

const KINDS: { id: ReptechMentionKind; label: string }[] = [
  { id: "interlocutions", label: "Interlocuzioni" },
  { id: "posts", label: "Post degli utenti" },
  { id: "entity_posts", label: "Post degli enti" },
  { id: "articles", label: "Articoli" },
];
const PAGE = 20;

/** Lettura del testo completo dei contenuti che soddisfano i filtri (RF-WEB-DASH-SOC-OBB-010, NEWS-OBB-005).
 *  Chi cambia `query` rimonta il componente con `key` (la paginazione riparte da capo). */
export function MentionReader({ projectId, filters, initialKind = "interlocutions", kinds = KINDS, query = {},
  initialOrder = "date", title = "Contenuti", onClear }: {
  projectId: number; filters: ReptechFilters; initialKind?: ReptechMentionKind; kinds?: typeof KINDS;
  query?: Omit<MentionQuery, "order">; initialOrder?: "date" | "sentiment"; title?: string; onClear?: () => void;
}) {
  const [kind, setKind] = useState<ReptechMentionKind>(initialKind);
  const [order, setOrder] = useState<"date" | "sentiment">(initialOrder);
  const [offset, setOffset] = useState(0);
  const [draft, setDraft] = useState("");
  const [search, setSearch] = useState("");
  const [searchErr, setSearchErr] = useState<string | null>(null);
  const check = useFieldRules(projectId);
  const q = { ...query, order, ...(search ? { search } : {}) };
  const applySearch = (e?: React.FormEvent) => {
    e?.preventDefault();
    const bad = draft.trim() ? check("contenuti.ricerca", draft) : null;
    setSearchErr(bad);
    if (!bad) { setSearch(draft.trim()); setOffset(0); }
  };
  const { data, loading, error } = useReptech(() => listReptechMentions(projectId, filters, kind, PAGE, offset, q),
    [projectId, filters, kind, offset, q]);
  return (
    <Panel title={title} hint="Testo completo dei contenuti che soddisfano i filtri, con fonte, sentiment, topic (e parole chiave che lo hanno determinato) e la risposta dell'ente abbinata.">
      <div className="mb-3 flex flex-wrap items-center gap-1">
        {kinds.length > 1 && kinds.map((k) => (
          <Button key={k.id} size="sm" variant={k.id === kind ? "default" : "outline"} className="h-7"
            onClick={() => { setKind(k.id); setOffset(0); }}>{k.label}</Button>
        ))}
        <span className="ml-auto flex items-center gap-1 text-xs text-muted-foreground">
          Ordina:
          <Button size="sm" variant={order === "date" ? "secondary" : "ghost"} className="h-7" onClick={() => { setOrder("date"); setOffset(0); }}>più recenti</Button>
          <Button size="sm" variant={order === "sentiment" ? "secondary" : "ghost"} className="h-7" onClick={() => { setOrder("sentiment"); setOffset(0); }}>più negativi</Button>
        </span>
      </div>
      <form role="search" className="mb-3 flex flex-wrap items-start gap-2" onSubmit={applySearch}>
        <div className="space-y-1">
          <input type="search" aria-label="Cerca nel testo dei contenuti" placeholder="Cerca nel testo (es. rimborso)"
            className="h-8 w-72 rounded-md border bg-background px-2 text-sm" value={draft}
            onChange={(e) => { setDraft(e.target.value); setSearchErr(null); if (!e.target.value) { setSearch(""); setOffset(0); } }}
            aria-invalid={!!searchErr} aria-describedby={searchErr ? "ricerca-err" : undefined} />
          <FieldMessage id="ricerca-err" message={searchErr} />
        </div>
        <Button type="submit" size="sm" variant="outline" className="h-8">Cerca</Button>
        {search && <span className="self-center text-xs text-muted-foreground">risultati per «{search}»</span>}
      </form>
      {(query.keyword || query.general_topic !== undefined) && (
        <p className="mb-2 text-xs text-muted-foreground">
          Filtrati per {query.keyword ? <>parola chiave <b className="text-foreground">«{query.keyword}»</b></> : "topic generale"}
          {onClear && <button type="button" className="ml-2 text-primary hover:underline" onClick={onClear}>rimuovi</button>}
        </p>
      )}
      {error && <p className="text-sm text-destructive">Errore: {error}</p>}
      {loading && !data && <p className="text-sm text-muted-foreground">Caricamento…</p>}
      {data && data.rows.length === 0 && <p className="text-sm text-muted-foreground">Nessun contenuto con questi filtri.</p>}
      <ul className="divide-y">
        {data?.rows.map((m) => (
          <li key={m.id} className="space-y-1.5 py-3 text-sm">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
              <span className="font-medium text-foreground">{m.author ?? "—"}</span>
              {authorStatusText(m) && (
                <span className="rounded border px-1.5"
                  title={m.is_private_user
                    ? "Autore di un post che non è un ente, non è nell'elenco degli account non privati e che la fonte non dichiara come account non privato"
                    : "I post di questo account restano nei totali ma non tra le evidenze degli utenti privati"}>
                  {authorStatusText(m)}
                </span>
              )}
              <span>{m.channel ?? "—"}</span>
              <span>{m.published_at ? new Date(m.published_at).toLocaleString("it-IT") : "—"}</span>
              {languageText(m.language, m.language_origin) && (
                <span title={m.language_origin === "dedotta" ? "La fonte non indica la lingua: è dedotta dalle parole più frequenti del testo" : undefined}>
                  {languageText(m.language, m.language_origin)}
                </span>
              )}
              {m.entity_name && <span className="rounded bg-muted px-1.5">{m.entity_name}{m.mention_kind ? ` · ${m.mention_kind === "explicit" ? "esplicita" : "implicita"}` : ""}</span>}
              {m.sentiment_class && (
                <span className="rounded px-1.5" style={chipStyle(SENTIMENT_COLORS[m.sentiment_class])}
                  title={m.sentiment_rationale ?? undefined}>
                  {SENTIMENT_SHORT[m.sentiment_class]} {formatScore(m.sentiment_score)}
                </span>
              )}
              {m.sentiment_class && scoreMethodText(m.sentiment_score_method) && (
                <span className="text-muted-foreground" title={SCORE_METHOD_HINT[m.sentiment_score_method ?? ""]}>
                  score: {scoreMethodText(m.sentiment_score_method)}
                </span>
              )}
              {m.tone && (
                <span className="rounded px-1.5" style={chipStyle(TONE_COLOR[m.tone], TONE_TEXT[m.tone])}
                  title={`Tono: ${TONE_LABEL[m.tone] ?? m.tone} · confidenza ${confidenceText(m.tone_confidence)}${m.tone_evidence?.length ? ` · evidenze: ${m.tone_evidence.join(", ")}` : ""}${m.tone_source ? ` · ${m.tone_source}` : ""}`}>
                  {TONE_LABEL[m.tone] ?? m.tone}
                </span>
              )}
              {m.topic && <span className="rounded border px-1.5" title={m.topic_evidence.length ? `Parole chiave: ${m.topic_evidence.join(", ")}` : undefined}>{topicLabel(m.topic)}</span>}
              {m.url && <a href={m.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-primary underline underline-offset-2">fonte <ExternalLink className="h-3 w-3" /></a>}
            </div>
            {m.title && <p className="font-medium">{m.title}</p>}
            <p className="whitespace-pre-wrap">{m.text}</p>
            {m.topic_evidence.length > 0 && <p className="text-xs text-muted-foreground">Topic determinato da: {m.topic_evidence.join(", ")}</p>}
            {m.tone && m.tone !== "neutro" && (m.tone_evidence?.length ?? 0) > 0 && (
              <p className="text-xs text-muted-foreground">Tono «{TONE_LABEL[m.tone] ?? m.tone}» (confidenza {confidenceText(m.tone_confidence)}) da: {m.tone_evidence!.join(", ")}</p>
            )}
            {m.sentiment_refined_from && <p className="text-xs text-muted-foreground">Sentiment affinato dal tono (dal modello: {m.sentiment_refined_from})</p>}
            {m.interlocution && <InterlocutionBox i={m.interlocution} />}
          </li>
        ))}
      </ul>
      {data && data.total > PAGE && (
        <div className="mt-3 flex items-center justify-between text-xs text-muted-foreground">
          <span>{offset + 1}–{Math.min(offset + PAGE, data.total)} di {data.total.toLocaleString("it-IT")}</span>
          <div className="flex gap-1">
            <Button size="sm" variant="outline" className="h-7" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Precedenti</Button>
            <Button size="sm" variant="outline" className="h-7" disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>Successivi</Button>
          </div>
        </div>
      )}
    </Panel>
  );
}

/** Riquadro dell'interlocuzione nel lettore: risposta dell'ente, esito (anche senza risposta, con la
 *  spiegazione quando lo dà un post dell'ente), tempi e reiterazione. */
export function InterlocutionBox({ i }: { i: NonNullable<ReptechMention["interlocution"]> }) {
  return (
    <div className="rounded-md border-l-2 border-primary/60 bg-muted/40 p-2 text-xs">
      {i.response_text ? (
        <>
          <div className="flex items-center gap-1 font-medium"><Reply className="h-3 w-3" /> Risposta dell'ente dopo {formatMinutes(i.response_minutes)}
            <span className="font-normal text-muted-foreground">— {MATCH_METHOD_LABEL[i.match_method] ?? i.match_method}</span></div>
          <p className="mt-1 whitespace-pre-wrap">{i.response_text}</p>
        </>
      ) : <span className="text-muted-foreground">Nessuna risposta dell'ente rilevata</span>}
      {/* l'esito può esserci anche senza risposta dell'ente */}
      {i.outcome && (
        <p className="mt-1">
          <span className="rounded px-1.5 font-medium" style={chipStyle(OUTCOME_COLOR[i.outcome], OUTCOME_TEXT[i.outcome])}>{OUTCOME_LABEL[i.outcome] ?? i.outcome}</span>
          {i.resolution_minutes != null && <span className="ml-1 text-muted-foreground">risolta in {formatMinutes(i.resolution_minutes)}</span>}
          {i.outcome_text && <span className="ml-1 italic text-muted-foreground">«{i.outcome_text}»</span>}
        </p>
      )}
      {/* esito positivo senza risposta dato da un post dell'ente (decisione Q17): spiegazione del servizio */}
      {i.outcome_note && <p className="mt-1 text-muted-foreground">{i.outcome_note}</p>}
      {interlocutionTimes(i).length > 0 && (
        <p className="mt-1 text-muted-foreground" title="Tempi misurati dall'interlocuzione: intervento = primo post dell'ente che invita in privato o dichiara la risoluzione">
          Tempi dall'interlocuzione: {interlocutionTimes(i).join(" · ")}
        </p>
      )}
      {i.reiteration && <p className="mt-1 font-medium text-neg">{i.reiteration_same_topic
        ? "Reiterazione: l'utente aveva già scritto a questo ente, sullo stesso argomento, entro la finestra di reiterazione (7 giorni, se non modificata)"
        : "Reiterazione: l'utente aveva già scritto a questo ente entro la finestra di reiterazione (7 giorni, se non modificata), non sullo stesso argomento"}</p>}
    </div>
  );
}
