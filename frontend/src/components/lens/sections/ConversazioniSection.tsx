import { formatDay } from "@/lib/dateIt";
import { autoInsights } from "@/lib/lens/insights";
import { net, pct, ranked, sc, sumReach } from "@/lib/lens/core";
import { threads } from "@/lib/lens/series";
import { formatInt } from "@/lib/formatNumber";
import { DataTable } from "../DataTable";
import { InsightBox } from "../InsightBox";
import { LensCard } from "../LensCard";
import type { SectionCtx } from "../ctx";
import { authorText, linkCell, sentimentText, themesText } from "./convCommon";

export function ConversazioniSection(ctx: SectionCtx) {
  const { rows, prev, filters, payload, drill } = ctx;
  const ins = autoInsights(rows, prev, filters, payload.days, payload.parents).conversazioni;
  const th = threads(rows, payload.parents);
  const top = [...rows].sort((a, b) => b.r - a.r).slice(0, 40);
  const media = rows.filter((r) => r.media).sort((a, b) => b.i - a.i).slice(0, 60);
  const brands = payload.brands.filter((b) => rows.some((r) => r.pr.includes(b)));

  return (
    <div className="space-y-4">
      <InsightBox insights={ins} filters={filters} drill={drill} />
      <LensCard title="Post che generano più conversazione" note={th.length === 0 ? undefined : "Risposte raggruppate per post di origine. Clicca una cella per leggere le risposte."}>
        {th.length === 0 ? (
          <p className="text-xs text-muted-foreground">
            Questa tabella richiede il collegamento al post di origine (link al post padre) nei dati importati: nei file attuali non è presente, quindi non è possibile raggruppare le risposte per post.
          </p>
        ) : (
          <DataTable title="Conversazione" drill={drill}
            head={["Autore post", "Commenti", "Positivi", "Neutri", "Negativi", "Post", "Link"]} numCols={[1, 2, 3, 4]}
            rows={th.map((t) => [
              { v: authorText(t.parent?.a ?? ""), rows: t.rows, title: "Commenti al post" },
              { v: formatInt(t.rows.length), rows: t.rows, title: "Commenti al post" },
              { v: formatInt(t.counts.positive), rows: t.rows.filter((r) => r.s === "positive"), title: "Commenti positivi" },
              { v: formatInt(t.counts.neutral), rows: t.rows.filter((r) => r.s === "neutral"), title: "Commenti neutri" },
              { v: formatInt(t.counts.negative), rows: t.rows.filter((r) => r.s === "negative"), title: "Commenti negativi" },
              { v: <span className="line-clamp-2 max-w-[360px]">{t.parent?.x || "–"}</span>, rows: t.rows, title: "Commenti al post" },
              linkCell(t.parent?.u ?? ""),
            ])}
            rowDrill={th.map((t) => ["Commenti al post", t.rows])} />
        )}
      </LensCard>
      <LensCard title="Contenuti con più reach">
        <DataTable title="Contenuti con più reach" drill={drill} head={["Data", "Canale", "Autore", "Reach", "Sentiment", "Link"]} numCols={[3]}
          rows={top.map((r) => [formatDay(r.d), r.p, authorText(r.a), formatInt(r.r), sentimentText(r.s), linkCell(r.u)])}
          rowDrill={top.map((r) => ["Contenuto", [r]])} />
      </LensCard>
      <LensCard title="Copertura media (news, blog, forum)">
        <DataTable title="Copertura media" drill={drill} head={["Data", "Fonte", "Autore", "Sentiment", "Temi", "Link"]}
          rows={media.map((r) => [formatDay(r.d), r.dom || r.p, authorText(r.a), sentimentText(r.s), themesText(r), linkCell(r.u)])}
          rowDrill={media.map((r) => ["Copertura media", [r]])}
          empty="Nessuna mention da canali media (news, blog, forum) con questi filtri." />
      </LensCard>
      {brands.length > 0 && (
        <LensCard title="Scorecard prodotti">
          <DataTable title="Scorecard prodotti" drill={drill} numCols={[1, 2, 3, 4, 5, 6]}
            head={["Prodotto", "Mention", "Positive", "Neutre", "Negative", "Sentiment netto", "Reach", "Tema principale"]}
            rows={brands.map((b) => {
              const rs = rows.filter((r) => r.pr.includes(b));
              const c = sc(rs);
              const t = ranked(rs, "t")[0];
              return [
                b,
                { v: formatInt(rs.length), rows: rs, title: `Prodotto · ${b}` },
                { v: formatInt(c.positive), rows: rs.filter((r) => r.s === "positive"), title: `${b} · positive` },
                { v: formatInt(c.neutral), rows: rs.filter((r) => r.s === "neutral"), title: `${b} · neutre` },
                { v: formatInt(c.negative), rows: rs.filter((r) => r.s === "negative"), title: `${b} · negative` },
                `${net(c.positive, c.negative)} (${pct(c.negative, rs.length)} neg.)`,
                formatInt(sumReach(rs)),
                t ? { v: `${t[0]} (${formatInt(t[1].length)})`, rows: t[1], title: `${b} · ${t[0]}` } : "–",
              ];
            })} />
        </LensCard>
      )}
    </div>
  );
}
