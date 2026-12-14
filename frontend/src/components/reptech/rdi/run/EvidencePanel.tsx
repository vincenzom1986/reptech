import type { ReactNode } from "react";
import type { RdiCase, RdiSentimentEvidence, RdiSimilar, RdiTask, RdiTmEvidence, RdiTmRef, RdiTopicEvidence } from "@/api";
import { Card, CardContent, CardHeader, StatusBadge, typography } from "@/design-system";
import { cn } from "@/lib/utils";
import { fmtValue, num, pct } from "./format";
import { caseMeta } from "./reviewKeys";

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** Barra di probabilità: il valore è scritto, la barra è solo decorativa. */
function Bar({ label, p, strong }: { label: ReactNode; p: number; strong?: boolean }) {
  return (
    <div className="grid grid-cols-[minmax(80px,auto)_1fr_44px] items-center gap-2.5 text-sm">
      <span className={strong ? "font-semibold" : undefined}>{label}</span>
      <span className="h-2 overflow-hidden rounded-full bg-muted" aria-hidden="true">
        <span className={cn("block h-full", strong ? "bg-primary" : "bg-primary/40")} style={{ width: `${Math.round(p * 100)}%` }} />
      </span>
      <span className="text-right tabular-nums">{pct(p)}</span>
    </div>
  );
}
function Box({ title, tone, children }: { title: string; tone?: "warn"; children: ReactNode }) {
  return (
    <div className={cn("rounded-md px-2.5 py-2 text-xs", tone === "warn" ? "bg-[hsl(var(--warn)/0.10)]" : "bg-muted")}>
      <div className="text-muted-foreground">{title}</div>
      <div className="mt-0.5">{children}</div>
    </div>
  );
}
function Rationale({ text }: { text: string | null }) {
  return text
    ? <p className={cn(typography.caption, "leading-relaxed")}><strong className="text-foreground">Motivazione LLM:</strong>{` «${text}»`}</p>
    : <p className={typography.caption}>Motivazione LLM non disponibile</p>;
}
function SimilarCard({ items }: { items: RdiSimilar[] }) {
  return (
    <Card>
      <CardHeader title="Esempi simili nel training" />
      <CardContent className="py-2">
        {items.length === 0 ? <p className={cn(typography.caption, "py-2")}>Nessun esempio simile disponibile</p> : (
          <ul className="divide-y">
            {items.map((s, i) => (
              <li key={i} className="flex justify-between gap-3 py-2 text-xs">
                <span>{s.text}</span>
                <span className="whitespace-nowrap text-muted-foreground">
                  <strong className="text-foreground">{Array.isArray(s.label) ? s.label.join(" | ") || "nessun topic" : s.label}</strong>
                  {` · ${num(s.similarity)}`}
                </span>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function SentimentWhy({ e, llmModel }: { e: RdiSentimentEvidence; llmModel?: string | null }) {
  const probs = Object.entries(e.probabilities).sort((a, b) => b[1] - a[1]);
  const disagree = !!(e.llm && e.local && e.llm.label !== e.local.label);
  return <>
    <p className={typography.caption}>Probabilità del modello locale</p>
    <div className="space-y-2">{probs.map(([k, v], i) => <Bar key={k} label={cap(k)} p={v} strong={i === 0} />)}</div>
    <div className="grid grid-cols-2 gap-2">
      <Box title="Modello locale">
        {e.local ? <><strong className="text-sm">{cap(e.local.label)}</strong>{e.local.probability != null ? ` ${pct(e.local.probability)}` : ""}</> : "non disponibile"}
      </Box>
      <Box title={llmModel ? `LLM ${llmModel}` : "LLM"} tone={disagree ? "warn" : undefined}>
        {e.llm ? <><strong className="text-sm">{cap(e.llm.label)}</strong>{disagree ? " · in disaccordo" : " · d'accordo"}</> : "Nessun verdetto dell'LLM per questo post"}
      </Box>
    </div>
    <Rationale text={e.rationale} />
  </>;
}

function TopicWhy({ e, model }: { e: RdiTopicEvidence; model: string[] }) {
  return <>
    <p className={typography.caption}>Probabilità del modello locale e soglia</p>
    <div className="space-y-2">
      {e.candidates.map((c) => {
        const chosen = model.includes(c.topic);
        if (c.probability === null) return <p key={c.topic} className="text-sm">{`${c.topic}: indicato solo dall'LLM${chosen ? " · scelto dal modello" : ""}`}</p>;
        const text = `${c.topic} ${pct(c.probability)}${c.threshold != null ? ` · soglia ${pct(c.threshold)}` : ""}${chosen ? " · scelto dal modello" : ""}`;
        return (
          <div key={c.topic} className="space-y-1">
            <div className="flex items-center gap-2 text-sm">
              <span className={chosen ? "font-semibold" : undefined}>{text}</span>
              {c.in_bilico && <StatusBadge variant="warning">in bilico</StatusBadge>}
            </div>
            <span className="relative block h-2 overflow-hidden rounded-full bg-muted" aria-hidden="true">
              <span className={cn("block h-full", chosen ? "bg-primary" : "bg-primary/40")} style={{ width: `${Math.round(c.probability * 100)}%` }} />
              {c.threshold != null && <span className="absolute inset-y-0 w-0.5 bg-foreground" style={{ left: `${Math.round(c.threshold * 100)}%` }} />}
            </span>
          </div>
        );
      })}
      {e.candidates.length === 0 && <p className={typography.caption}>Nessun topic candidato</p>}
    </div>
    <div className="grid grid-cols-2 gap-2">
      <Box title="LLM">{e.llm_topics ? `Topic indicati dall'LLM: ${e.llm_topics.join(" | ") || "nessuno"}` : "Nessuna indicazione dell'LLM per questo post"}</Box>
      <Box title="Tassonomia">{e.inherited.length ? `Aggiunti dalla tassonomia (parent_is_a): ${e.inherited.join(", ")}` : "Nessun topic ereditato"}</Box>
    </div>
    <Rationale text={e.rationale} />
  </>;
}

const ref = (t: RdiTmRef) => `${t.id === -1 ? "-1 · outlier" : `${t.id} · ${t.name}`}${t.similarity !== null ? ` · similarità ${num(t.similarity)}` : ""}`;
function TmWhy({ e }: { e: RdiTmEvidence }) {
  return <>
    <div className="space-y-0.5">
      <p className="text-sm font-semibold">{`Topic assegnato: ${ref(e.topic)}`}</p>
      {e.topic.keywords.length > 0 && <p className={typography.caption}>{`Parole chiave: ${e.topic.keywords.join(", ")}`}</p>}
    </div>
    <div className="space-y-1">
      <p className={typography.label}>Topic più vicini</p>
      {e.nearest.length === 0 ? <p className={typography.caption}>Nessun topic vicino</p> : (
        <ul className="space-y-1.5 text-sm">
          {e.nearest.map((t) => (
            <li key={t.id}>{ref(t)}{t.keywords.length > 0 && <span className={cn("block", typography.caption)}>{`Parole chiave: ${t.keywords.join(", ")}`}</span>}</li>
          ))}
        </ul>
      )}
    </div>
  </>;
}
function RepresentativesCard({ items }: { items: RdiTmEvidence["representatives"] }) {
  return (
    <Card>
      <CardHeader title="Post rappresentativi del topic proposto" />
      <CardContent className="py-2">
        {items.length === 0 ? <p className={cn(typography.caption, "py-2")}>Nessun post rappresentativo</p> : (
          <ul className="divide-y">{items.map((r, i) => <li key={`${i}-${r.post_id}`} className="py-2 text-xs">{r.text}</li>)}</ul>
        )}
      </CardContent>
    </Card>
  );
}

/** Il post e gli elementi per valutarlo: perché è incerto (a sinistra) e gli esempi a confronto (a destra).
 *  `position` = [numero del caso, totale dei casi del task]; `llmModel` = nome del modello linguistico del giro. */
export function EvidencePanel({ task, c, position, names, llmModel }: {
  task: RdiTask; c: RdiCase; position: [number, number]; names: Record<string, string>; llmModel?: string | null;
}) {
  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="space-y-2">
          <div className={cn(typography.caption, "flex flex-wrap justify-between gap-2")}>
            <span>{`Post n. ${c.post_id} · caso ${position[0]} di ${position[1]}`}</span>
            <span>{caseMeta(task, c)}</span>
          </div>
          <blockquote className="whitespace-pre-wrap text-base leading-relaxed">{c.text}</blockquote>
          <p className={typography.caption}>{`Decisione del modello: ${fmtValue(task, c.model, names)}`}</p>
        </CardContent>
      </Card>
      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader title="Perché è incerto" />
          <CardContent className="space-y-3">
            {task === "sentiment" && <SentimentWhy e={c.evidence as RdiSentimentEvidence} llmModel={llmModel} />}
            {task === "topic" && <TopicWhy e={c.evidence as RdiTopicEvidence} model={Array.isArray(c.model) ? c.model : []} />}
            {task === "topic_modeling" && <TmWhy e={c.evidence as RdiTmEvidence} />}
          </CardContent>
        </Card>
        {task === "topic_modeling"
          ? <RepresentativesCard items={(c.evidence as RdiTmEvidence).representatives} />
          : <SimilarCard items={(c.evidence as RdiSentimentEvidence | RdiTopicEvidence).similar} />}
      </div>
    </div>
  );
}

/** Dettagli di un caso sotto la riga della tabella: perché è incerto e gli esempi a confronto, affiancati. */
export function CaseDetails({ task, c, llmModel }: { task: RdiTask; c: RdiCase; llmModel?: string | null }) {
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <Card>
        <CardHeader title="Perché è incerto" description={caseMeta(task, c)} />
        <CardContent className="space-y-3">
          {task === "sentiment" && <SentimentWhy e={c.evidence as RdiSentimentEvidence} llmModel={llmModel} />}
          {task === "topic" && <TopicWhy e={c.evidence as RdiTopicEvidence} model={Array.isArray(c.model) ? c.model : []} />}
          {task === "topic_modeling" && <TmWhy e={c.evidence as RdiTmEvidence} />}
        </CardContent>
      </Card>
      {task === "topic_modeling"
        ? <RepresentativesCard items={(c.evidence as RdiTmEvidence).representatives} />
        : <SimilarCard items={(c.evidence as RdiSentimentEvidence | RdiTopicEvidence).similar} />}
    </div>
  );
}
