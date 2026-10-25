import { formatInt } from "@/lib/formatNumber";
import { LBL, SENT, net, pct, sc } from "@/lib/lens/core";
import type { LensRow } from "@/lib/lens/types";
import { CLICK_CLS, clickableProps, mouseClickProps } from "./clickable";
import { SENT_COLOR } from "./colors";

/** Usage: <Donut rows={rows} drill={ctx.drill} />
 *  Sentiment donut, net sentiment in the center, clickable segments and legend rows, plus a screen-reader table. */
export function Donut({ rows, drill }: { rows: LensRow[]; drill: (title: string, rows: LensRow[]) => void }) {
  const c = sc(rows);
  const tot = rows.length || 1;
  const R = 56, CC = 2 * Math.PI * R;
  let off = 0;
  const segs = SENT.map((s) => {
    const len = (CC * c[s]) / tot;
    const seg = { s, len, off };
    off += len;
    return seg;
  }).filter((x) => x.len > 0);
  const open = (s: (typeof SENT)[number]) => drill(`Sentiment · ${LBL[s]}`, rows.filter((r) => r.s === s));
  return (
    <div className="flex flex-wrap items-center gap-5">
      <svg viewBox="0 0 150 150" width={150} height={150} role="img" aria-label={`Sentiment netto ${net(c.positive, c.negative)}: ${SENT.map((s) => `${LBL[s]} ${formatInt(c[s])}`).join(", ")}`}>
        <circle cx={75} cy={75} r={R} fill="none" stroke="hsl(var(--muted))" strokeWidth={18} />
        {segs.map(({ s, len, off: o }) => (
          <circle key={s} {...mouseClickProps(`Sentiment · ${LBL[s]}: ${formatInt(c[s])} mention`, () => open(s))}
            className={CLICK_CLS} cx={75} cy={75} r={R} fill="none" stroke={SENT_COLOR[s]} strokeWidth={18}
            strokeDasharray={`${len} ${CC - len}`} strokeDashoffset={-o} transform="rotate(-90 75 75)" />
        ))}
        <text x={75} y={73} textAnchor="middle" style={{ fontSize: 22, fontWeight: 700, fill: "hsl(var(--foreground))" }}>{net(c.positive, c.negative)}</text>
        <text x={75} y={92} textAnchor="middle" style={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}>sentiment netto</text>
      </svg>
      <div>
        {SENT.map((s) => (
          <div key={s} {...clickableProps(`Sentiment · ${LBL[s]}: ${formatInt(c[s])} mention`, () => open(s))}
            className={`${CLICK_CLS} my-1.5 flex items-center gap-2 rounded-lg px-1.5 py-0.5 text-[13px] hover:bg-muted`}>
            <i className="inline-block h-3 w-3 rounded" style={{ background: SENT_COLOR[s] }} />
            <span>{LBL[s]}</span>
            <b className="tabular-nums">{formatInt(c[s])} · {pct(c[s], tot)}</b>
          </div>
        ))}
      </div>
      <table className="sr-only">
        <caption>Distribuzione del sentiment</caption>
        <thead><tr><th>Sentiment</th><th>Mention</th></tr></thead>
        <tbody>{SENT.map((s) => <tr key={s}><td>{LBL[s]}</td><td>{formatInt(c[s])}</td></tr>)}</tbody>
      </table>
    </div>
  );
}
