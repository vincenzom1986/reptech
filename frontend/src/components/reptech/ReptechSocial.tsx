import { ReptechFilters, ReptechSocial as SocialData, getReptechSocial } from "@/api";
import { formatMinutes, formatPct, formatScore } from "@/lib/reptechFormat";
import { GeneralTopics } from "./GeneralTopics";
import { MentionReader } from "./MentionReader";
import { Kpi, MonthlyKindChart, MonthlyLine, n, Panel, PopularityBlock, SentimentDistribution, TopicTable } from "./widgets";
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
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Post degli utenti nel tempo" hint="Numero di post al mese, distinti per menzione esplicita e implicita."><MonthlyKindChart data={p.monthly} /></Panel>
        <Panel title="Sentiment dei post"><SentimentDistribution split={p.sentiment} /></Panel>
        <Panel title="Post per topic e sentiment" hint="Clic su un topic per filtrare."><TopicTable items={p.topics} onPick={pickTopic} /></Panel>
        <Panel title="Repost e like dei post" hint="Totale, media per post e andamento mensile della media.">
          <div className="space-y-4">
            <PopularityBlock label="Repost" p={p.popularity.all.reposts} />
            <PopularityBlock label="Like" p={p.popularity.all.likes} />
          </div>
        </Panel>
        <Panel title="Post degli enti nel tempo"><MonthlyLine data={e.monthly} dataKey="count" name="Post degli enti" /></Panel>
      </div>
      {p.general_topics && !given && (
        <Panel title="Topic generali nei post" hint="Argomenti individuati senza regole prestabilite (topic modelling non supervisionato) sui post degli utenti, con il nome dell'ente mascherato.">
          <GeneralTopics projectId={projectId} items={p.general_topics} />
        </Panel>
      )}

      <h3 className="pt-2 text-base font-semibold">Interlocuzioni</h3>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi label="Interlocuzioni" value={n(i.total)} sub={`${n(i.explicit)} esplicite · ${n(i.implicit)} implicite`} />
        <Kpi label="Reiterazioni" value={n(i.reiterations)} sub={`${formatPct(i.reiterations_pct)} delle interlocuzioni`}
          hint="Lo stesso utente riapre un'interlocuzione verso lo stesso ente, sullo stesso tema, entro 7 giorni." />
        <Kpi label="Esplicite con risposta dell'ente" value={formatPct(i.explicit_answered_pct)} sub={`${n(i.explicit_answered)} su ${n(i.explicit)}`} />
        <Kpi label="Tempo medio di prima risposta" value={formatMinutes(i.avg_first_response_minutes)}
          hint="Dalla pubblicazione del post dell'utente alla prima risposta dell'account dell'ente (dai metadati del thread o, in mancanza, dalla risposta che cita l'utente entro 7 giorni)." />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Interlocuzioni nel tempo"><MonthlyKindChart data={i.monthly} /></Panel>
        <Panel title="Sentiment delle interlocuzioni"><SentimentDistribution split={i.sentiment} /></Panel>
        <Panel title="Interlocuzioni per topic"><TopicTable items={i.topics} onPick={pickTopic} /></Panel>
        <Panel title="Repost e like delle interlocuzioni">
          <div className="space-y-4">
            <PopularityBlock label="Repost" p={i.popularity.reposts} />
            <PopularityBlock label="Like" p={i.popularity.likes} />
          </div>
        </Panel>
      </div>
      <p className="text-xs text-muted-foreground">Esito favorevole e tempi di risoluzione: in arrivo con l'analisi del passaggio in privato e della risoluzione.</p>
      {showReader && <MentionReader projectId={projectId} filters={filters} />}
    </div>
  );
}
