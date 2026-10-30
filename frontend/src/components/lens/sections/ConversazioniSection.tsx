import { useId, useMemo } from "react";
import { formatDay } from "@/lib/dateIt";
import { CONV_TAB_INSIGHTS } from "@/lib/lens/briefing";
import { autoInsights } from "@/lib/lens/insights";
import { net, pct, ranked, sc, sumReach } from "@/lib/lens/core";
import { people, threadGroups } from "@/lib/lens/series";
import type { ThreadRow } from "@/lib/lens/series";
import type { Sentiment } from "@/lib/lens/types";
import { CONVERSAZIONI_TABS } from "@/lib/nav";
import { formatInt } from "@/lib/formatNumber";
import { DataTable } from "../DataTable";
import type { Cell } from "../DataTable";
import { InsightBox } from "../InsightBox";
import { LensCard } from "../LensCard";
import { TabPanel, Tabs } from "../Tabs";
import type { SectionCtx } from "../ctx";
import { MENTION_HEAD, MENTION_NUM, mentionCells, mentionDrill } from "./common";
import { authorText, linkCell, postOwnerText, sentimentText, themesText } from "./convCommon";
import { neutralQuestions, topByImpact } from "./kpis";
import { WhoSpeaksCard } from "./WhoSpeaksCard";

