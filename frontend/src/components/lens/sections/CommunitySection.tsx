import { autoInsights } from "@/lib/lens/insights";
import { people } from "@/lib/lens/series";
import type { Sentiment } from "@/lib/lens/types";
import { formatInt } from "@/lib/formatNumber";
import { DataTable } from "../DataTable";
import { InsightBox } from "../InsightBox";
import { LensCard } from "../LensCard";
import type { SectionCtx } from "../ctx";
import { authorText, themesText } from "./convCommon";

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

export function CommunitySection(ctx: SectionCtx) {
  const ins = autoInsights(ctx.rows, ctx.prev, ctx.filters, ctx.payload.days, ctx.payload.parents).community;
  return (
    <div className="space-y-4">
      <InsightBox insights={ins} filters={ctx.filters} drill={ctx.drill} />
      <div className="grid gap-4 lg:grid-cols-2">
        <PeopleCard ctx={ctx} s="positive" title="Promoter" />
        <PeopleCard ctx={ctx} s="negative" title="Detractor" />
      </div>
    </div>
  );
}
