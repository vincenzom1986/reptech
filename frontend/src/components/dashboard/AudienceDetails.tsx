import { useEffect, useState } from "react";
import { AnalyticsAudience, AnalyticsFilters, getAnalyticsAudience } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { TopAuthorsTable } from "./TopAuthorsTable";
import { TopInfluencers } from "./TopInfluencers";
import { RankedBarList } from "./RankedBarList";
import { CoveragePanel } from "./CoveragePanel";
import { AgeCoveragePanel } from "./AgeCoveragePanel";
import { GenderCoveragePanel } from "./GenderCoveragePanel";
import { usePostsDrawer } from "./PostsDrawer";

export function AudienceDetails({ projectId, filters, autoLoad = false }: { projectId: number; filters: AnalyticsFilters; autoLoad?: boolean }) {
  const posts = usePostsDrawer();
  const [data, setData] = useState<AnalyticsAudience | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);

  useEffect(() => {
    setData(null);
    setError(false);
    if (!autoLoad) { setLoading(false); return; }
    let cancelled = false;
    setLoading(true);
    getAnalyticsAudience(projectId, filters)
      .then((d) => { if (!cancelled) setData(d); })
      .catch(() => { if (!cancelled) setError(true); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [projectId, filters, autoLoad]);

  function load() {
    if (loading || data) return;
    setLoading(true);
    setError(false);
    getAnalyticsAudience(projectId, filters)
      .then(setData)
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }

  if (!data) {
    return (
      <Card>
        <CardHeader className="pb-2 flex flex-row items-center justify-between">
          <CardTitle className="text-lg font-semibold">Audience, fonti e formati</CardTitle>
          <button onClick={load} disabled={loading}
            className="text-xs rounded-md border border-border px-2 py-1 hover:bg-muted transition-colors duration-150 disabled:opacity-50">
            {loading ? "Carico…" : "Mostra dettagli"}
          </button>
        </CardHeader>
        <CardContent>
          <p className="text-xs text-muted-foreground">
            Autori, influencer, domini, tipo media e coperture geo/demografiche sono caricati su richiesta.
          </p>
          {error && <p className="mt-2 text-sm text-neg">Dettagli non disponibili.</p>}
        </CardContent>
      </Card>
    );
  }

  return (
    <>
      <TopAuthorsTable rows={data.top_authors_enriched} />
      <TopInfluencers data={data.top_influencers ?? []} />
      <div className="grid gap-4 md:grid-cols-2">
        <RankedBarList
          title="Domini"
          hint="I domini web più citati nelle conversazioni (dai link condivisi). Volume = numero di menzioni."
          items={(data.domain_breakdown ?? []).map((d) => ({ label: d.domain, volume: d.volume }))}
          onSelect={posts ? (domain) => posts.openPosts({ filter: { domain } }) : undefined}
        />
        <RankedBarList
          title="Tipo media"
          hint="Tipo di contenuto dei post. Più foto in un post = 'Foto'; post con più tipi diversi = 'Misto'. Volume = numero di post."
          items={(data.media_type_breakdown ?? []).map((m) => ({ label: m.media_type, volume: m.volume }))}
        />
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <CoveragePanel title="Geo · Paese"
          hint="Paese dichiarato degli autori (dai metadati). Barre = n° post per paese; '(sconosciuto)' escluso. Sotto il 15% di copertura il dato è considerato non rappresentativo."
          breakdown={data.country_breakdown} />
        <GenderCoveragePanel data={data.gender_breakdown} />
        <AgeCoveragePanel data={data.age_breakdown} />
      </div>
    </>
  );
}