/** Post rilevanti: contents with the most reach + the products scorecard */
function RilevantiTab({ rows, payload, drill }: SectionCtx) {
  const top = [...rows].sort((a, b) => b.r - a.r).slice(0, 40);
  const brands = payload.brands.filter((b) => rows.some((r) => r.pr.includes(b)));
  return (
    <div className="space-y-4">
      <LensCard title="Contenuti con più reach">
        <DataTable title="Contenuti con più reach" drill={drill} head={["Data", "Canale", "Autore", "Reach", "Sentiment", "Link"]} numCols={[3]}
          rows={top.map((r) => [formatDay(r.d), r.p, authorText(r.a), formatInt(r.r), sentimentText(r.s), linkCell(r.u, "apri", authorText(r.a))])}
          rowDrill={top.map((r) => [`Contenuto di ${authorText(r.a)} su ${r.p} del ${formatDay(r.d)}`, [r]])} />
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

export const THREADS_SHOWN = 50;
/** first n characters, cut on a word, with "…" when shortened */
export function excerpt(s: string, n: number): string {
  const t = s.replace(/\s+/g, " ").trim();
  if (t.length <= n) return t;
  const cut = t.slice(0, n);
  const sp = cut.lastIndexOf(" ");
  return `${(sp > n / 2 ? cut.slice(0, sp) : cut).trimEnd()}…`;
}
export const NO_THREADS_TEXT = "Nessun commento collegato a un post con questi filtri. I collegamenti tra commenti e post arrivano dai dati Brandwatch (o da file con le colonne del post di origine).";

/** one row of the Risposte table: the post cell and the number cells open the comments (all, or only those of a sentiment) */
export function threadCells(t: ThreadRow): Cell[] {
  const title = t.owner ? `Commenti al post di @${t.owner}` : "Commenti al post";
  const text = (t.parent?.x ?? "").slice(0, 180);
  // the accessible name replaces the cell content: an excerpt keeps posts of the same owner distinguishable
  const postTitle = text ? `${title} «${excerpt(text, 60)}»` : title;
  return [
    {
      v: (
        <span className="block max-w-[420px]">
          <span className="block">{postOwnerText(t.owner)}</span>
          {text && <span className="line-clamp-2 block font-normal text-foreground">{text}</span>}
        </span>
      ),
      rows: t.rows, title: postTitle,
    },
    { v: formatInt(t.rows.length), rows: t.rows, title },
    { v: formatInt(t.counts.positive), rows: t.rows.filter((r) => r.s === "positive"), title: `${title} · positivi` },
    { v: formatInt(t.counts.neutral), rows: t.rows.filter((r) => r.s === "neutral"), title: `${title} · neutri` },
    { v: formatInt(t.counts.negative), rows: t.rows.filter((r) => r.s === "negative"), title: `${title} · negativi` },
    formatInt(t.reach),
    linkCell(t.url, "apri il post", t.owner ? `@${t.owner}` : ""),
  ];
}

/** Risposte: comments grouped by the post they answer (owner, link, text) + the users' questions (moved here from Sentiment · Neutro) */
function RisposteTab({ rows, payload, drill }: SectionCtx) {
  const { list, total } = threadGroups(rows, payload.parents, THREADS_SHOWN, payload.owners);
  // same rule as the questions tile of Sentiment · Neutro: neutral mentions flagged as questions, top 60 by impact
  const questions = topByImpact(neutralQuestions(rows), 60);
  const note = list.length === 0 ? undefined
    : `Commenti raggruppati per post. Clicca il post o un numero per leggere i commenti e chi li ha scritti.${total > list.length ? ` Mostro i ${formatInt(list.length)} post con più commenti su ${formatInt(total)}.` : ""}`;
  return (
    <div className="space-y-4">
      <LensCard title="Post che generano più conversazione" note={note}>
        {list.length === 0 ? (
          <p className="text-xs text-muted-foreground">{NO_THREADS_TEXT}</p>
        ) : (
          <DataTable title="Commenti al post" drill={drill}
            head={["Post", "Commenti", "Positivi", "Neutri", "Negativi", "Reach", "Link"]} numCols={[1, 2, 3, 4, 5]}
            rows={list.map(threadCells)} />
        )}
      </LensCard>
      {questions.length > 0 && (
        <LensCard title="Domande degli utenti" note="Mention neutre con un punto interrogativo">
          <DataTable title="Domande" head={MENTION_HEAD} numCols={MENTION_NUM} drill={drill} rows={questions.map(mentionCells)} rowDrill={questions.map(mentionDrill)} />
        </LensCard>
      )}
    </div>
  );
}

/** Media: coverage from news, blogs and forums */
function MediaTab({ rows, drill }: SectionCtx) {
  const media = rows.filter((r) => r.media).sort((a, b) => b.i - a.i).slice(0, 60);
  return (
    <LensCard title="Copertura media (news, blog, forum)">
      <DataTable title="Copertura media" drill={drill} head={["Data", "Fonte", "Autore", "Sentiment", "Temi", "Link"]}
        rows={media.map((r) => [formatDay(r.d), r.dom || r.p, authorText(r.a), sentimentText(r.s), themesText(r), linkCell(r.u, "apri", r.a ? `@${r.a}` : r.dom || r.p)])}
        rowDrill={media.map((r) => [`Copertura media · ${r.dom || r.p} · ${formatDay(r.d)}`, [r]])}
        empty="Nessuna mention da news, blog o forum con questi filtri: allarga il periodo." />
    </LensCard>
  );
}

function PeopleCard({ ctx, s, title }: { ctx: SectionCtx; s: Sentiment; title: string }) {
  const list = people(ctx.rows, s);
  return (
    <LensCard title={title} note="Autori con più mention di questo sentiment. Clicca una riga per leggere le loro mention.">
      <DataTable title={title} drill={ctx.drill} head={["Autore", "Mention", "Reach max", "Canale", "Esempio (temi)"]} numCols={[1, 2]}
        rows={list.map((p) => [authorText(p.author), formatInt(p.mentions), formatInt(p.maxReach), p.channel, themesText(p.example)])}
        rowDrill={list.map((p) => [`${title} · ${authorText(p.author)}`, p.rows])} />
    </LensCard>
  );
}

/** Promoter e detractor (the old Community page) + "Chi parla" (age and gender of the authors, from the server) */
function PromoterTab(ctx: SectionCtx) {
  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-2">
        <PeopleCard ctx={ctx} s="positive" title="Promoter" />
        <PeopleCard ctx={ctx} s="negative" title="Detractor" />
      </div>
      <WhoSpeaksCard projectId={ctx.projectId} filters={ctx.filters} days={ctx.payload.days} />
    </div>
  );
}

const PANELS = { rilevanti: RilevantiTab, risposte: RisposteTab, media: MediaTab, promoter: PromoterTab } as const;

/** Conversazioni: four tabs; the Insight box shows only the sentences about the selected tab. */
export function ConversazioniSection(ctx: SectionCtx) {
  const { rows, prev, filters, payload, drill, tabs, setTab } = ctx;
  const tab = tabs.conversazioni;
  const base = useId();
  const all = useMemo(() => autoInsights(rows, prev, filters, payload.days, payload.parents, payload.owners), [rows, prev, filters, payload.days, payload.parents, payload.owners]);
  const Panel = PANELS[tab];
  return (
    <div>
      <Tabs label="Schede di Conversazioni" idBase={base} tabs={CONVERSAZIONI_TABS} selected={tab} onSelect={(t) => setTab("conversazioni", t)} />
      <TabPanel idBase={base} id={tab}>
        <InsightBox insights={all[CONV_TAB_INSIGHTS[tab]]} filters={filters} drill={drill} />
        <Panel {...ctx} />
      </TabPanel>
    </div>
  );
}
