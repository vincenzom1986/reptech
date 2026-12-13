import { ReptechFilters, ReptechSocial as SocialData, getReptechSocial } from "@/api";
import { AlertTriangle } from "lucide-react";
import { OUTCOME_COLOR, OUTCOME_LABEL, OUTCOME_ORDER, formatMinutes, formatPct, formatScore, socialAnomalyText } from "@/lib/reptechFormat";
import { GeneralTopics } from "./GeneralTopics";
import { ToneBreakdown } from "./ToneBreakdown";
import { MentionReader } from "./MentionReader";
import { AuthorsPanel, EntityPostsPanel, PopularityByMention, TopicsWithPrivate } from "./SocialExtras";
import { Kpi, MonthlyKindChart, n, Panel, PopularityBlock, SentimentDistribution, TopicTable } from "./widgets";
import { useReptech } from "./useReptech";

/** Sezione "social media e altre interazioni digitali" (RF-WEB-DASH-SOC-OBB-001…010). */
export function ReptechSocial({ projectId, filters, onFilters, data: given, showReader = true }: {
  projectId: number; filters: ReptechFilters; onFilters: (f: ReptechFilters) => void; data?: SocialData; showReader?: boolean;
}) {
  const loaded = useReptech(() => (given ? Promise.resolve(given) : getReptechSocial(projectId, filters)), [projectId, filters, !!given]);
  const d = given ?? loaded.data;
  if (loaded.error && !given) return <p className="text-sm text-destructive">Errore: {loaded.error}</p>;
  if (!d) return <p className="text-sm text-muted-foreground">Caricamento…</p>;
  const p = d.posts, i = d.interlocutions, e = d.entity_posts;
  const pickTopic = (t: string) => onFilters({ ...filters, topics: [t] });
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi label="Post degli utenti" value={n(p.total)} sub={`di cui utenti privati ${n(p.private)}`} />
        <Kpi label="Menzioni implicite" value={formatPct(p.implicit_pct)} sub={`${n(p.implicit)} implicite · ${n(p.explicit)} esplicite`}
          hint="Implicita: l'ente è solo nominato nel testo; esplicita: l'utente si rivolge all'account dell'ente." />
        <Kpi label="Score di sentiment medio" value={formatScore(p.avg_score)} sub={`utenti privati ${formatScore(p.avg_score_private)}`}
          hint="Media degli score da -1 (fortemente negativo) a +1 (fortemente positivo)." />
        <Kpi label="Post degli enti verso utenti" value={n(e.to_users)} sub={`${formatPct(e.to_users_pct)} dei ${n(e.total)} post degli enti`} />
      </div>
      {!given && (d.anomalies?.length ?? 0) > 0 && (
        <Panel title="Anomalie sui social" hint="Crescita repentina, per ente, di interlocuzioni, repost o like dei post degli utenti: valore del mese oltre 2 deviazioni standard sopra la media dei mesi precedenti (almeno 3 mesi di storia; soglie minime 3 interlocuzioni, 10 repost o like).">
          <ul className="space-y-1.5 text-sm">
            {d.anomalies!.map((a) => (
              <li key={`${a.kind}-${a.entity}-${a.month}`} className="flex items-start gap-2">
                <AlertTriangle className={`mt-0.5 h-4 w-4 shrink-0 ${a.kind === "interlocutions" ? "text-neg" : "text-amber-500"}`} />
                <span>{socialAnomalyText(a)}</span>
              </li>
            ))}
          </ul>
        </Panel>
      )}
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Post degli utenti nel tempo" hint="Numero di post al mese, distinti per menzione esplicita e implicita."><MonthlyKindChart data={p.monthly} /></Panel>
        <Panel title="Sentiment dei post"><SentimentDistribution split={p.sentiment} /></Panel>
        <TopicsWithPrivate all={p.topics} priv={p.topics_private} onPick={pickTopic} />
        <Panel title="Repost e like dei post" hint="Totale, media per post e andamento mensile della media. La media è calcolata sui post per cui il dato è disponibile.">
          <div className="space-y-4">
            <PopularityBlock label="Repost" p={p.popularity.all.reposts} />
            <PopularityBlock label="Like" p={p.popularity.all.likes} />
          </div>
        </Panel>
        <EntityPostsPanel e={e} />
        {p.popularity.private && <PopularityByMention pop={p.popularity} />}
        {p.authors && <AuthorsPanel title="Utenti che scrivono agli enti" a={p.authors}
          hint="Post inviati dallo stesso utente verso uno o più enti vigilati: utenti distinti, utenti con più post, utenti che si rivolgono a più enti e i più attivi." />}
        {p.tones && (
          <Panel title="Tono dei post" hint="Atteggiamento con cui l'utente si rivolge all'ente (come lo dice), distinto dal sentiment (cosa ne pensa). Un tono per post, con confidenza ed evidenze testuali visibili nel lettore dei contenuti. Il tono affina anche il sentiment (es. l'ironia).">
            <ToneBreakdown items={p.tones} />
            {(p.tone_refined ?? 0) > 0 && <p className="mt-2 text-xs text-muted-foreground">Sentiment affinato dal tono su {n(p.tone_refined ?? 0)} post (ironia, rabbia o minaccia).</p>}
          </Panel>
        )}
      </div>
      {p.general_topics && !given && (
        <Panel title="Topic generali nei post" hint="Argomenti individuati senza regole prestabilite (topic modelling non supervisionato) sui post degli utenti, con il nome dell'ente mascherato.">
          <GeneralTopics projectId={projectId} items={p.general_topics} />
        </Panel>
      )}

      <h3 className="pt-2 text-base font-semibold">Interlocuzioni</h3>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi label="Interlocuzioni" value={n(i.total)} sub={`${n(i.explicit)} esplicite · ${n(i.implicit)} implicite`} />
        <Kpi label="Reiterazioni" value={n(i.reiterations)}
          sub={`${formatPct(i.reiterations_pct)} delle interlocuzioni · di cui ${n(i.reiterations_same_topic ?? 0)} sullo stesso argomento`}
          hint="Lo stesso utente si rivolge di nuovo allo stesso ente entro la finestra di reiterazione dall'invio precedente (7 giorni, se il Supervisore non l'ha modificata). «Sullo stesso argomento»: nella stessa finestra aveva già scritto sullo stesso ambito di tutela." />
        <Kpi label="Esplicite con risposta dell'ente" value={formatPct(i.explicit_answered_pct)} sub={`${n(i.explicit_answered)} su ${n(i.explicit)}`} />
        <Kpi label="Tempo medio di prima risposta" value={formatMinutes(i.avg_first_response_minutes)}
          hint="Dalla pubblicazione del post dell'utente alla prima risposta dell'account dell'ente (il primo nel tempo tra il post collegato dai metadati del thread, a qualunque distanza, e il post che cita l'utente entro la finestra di risposta: 7 giorni, se il Supervisore non l'ha modificata)." />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Interlocuzioni nel tempo"><MonthlyKindChart data={i.monthly} /></Panel>
        <Panel title="Sentiment delle interlocuzioni"><SentimentDistribution split={i.sentiment} /></Panel>
        <Panel title="Interlocuzioni per topic"><TopicTable items={i.topics} onPick={pickTopic} /></Panel>
        {i.tones && <Panel title="Tono delle interlocuzioni" hint="Il tono distingue, a parità di problema, chi chiede aiuto da chi è esasperato, arrabbiato o annuncia un reclamo: segnala le interlocuzioni più a rischio di escalation.">
          <ToneBreakdown items={i.tones} />
        </Panel>}
        {i.general_topics && i.general_topics.length > 0 && !given && (
          <Panel title="Topic generali nelle interlocuzioni" hint="Gli stessi topic non supervisionati dei post, ristretti alle sole interlocuzioni: fanno emergere i temi da cui nascono le segnalazioni.">
            <GeneralTopics projectId={projectId} items={i.general_topics} showStatus={false} />
          </Panel>
        )}
        {i.authors && <AuthorsPanel title="Utenti con più interlocuzioni" a={i.authors}
          hint="Interlocuzioni aperte dallo stesso utente verso uno o più enti." />}
        <Panel title="Repost e like delle interlocuzioni">
          <div className="space-y-4">
            <PopularityBlock label="Repost" p={i.popularity.reposts} />
            <PopularityBlock label="Like" p={i.popularity.likes} />
          </div>
        </Panel>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi label="Esito positivo" value={formatPct(i.resolved_pct)} sub={`${n(i.resolved)} su ${n(i.answered)} interlocuzioni con risposta`}
          hint="Quota di interlocuzioni risolte sul totale di quelle che hanno ricevuto risposta: l'utente dichiara risolto o ringrazia (o scrive in positivo verso l'ente), oppure l'ente conferma la risoluzione, entro la finestra dell'esito dalla risposta (14 giorni, se il Supervisore non l'ha modificata)." />
        <Kpi label="Tempo medio di risoluzione" value={formatMinutes(i.avg_resolution_minutes)}
          hint="Dalla pubblicazione del post dell'utente al contenuto che attesta l'esito positivo." />
        <Kpi label="Interlocuzioni passate in privato" value={n(i.private_handoff)}
          sub={`${formatPct(i.answered ? (100 * i.private_handoff) / i.answered : null)} delle interlocuzioni con risposta · ${n(i.outcomes.in_privato)} senza seguito pubblico`}
          hint="Interlocuzioni la cui risposta dell'ente invita a proseguire in DM, messaggio privato, e-mail o numero verde. Se poi non segue altro in pubblico l'esito non è osservabile e resta 'in privato, senza seguito'." />
        <Kpi label="Esito negativo" value={n(i.outcomes.negativo)}
          hint="Dopo la risposta l'utente dichiara che il problema persiste, scrive in negativo verso l'ente o riapre l'interlocuzione sullo stesso tema." />
      </div>
      <Panel title="Esito delle interlocuzioni con risposta" hint="Primo segnale decisivo dopo la risposta dell'ente, entro la finestra dell'esito (14 giorni, se il Supervisore non l'ha modificata).">
        <OutcomeBar outcomes={i.outcomes} />
      </Panel>
      {showReader && <MentionReader projectId={projectId} filters={filters} />}
    </div>
  );
}

function OutcomeBar({ outcomes }: { outcomes: Record<string, number> }) {
  const total = OUTCOME_ORDER.reduce((a, k) => a + (outcomes[k] ?? 0), 0);
  if (!total) return <p className="text-sm text-muted-foreground">Nessuna interlocuzione con risposta nel perimetro selezionato.</p>;
  return (
    <div className="space-y-2">
      <div className="flex h-4 overflow-hidden rounded">
        {OUTCOME_ORDER.map((k) => (outcomes[k] ?? 0) > 0 && (
          <div key={k} style={{ width: `${(100 * outcomes[k]) / total}%`, background: OUTCOME_COLOR[k] }} title={`${OUTCOME_LABEL[k]}: ${outcomes[k]}`} />
        ))}
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
        {OUTCOME_ORDER.map((k) => (
          <span key={k} className="inline-flex items-center gap-1">
            <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: OUTCOME_COLOR[k] }} />
            {OUTCOME_LABEL[k]} <span className="tabular-nums text-muted-foreground">{n(outcomes[k] ?? 0)} ({formatPct((100 * (outcomes[k] ?? 0)) / total)})</span>
          </span>
        ))}
      </div>
    </div>
  );
}
