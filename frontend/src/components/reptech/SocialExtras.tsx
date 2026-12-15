import { useState } from "react";
import { AuthorStats, PopularityPair, ReptechSocial, TopicRow } from "@/api";
import { Button } from "@/components/ui/button";
import { formatPct } from "@/lib/reptechFormat";
import { MonthlyLine, n, Panel, TopicTable } from "./widgets";

/** Post pubblicati dagli enti (RF-SOCIAL-OBB-014): i cinque indicatori + andamento mensile. */
export function EntityPostsPanel({ e }: { e: ReptechSocial["entity_posts"] }) {
  const rows: [string, number | undefined, string?][] = [
    ["Post pubblicati dagli enti", e.total],
    ["di cui repost esclusi", e.no_repost, e.reposts !== undefined ? `${n(e.reposts)} repost` : undefined],
    ["Inviati a utenti specifici", e.to_users, `${formatPct(e.to_users_pct)} dei post · risposte o citazioni @`],
    ["Risposte a post di utenti privati", e.replies_to_private],
    ["Che citano un utente con menzione esplicita (@)", e.citing_users],
  ];
  return (
    <Panel title="Post pubblicati dagli enti" hint="Post degli account ufficiali degli enti del Dizionario Enti. «Inviati a utenti specifici»: risposte a un post (per id del post padre o risposta abbinata a un'interlocuzione) o post che citano un utente con @. I repost sono riconosciuti dal tipo di post o dal prefisso «RT @».">
      <table className="w-full text-sm">
        <caption className="sr-only">Indicatori sui post degli enti</caption>
        <tbody>
          {rows.map(([label, v, sub]) => (
            <tr key={label} className="border-b last:border-0">
              <th scope="row" className="py-1.5 text-left font-normal">{label}{sub && <span className="block text-xs text-muted-foreground">{sub}</span>}</th>
              <td className="py-1.5 text-right tabular-nums font-medium">{v === undefined ? "—" : n(v)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-3"><MonthlyLine data={e.monthly} dataKey="count" name="Post degli enti" /></div>
    </Panel>
  );
}

/** Repost e like per tipo di menzione, con evidenza degli utenti privati (RF-SOCIAL-OBB-013). */
export function PopularityByMention({ pop }: { pop: ReptechSocial["posts"]["popularity"] }) {
  const lines: [string, PopularityPair | undefined][] = [
    ["Menzione esplicita", pop.explicit], ["di cui utenti privati", pop.explicit_private],
    ["Menzione implicita", pop.implicit], ["di cui utenti privati", pop.implicit_private],
    ["Tutti i post", pop.all], ["di cui utenti privati", pop.private],
  ];
  const avg = (v: number | null | undefined) => (v === null || v === undefined ? "—" : v.toLocaleString("it-IT", { maximumFractionDigits: 2 }));
  return (
    <Panel title="Repost e like per tipo di menzione" hint="Totali e medie per post, distinti per menzione esplicita (l'utente si rivolge all'account dell'ente) e implicita (l'ente è solo nominato), con separata evidenza degli utenti privati. Le medie sono calcolate sui post per cui il dato è disponibile.">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <caption className="sr-only">Repost e like per tipo di menzione</caption>
          <thead className="text-xs text-muted-foreground">
            <tr><th scope="col" className="py-1 text-left font-medium">Post</th><th scope="col" className="text-right font-medium">Repost</th>
              <th scope="col" className="text-right font-medium">medi</th><th scope="col" className="text-right font-medium">Like</th>
              <th scope="col" className="text-right font-medium">medi</th></tr>
          </thead>
          <tbody>
            {lines.map(([label, p], i) => (
              <tr key={i} className={i % 2 ? "text-muted-foreground" : "border-t"}>
                <th scope="row" className={`py-1 text-left font-normal ${i % 2 ? "pl-4" : ""}`}>{label}</th>
                <td className="text-right tabular-nums">{p ? n(p.reposts.total) : "—"}</td>
                <td className="text-right tabular-nums">{avg(p?.reposts.avg)}</td>
                <td className="text-right tabular-nums">{p ? n(p.likes.total) : "—"}</td>
                <td className="text-right tabular-nums">{avg(p?.likes.avg)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

/** Topic dei post con scelta "tutti / solo utenti privati" (RF-SOCIAL-OBB-012). */
export function TopicsWithPrivate({ all, priv, onPick }: { all: TopicRow[]; priv?: TopicRow[]; onPick: (t: string) => void }) {
  const [onlyPrivate, setOnlyPrivate] = useState(false);
  return (
    <Panel title="Post per topic e sentiment" hint="Clic su un topic per filtrare. «Solo utenti privati» esclude i post di account non privati (es. testate)."
      action={priv && (
        <div className="flex gap-1" role="group" aria-label="Autori dei post">
          <Button size="sm" variant={onlyPrivate ? "ghost" : "secondary"} className="h-7" aria-pressed={!onlyPrivate} onClick={() => setOnlyPrivate(false)}>Tutti</Button>
          <Button size="sm" variant={onlyPrivate ? "secondary" : "ghost"} className="h-7" aria-pressed={onlyPrivate} onClick={() => setOnlyPrivate(true)}>Solo utenti privati</Button>
        </div>
      )}>
      <TopicTable items={onlyPrivate && priv ? priv : all} onPick={onPick} />
    </Panel>
  );
}

/** Post inviati dallo stesso utente verso uno o più enti (RF-SOCIAL-OBB-015). */
export function AuthorsPanel({ title, a, hint }: { title: string; a: AuthorStats; hint: string }) {
  return (
    <Panel title={title} hint={hint}>
      <dl className="mb-3 grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
        {([["Utenti distinti", n(a.users)], ["Con più di un post", n(a.multi_post_users)],
           ["Verso più enti", n(a.multi_entity_users)],
           ["Post medi per utente", a.avg_posts_per_user === null ? "—" : a.avg_posts_per_user.toLocaleString("it-IT")]] as const)
          .map(([k, v]) => (
            <div key={k}><dt className="text-xs text-muted-foreground">{k}</dt><dd className="text-base font-semibold tabular-nums">{v}</dd></div>
          ))}
      </dl>
      {a.top.length > 0 && (
        <table className="w-full text-sm">
          <caption className="sr-only">Utenti più attivi</caption>
          <thead className="text-xs text-muted-foreground">
            <tr><th scope="col" className="py-1 text-left font-medium">Utente</th><th scope="col" className="text-right font-medium">Post</th>
              <th scope="col" className="pl-3 text-left font-medium">Enti</th></tr>
          </thead>
          <tbody>
            {a.top.map((t) => (
              <tr key={`${t.channel ?? ""}|${t.author}`} className="border-t">
                <td className="py-1">{t.author}{t.channel && <span className="ml-1 text-xs text-muted-foreground">· {t.channel}</span>}</td>
                <td className="text-right tabular-nums">{n(t.posts)}</td>
                <td className="pl-3 text-xs">{(t.entity_names ?? t.entities).join(", ") || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  );
}
