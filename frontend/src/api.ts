import { ContentFilters, Counts, filtersQuery } from "@/lib/retention";
import { PostsFilter, buildMentionsParams } from "@/lib/postsQuery";

const BASE = "/api";

async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const r = await fetch(`${BASE}${path}`, { credentials: "include", ...init });
  if (r.status === 401 && !path.startsWith("/auth")) {
    window.dispatchEvent(new Event("auth:unauthorized"));
  }
  return r;
}

/** 409 dell'AI (spenta, nessun provider, tetto): porta il testo del server in `message` e il codice in `code`. */
export class AiError extends Error {
  code: string;
  constructor(message: string, code: string) { super(message); this.name = "AiError"; this.code = code; }
}

/** Errore di una chiamata AI: 409 con `code` -> AiError; 502/422 con `detail` -> Error col testo del server. */
async function aiFail(r: Response, label: string): Promise<never> {
  const body = await r.json().catch(() => ({}));
  const detail = typeof body?.detail === "string" ? body.detail : null;
  if (r.status === 409 && detail && typeof body?.code === "string") throw new AiError(detail, body.code);
  throw new Error(detail && (r.status === 502 || r.status === 422) ? detail : `${label} failed: ${r.status}`);
}

export interface AiStatus {
  enabled: boolean;
  has_provider: boolean;
  providers: string[];
  can_manage: boolean;
  cap_eur?: number | null;
  cap_mode?: "warn" | "block";
  spent_month_eur?: number;
  unpriced_calls_month?: number;
  cap_exceeded?: boolean;
  /** a key whose latest check says it is refused (invalid/forbidden) */
  keys_problem?: boolean;
  /** keys accepted by the free check */
  keys_verified?: number;
}

export async function getAiStatus(): Promise<AiStatus> {
  const r = await apiFetch("/ai/status");
  if (!r.ok) throw new Error(`getAiStatus failed: ${r.status}`);
  return r.json();
}

export async function setAiEnabled(enabled: boolean): Promise<AiStatus> {
  const r = await apiFetch("/ai/settings", {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ai_enabled: enabled }),
  });
  if (!r.ok) {
    const body = await r.json().catch(() => ({}));
    throw new Error(typeof body?.detail === "string" ? body.detail : `setAiEnabled failed: ${r.status}`);
  }
  return r.json();
}

/** Tetto mensile: solo il proprietario lo cambia; `null` = nessun tetto. Il corpo porta SOLO i campi che il server conosce. */
export async function setAiCap(capEur: number | null, mode: "warn" | "block"): Promise<AiStatus> {
  const r = await apiFetch("/ai/settings", {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ monthly_cap_eur: capEur, cap_mode: mode }),
  });
  if (!r.ok) {
    const body = await r.json().catch(() => ({}));
    throw new Error(typeof body?.detail === "string" ? body.detail : `setAiCap failed: ${r.status}`);
  }
  return r.json();
}

/** Stima di un'azione AI PRIMA di eseguirla (il server non chiama nessun modello). */
export interface AiEstimate {
  feature: string;
  model: string | null;
  calls: number;
  tokens_in: number;
  tokens_out_max: number;
  cost_eur: number | null;
  priced: boolean;
  /** true = stima prudente (non un massimo garantito) */
  approx: boolean;
  cap_warning: boolean;
  spent_month_eur: number;
  cap_eur: number | null;
}

export async function estimateAi(projectId: number, feature: string, params: Record<string, unknown>, model?: string): Promise<AiEstimate> {
  const r = await apiFetch(`/projects/${projectId}/ai/estimate`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ feature, model: model ?? null, params }),
  });
  if (!r.ok) return aiFail(r, "estimateAi");
  return r.json();
}

export interface AiUsageGroup { feature?: string; model?: string; calls: number; tokens_in: number; tokens_out: number; cost_eur: number | null }
export interface AiUsageRecent {
  created_at: string; feature: string; model: string; project_id: number | null;
  tokens_in: number; tokens_out: number; cost_eur: number | null; status: string;
}
export interface AiUsageSummary {
  month: string; total_eur: number; tokens_in: number; tokens_out: number; calls: number; unpriced_calls: number;
  by_feature: AiUsageGroup[]; by_model: AiUsageGroup[]; recent: AiUsageRecent[];
  cap_eur: number | null; cap_mode: "warn" | "block";
}

export async function getAiUsageSummary(month?: string): Promise<AiUsageSummary> {
  const r = await apiFetch(`/ai/usage/summary${month ? `?month=${encodeURIComponent(month)}` : ""}`);
  if (!r.ok) throw new Error(`getAiUsageSummary failed: ${r.status}`);
  return r.json();
}

export interface AiPrice {
  model: string; input_eur_per_mtok: number | null; output_eur_per_mtok: number | null; updated_at: string | null;
  /** indicative list price (USD per million tokens) from the catalog bundled with the server; null = unknown model */
  list_input_usd_per_mtok?: number | null; list_output_usd_per_mtok?: number | null; list_source?: string | null; list_pending?: boolean;   // listino ancora in caricamento sul server
}

export async function listAiPrices(): Promise<AiPrice[]> {
  const r = await apiFetch("/ai/prices");
  if (!r.ok) throw new Error(`listAiPrices failed: ${r.status}`);
  return r.json();
}

const modelPath = (model: string) => model.split("/").map(encodeURIComponent).join("/");

async function priceFail(r: Response, label: string): Promise<never> {
  const body = await r.json().catch(() => ({}));
  throw new Error(typeof body?.detail === "string" ? body.detail : `${label} failed: ${r.status}`);
}

/** Prezzo in euro per milione di token, inserito dal proprietario (mai scritto nel codice). */
export async function setAiPrice(model: string, inEur: number, outEur: number): Promise<AiPrice> {
  const r = await apiFetch(`/ai/prices/${modelPath(model)}`, {
    method: "PUT", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ input_eur_per_mtok: inEur, output_eur_per_mtok: outEur }),
  });
  if (!r.ok) return priceFail(r, "setAiPrice");
  return r.json();
}

export async function deleteAiPrice(model: string): Promise<void> {
  const r = await apiFetch(`/ai/prices/${modelPath(model)}`, { method: "DELETE" });
  if (!r.ok) return priceFail(r, "deleteAiPrice");
}

export type ProjectKind = "listening" | "reptech";

export interface Project {
  id: number;
  name: string;
  description: string | null;
  kind?: ProjectKind;
  created_at: string;
}

export interface Mention {
  id: number;
  project_id: number;
  channel: string | null;
  author_handle: string | null;
  text: string | null;
  sentiment: number | null;
  likes: number | null;
  published_at: string | null;
  url?: string | null;
  comments?: number | null;
  shares?: number | null;
  engagement?: number | null;
  author_name?: string | null;
}

export interface MentionPage {
  items: Mention[];
  total: number;
  limit: number;
  offset: number;
}

export async function listProjects(): Promise<Project[]> {
  const r = await apiFetch("/projects");
  if (!r.ok) throw new Error(`listProjects failed: ${r.status}`);
  return r.json();
}

export async function createProject(name: string, description?: string, kind: ProjectKind = "listening"): Promise<Project> {
  const r = await apiFetch("/projects", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, description: description ?? null, kind }),
  });
  if (!r.ok) throw new Error(`createProject failed: ${r.status}`);
  return r.json();
}

export async function listMentions(
  projectId: number,
  page: { limit?: number; offset?: number } = {},
): Promise<MentionPage> {
  const limit = page.limit ?? 50;
  const offset = page.offset ?? 0;
  const p = new URLSearchParams();
  p.set("limit", String(limit));
  p.set("offset", String(offset));
  const r = await apiFetch(`/projects/${projectId}/mentions?${p.toString()}`);
  if (!r.ok) throw new Error(`listMentions failed: ${r.status}`);
  const total = Number(r.headers.get("X-Total-Count") ?? "0");
  return { items: await r.json(), total: Number.isFinite(total) ? total : 0, limit, offset };
}

/** Post filtrati (canale, autore, dominio, sentiment, testo) con gli stessi filtri globali dei pannelli. */
export async function listMentionsFiltered(
  projectId: number,
  filter: PostsFilter,
  globals: AnalyticsFilters,
  page: { limit?: number; offset?: number } = {},
): Promise<MentionPage> {
  const limit = page.limit ?? 25;
  const offset = page.offset ?? 0;
  const p = buildMentionsParams(filter, globals, { limit, offset });
  const r = await apiFetch(`/projects/${projectId}/mentions?${p.toString()}`);
  if (!r.ok) throw new Error(`listMentionsFiltered failed: ${r.status}`);
  const total = Number(r.headers.get("X-Total-Count") ?? "0");
  return { items: await r.json(), total: Number.isFinite(total) ? total : 0, limit, offset };
}

export interface SchemaField {
  field: string;
  type: string;
  description: string;
}

export interface ColumnProposal {
  column: string;
  canonical_field: string | null;
  confidence: number;
  source: string;
  demoted_for?: string | null;
}

export async function suggestMappingAi(projectId: number, datasetId: number, mapping: Record<string, string>): Promise<ColumnProposal[]> {
  const r = await apiFetch(`/projects/${projectId}/ingest/datasets/${datasetId}/ai-mapping`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mapping }),
  });
  if (!r.ok) return aiFail(r, "suggestMappingAi");
  return r.json();
}

export interface FilePreview {
  dataset_id: number;
  filename: string;
  file_format: string | null;
  encoding: string | null;
  delimiter: string | null;
  granularity: string;
  fingerprint: string;
  source_tool: string | null;
  will_skip: boolean;
  proposed_mapping: ColumnProposal[];
  sample_rows: Record<string, unknown>[];
  warnings: string[];
}

export interface IngestPreview {
  upload_id: string;
  files: FilePreview[];
}

export interface IngestResultItem {
  dataset_id: number;
  filename: string;
  status: string;
  rows_total: number;
  rows_ok: number;
  rows_skipped: number;
  warnings: string[];
}

export async function getSchemaFields(): Promise<SchemaField[]> {
  const r = await apiFetch("/schema/fields");
  if (!r.ok) throw new Error(`getSchemaFields failed: ${r.status}`);
  return r.json();
}

export async function previewIngest(projectId: number, files: File[]): Promise<IngestPreview> {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  const r = await apiFetch(`/projects/${projectId}/ingest/preview`, { method: "POST", body: form });
  if (!r.ok) throw new Error(`previewIngest failed: ${r.status}`);
  return r.json();
}

export interface ConfirmFileItem {
  dataset_id: number;
  mapping: Record<string, string>;
  source_tool?: string | null;
}

export async function confirmIngest(
  projectId: number,
  uploadId: string,
  files: ConfirmFileItem[],
): Promise<{ results: IngestResultItem[] }> {
  const r = await apiFetch(`/projects/${projectId}/ingest/confirm`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ upload_id: uploadId, files }),
  });
  if (!r.ok) throw new Error(`confirmIngest failed: ${r.status}`);
  return r.json();
}

export interface AnalyticsFilters {
  from?: string;
  to?: string;
  channel?: string;
  exclude_spam?: boolean;
  exclude_duplicates?: boolean;
  brand?: string;
}

export interface TrendPoint { date: string; volume: number; avg_sentiment: number | null }
export interface ChannelPoint { channel: string | null; volume: number; sentiment: { pos: number; neu: number; neg: number } }
export interface AuthorRow { author_handle: string | null; volume: number; reach: number }
export interface PostRow {
  id: number; author_handle: string | null; text: string | null;
  reach: number | null; engagement: number | null; likes: number | null; published_at: string | null;
}

export interface WeeklyPoint { week_start: string; volume: number }
export interface InteractionWeekPoint { week_start: string; interactions: number }
export interface WeeklyExtreme { week_start: string; volume: number; theme: string | null }
export interface WeeklyExtremes { max: WeeklyExtreme; min: WeeklyExtreme }
export interface Peak {
  label: string; week_start: string; week_end: string;
  volume: number; pct_vs_baseline: number; top_channel: string | null;
  top_theme: string | null;
}
export interface SentimentWeekPoint { week_start: string; positive: number; negative: number; neutral: number }
export interface SentimentExtreme { week_start: string; count: number; theme: string | null }
export interface SentimentExtremes { positive: SentimentExtreme; negative: SentimentExtreme }
export interface EnrichedAuthorRow {
  author_handle: string | null; channel: string | null; mentions: number;
  pos: number; neg: number; neu: number; reach_avg: number; interactions_avg: number;
}
export interface WordCloudTerm { term: string; count: number; sentiment: "positive" | "neutral" | "negative" | "unknown" }

export interface InfluencerRow {
  author_handle: string | null;
  impact: number;
  followers: number;
  posts: number;
  interactions: number;
  engagement_rate: number | null;
  pos: number;
  neg: number;
  neu: number;
}

export interface ConversationType {
  post_type: string;
  volume: number;
  share: number;
  sentiment: { pos: number; neu: number; neg: number };
  interactions_total: number;
  interactions_avg: number;
}

export interface BreakdownItem { label: string; volume: number }
export interface CoverageBreakdown { items: BreakdownItem[]; known: number; total: number }

export interface AnalyticsAudience {
  top_authors: AuthorRow[];
  top_posts: PostRow[];
  top_authors_enriched: EnrichedAuthorRow[];
  top_influencers: InfluencerRow[];
  domain_breakdown: { domain: string; volume: number }[];
  media_type_breakdown: { media_type: string; volume: number }[];
  country_breakdown: CoverageBreakdown;
  gender_breakdown: CoverageBreakdown & { eligible: number };
  age_breakdown: CoverageBreakdown & { eligible: number; avg_confidence: number | null; llm_count: number };
}

export interface AnalyticsOverview {
  total_mentions: number;
  total_reach: number;
  total_engagement: number;
  total_interactions: number;
  sentiment_breakdown: { positive: number; neutral: number; negative: number; unknown: number };
  channel_breakdown: ChannelPoint[];
}

export interface AnalyticsSummary extends AnalyticsAudience, AnalyticsOverview {
  trend: TrendPoint[];
  weekly_trend: WeeklyPoint[];
  weekly_interactions: InteractionWeekPoint[];
  peaks: Peak[];
  sentiment_over_time: SentimentWeekPoint[];
  conversation_types: ConversationType[];
  weekly_extremes: WeeklyExtremes | null;
  sentiment_extremes: SentimentExtremes | null;
}

export interface AnalyticsSummaryOptions { lite?: boolean }

export interface SeriesPoint { date: string; value: number }
export interface IndexExtreme { date: string; driver: string; theme: string | null }
export interface IndexExtremes { max: IndexExtreme; min: IndexExtreme }
export interface VisibilityAdjustment {
  reach_coverage: number;
  reach_weight_redistributed: boolean;
  effective_weights: Record<string, number>;
}
export interface IndicesResult {
  visibility: { value: number; series: SeriesPoint[]; weights: Record<string, number>; basis: string; delta: number | null; extremes: IndexExtremes | null; adjustment?: VisibilityAdjustment };
  reputational_impact: { value: number; series: SeriesPoint[]; coverage: number; fallbacks: string[]; delta: number | null; extremes: IndexExtremes | null };
  insufficient_data: boolean;
}

export interface IndexConfigData {
  visibility_weights: { reach: number; volume: number; audience: number; amplification: number };
  use_engagement_fallback: boolean;
  authority_weighting: boolean;
  engagement_weighting?: boolean;
  peak_sensitivity?: number;
  influencer_weights?: { followers: number; interactions: number };
  weak_signal?: { max_share: number; growth_threshold: number; neg_threshold: number; focus: "emergent" | "brand" };
  tracked_brands?: { name: string; keywords: string[] }[];
  /** the brand's own accounts (normalized by the server: no "@", lower case) */
  own_accounts?: string[];
  bw_sync?: {
    bw_project_id: number;
    bw_query_id: number;
    schedule: "daily" | "weekly";
    enabled: boolean;
    user_id: number;
    last_synced_at: string | null;
    next_sync_at: string | null;
  };
}

function qs(filters: AnalyticsFilters): string {
  const p = new URLSearchParams();
  if (filters.from) p.set("from", filters.from);
  if (filters.to) p.set("to", filters.to);
  if (filters.channel) p.set("channel", filters.channel);
  if (filters.brand) p.set("brand", filters.brand);
  if (filters.exclude_spam === false) p.set("exclude_spam", "false");
  if (filters.exclude_duplicates === false) p.set("exclude_duplicates", "false");
  const s = p.toString();
  return s ? `?${s}` : "";
}

function addQueryParam(query: string, key: string, value: string): string {
  return `${query ? `${query}&` : "?"}${encodeURIComponent(key)}=${encodeURIComponent(value)}`;
}

export async function getAnalyticsOverview(projectId: number, filters: AnalyticsFilters = {}): Promise<AnalyticsOverview> {
  const r = await apiFetch(`/projects/${projectId}/analytics/overview${qs(filters)}`);
  if (!r.ok) throw new Error(`getAnalyticsOverview failed: ${r.status}`);
  return r.json();
}

export async function getAnalyticsSummary(
  projectId: number,
  filters: AnalyticsFilters = {},
  options: AnalyticsSummaryOptions = {},
): Promise<AnalyticsSummary> {
  let query = qs(filters);
  if (options.lite) query = addQueryParam(query, "lite", "true");
  const r = await apiFetch(`/projects/${projectId}/analytics/summary${query}`);
  if (!r.ok) throw new Error(`getAnalyticsSummary failed: ${r.status}`);
  return r.json();
}

export async function getAnalyticsAudience(projectId: number, filters: AnalyticsFilters = {}): Promise<AnalyticsAudience> {
  const r = await apiFetch(`/projects/${projectId}/analytics/audience${qs(filters)}`);
  if (!r.ok) throw new Error(`getAnalyticsAudience failed: ${r.status}`);
  return r.json();
}

export async function getWordCloud(projectId: number, filters: AnalyticsFilters = {}): Promise<WordCloudTerm[]> {
  const r = await apiFetch(`/projects/${projectId}/analytics/wordcloud${qs(filters)}`);
  if (!r.ok) throw new Error(`getWordCloud failed: ${r.status}`);
  return (await r.json()).terms;
}

export interface PeakSummary { week_start: string; theme: string | null; summary: string }

export interface InteractionTopPost { author_handle: string; text: string; url: string | null; interactions: number; share_pct: number; media_type: string }
export interface InteractionPeak {
  week_start: string; total: number; likes: number; comments: number; shares: number;
  top_post: InteractionTopPost | null; theme: string | null; subtheme: string | null; n_posts: number;
}

export async function fetchInteractionPeak(projectId: number, weekStart: string, filters: AnalyticsFilters = {}): Promise<InteractionPeak> {
  const base = qs(filters);
  const sep = base ? "&" : "?";
  const r = await apiFetch(`/projects/${projectId}/analytics/interaction-peak${base}${sep}week_start=${encodeURIComponent(weekStart)}`);
  if (!r.ok) throw new Error(`fetchInteractionPeak failed: ${r.status}`);
  return r.json();
}

export interface IndexPeak {
  week_start: string; index: "visibility" | "reputational"; date: string; polarity: "positive" | "negative" | null;
  top_post: InteractionTopPost | null; theme: string | null; subtheme: string | null; n_posts: number;
}

export async function fetchIndexPeak(
  projectId: number, index: "visibility" | "reputational", dateIso: string,
  filters: AnalyticsFilters = {}, driver?: string,
): Promise<IndexPeak> {
  const base = qs(filters);
  const sep = base ? "&" : "?";
  let url = `/projects/${projectId}/analytics/index-peak${base}${sep}index=${index}&date=${encodeURIComponent(dateIso)}`;
  if (driver) url += `&driver=${encodeURIComponent(driver)}`;
  const r = await apiFetch(url);
  if (!r.ok) throw new Error(`fetchIndexPeak failed: ${r.status}`);
  return r.json();
}

export interface SentimentPeak {
  week_start: string; polarity: "positive" | "negative";
  theme: string | null; subtheme: string | null; top_post: InteractionTopPost | null; n_posts: number;
}

export async function fetchSentimentPeak(
  projectId: number, weekStart: string, polarity: "positive" | "negative", filters: AnalyticsFilters = {},
): Promise<SentimentPeak> {
  const base = qs(filters);
  const sep = base ? "&" : "?";
  const r = await apiFetch(`/projects/${projectId}/analytics/sentiment-peak${base}${sep}week_start=${encodeURIComponent(weekStart)}&polarity=${polarity}`);
  if (!r.ok) throw new Error(`fetchSentimentPeak failed: ${r.status}`);
  return r.json();
}

export async function fetchPeakSummary(
  projectId: number, weekStart: string, filters: AnalyticsFilters = {}, model?: string,
  polarity?: "positive" | "negative",
): Promise<PeakSummary> {
  const base = qs(filters); // "" oppure "?a=b&..."
  const sep = base ? "&" : "?";
  const extra = `week_start=${encodeURIComponent(weekStart)}`
    + (model ? `&model=${encodeURIComponent(model)}` : "")
    + (polarity ? `&polarity=${polarity}` : "");
  const r = await apiFetch(`/projects/${projectId}/analytics/peak-summary${base}${sep}${extra}`);
  if (!r.ok) return aiFail(r, "fetchPeakSummary");
  return r.json();
}

export async function getIndices(projectId: number, filters: AnalyticsFilters = {}): Promise<IndicesResult> {
  const r = await apiFetch(`/projects/${projectId}/analytics/indices${qs(filters)}`);
  if (!r.ok) throw new Error(`getIndices failed: ${r.status}`);
  return r.json();
}

export async function getIndexConfig(projectId: number): Promise<IndexConfigData> {
  const r = await apiFetch(`/projects/${projectId}/index-config`);
  if (!r.ok) throw new Error(`getIndexConfig failed: ${r.status}`);
  return (await r.json()).config;
}

export async function updateIndexConfig(projectId: number, config: IndexConfigData): Promise<IndexConfigData> {
  const r = await apiFetch(`/projects/${projectId}/index-config`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ config }),
  });
  if (!r.ok) {
    let detail = "";
    try { detail = (await r.json()).detail ?? ""; } catch { /* body non-JSON */ }
    throw new Error(detail || `updateIndexConfig failed: ${r.status}`);
  }
  return (await r.json()).config;
}

export interface AiModel { id: string; label: string; tier: string; provider: string }
export interface AiModelsResponse { default: string | null; models: AiModel[] }

export async function getAiModels(): Promise<AiModelsResponse> {
  const r = await apiFetch("/ai/models");
  if (!r.ok) throw new Error(`getAiModels failed: ${r.status}`);
  return r.json();
}

export interface InsightItem { title: string; detail: string; evidence?: string }
export interface InsightContent {
  summary: string;
  themes: InsightItem[];
  anomalies: InsightItem[];
  recommendations: InsightItem[];
  caveats: string[];
}
export interface Insight {
  content: InsightContent;
  filters: AnalyticsFilters | null;
  created_at: string | null;
  mentions_saved?: number | null;   // mention su cui è stata generata (null = sintesi salvata prima che lo registrassimo)
  mentions_now?: number | null;     // mention che oggi rispondono agli stessi filtri
}

export async function getInsight(projectId: number): Promise<Insight | null> {
  const r = await apiFetch(`/projects/${projectId}/insight`);
  if (!r.ok) throw new Error(`getInsight failed: ${r.status}`);
  return r.json();
}

export async function generateInsight(projectId: number, filters: AnalyticsFilters = {}, model?: string): Promise<Insight> {
  const p = new URLSearchParams();
  if (filters.from) p.set("from", filters.from);
  if (filters.to) p.set("to", filters.to);
  if (filters.channel) p.set("channel", filters.channel);
  if (model) p.set("model", model);
  const s = p.toString();
  const r = await apiFetch(`/projects/${projectId}/insight${s ? `?${s}` : ""}`, { method: "POST" });
  if (!r.ok) return aiFail(r, "generateInsight");
  return r.json();
}

export function exportUrl(projectId: number, kind: "csv" | "xlsx" | "pptx", filters: AnalyticsFilters = {}): string {
  return `${BASE}/projects/${projectId}/export.${kind}${qs(filters)}`;
}

export interface Dataset {
  id: number;
  filename: string;
  source_tool: string | null;
  rows_total: number;
  rows_ok: number;
  rows_skipped: number;
  status: string;
  created_at: string;
}

export async function renameProject(id: number, name: string): Promise<Project> {
  const r = await apiFetch(`/projects/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  if (!r.ok) throw new Error(`renameProject failed: ${r.status}`);
  return r.json();
}

export async function deleteProject(id: number): Promise<void> {
  const r = await apiFetch(`/projects/${id}`, { method: "DELETE" });
  if (!r.ok) throw new Error(`deleteProject failed: ${r.status}`);
}

export async function listDatasets(projectId: number): Promise<Dataset[]> {
  const r = await apiFetch(`/projects/${projectId}/datasets`);
  if (!r.ok) throw new Error(`listDatasets failed: ${r.status}`);
  return r.json();
}

export async function deleteDataset(projectId: number, datasetId: number): Promise<void> {
  const r = await apiFetch(`/projects/${projectId}/datasets/${datasetId}`, { method: "DELETE" });
  if (!r.ok) throw new Error(`deleteDataset failed: ${r.status}`);
}

export interface Theme {
  id: string;
  name: string;
  description: string;
  volume: number;
  share: number;
  sentiment: { pos: number; neu: number; neg: number };
  sentiment_score: number | null;
  delta_volume_pct: number | null;
  trend: WeeklyPoint[];
  reach_sum: number;
  engagement_avg: number;
  top_channel: string | null;
  weak_signal: { is: boolean; reasons: string[] };
  low_diversity?: boolean;
  diversity_reason?: string;
  keywords?: string[];
  share_of_total?: number;
  overlap?: ThemeOverlap;
}

export interface ThemeOverlap { multi: number; multi_pct: number; with: { id: string; name: string; count: number }[] }
export interface ThemesSummary {
  themes_with_posts: number; classified: number; unclassified: number; total: number;
  covered_pct: number; unclassified_pct: number; multi_theme: number; multi_pct: number;
}
export interface DroppedKeyword { theme: string; keyword: string; reason: "generic" | "brand" | "too_short" | string; share?: number }
export interface ThemesMeta {
  generated_at: string | null; model: string | null; count: number; focus: string;
  sample_size?: number | null; generic_keywords_dropped?: DroppedKeyword[];
  source?: "ai" | "manual"; edited_from?: number | null;
  /** avvertenze salvate col salvataggio a mano (non bloccanti) */
  warnings?: ThemeWarning[];
}

export interface ThemesResult {
  needs_generation: boolean;
  themes: Theme[];
  classified: number;
  unclassified: number;
  total: number;
  meta: ThemesMeta | null;
  summary?: ThemesSummary;
  /** Risposta ridotta mentre lo store dei temi si ricalcola (nessun conteggio). */
  rebuilding?: boolean;
}

export interface ThemeExample {
  id: number; author_handle: string | null; text: string; channel: string | null;
  published_at: string | null; url: string | null; interactions: number;
}

export async function getThemeExamples(projectId: number, filters: AnalyticsFilters = {}): Promise<Record<string, ThemeExample[]>> {
  const r = await apiFetch(`/projects/${projectId}/themes/examples${qs(filters)}`);
  if (!r.ok) throw new Error(`getThemeExamples failed: ${r.status}`);
  return (await r.json()).examples ?? {};
}

export async function getThemes(projectId: number, filters: AnalyticsFilters = {}): Promise<ThemesResult> {
  const r = await apiFetch(`/projects/${projectId}/themes${qs(filters)}`);
  if (!r.ok) throw new Error(`getThemes failed: ${r.status}`);
  return r.json();
}

export interface GenerateThemesResult { themes: Theme[]; generated_at: string | null; model: string | null; sample_size: number }

export async function generateThemes(projectId: number, model?: string): Promise<GenerateThemesResult> {
  const s = model ? `?model=${encodeURIComponent(model)}` : "";
  const r = await apiFetch(`/projects/${projectId}/themes/generate${s}`, { method: "POST" });
  if (!r.ok) return aiFail(r, "generateThemes");
  return r.json();
}

// --- Temi manuali (AI opzionale F3): nessuna chiamata AI ---
export interface ManualThemeInput { id?: string; name: string; keywords: string[] }
export interface ThemeServerError { theme: number; keyword: string | null; code: string; text: string }
export interface ThemeWarning { theme_id: string; keyword: string; code: string; share?: number; variant?: string }
export interface ManualThemesResult {
  tax_id: number; themes: { id: string; name: string; description: string; keywords: string[] }[];
  warnings: ThemeWarning[]; rebuilding: boolean;
}
export interface ThemePreview {
  total: number; classified: number; pct: number;
  themes: { id: string; name: string; count: number; pct: number }[];
  warnings: ThemeWarning[]; sample_size: number; exact: boolean;
}
export interface SuggestedKeyword { term: string; count: number; share: number; lift: number | null }
export interface SuggestedKeywords { terms: SuggestedKeyword[]; sample_size: number; exact: boolean }
export interface ThemesStatus { has_taxonomy: boolean; source: "ai" | "manual" | null; store_valid: boolean; rebuilding: boolean }

/** 422 della validazione dei temi a mano: porta l'elenco strutturato `errors` (indice del tema, parola, codice, testo). */
export class ThemeValidationError extends Error {
  errors: ThemeServerError[];
  constructor(message: string, errors: ThemeServerError[]) {
    super(message); this.name = "ThemeValidationError"; this.errors = errors;
  }
}

async function themeFail(r: Response, label: string): Promise<never> {
  const body = await r.json().catch(() => ({}));
  const d = body?.detail;
  if (r.status === 422 && d && typeof d === "object" && Array.isArray(d.errors)) {
    throw new ThemeValidationError(typeof d.message === "string" ? d.message : "Temi non validi", d.errors);
  }
  throw new Error(typeof d === "string" ? d : `${label} failed: ${r.status}`);
}

const jsonInit = (method: string, body: unknown): RequestInit =>
  ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export async function saveManualThemes(projectId: number, themes: ManualThemeInput[]): Promise<ManualThemesResult> {
  const r = await apiFetch(`/projects/${projectId}/themes/manual`, jsonInit("PUT", { themes }));
  if (!r.ok) return themeFail(r, "saveManualThemes");
  return r.json();
}

export async function previewManualThemes(projectId: number, themes: ManualThemeInput[]): Promise<ThemePreview> {
  const r = await apiFetch(`/projects/${projectId}/themes/manual/preview`, jsonInit("POST", { themes }));
  if (!r.ok) return themeFail(r, "previewManualThemes");
  return r.json();
}

export async function suggestThemeKeywords(
  projectId: number, opts: { seed?: string[]; themeId?: string; limit?: number } = {},
): Promise<SuggestedKeywords> {
  const q: string[] = [];
  if (opts.seed && opts.seed.length) q.push(`seed=${encodeURIComponent(opts.seed.join(","))}`);
  if (opts.themeId) q.push(`theme_id=${encodeURIComponent(opts.themeId)}`);
  if (opts.limit != null) q.push(`limit=${encodeURIComponent(String(opts.limit))}`);
  const r = await apiFetch(`/projects/${projectId}/themes/suggest-keywords${q.length ? `?${q.join("&")}` : ""}`);
  if (!r.ok) return themeFail(r, "suggestThemeKeywords");
  return r.json();
}

// --- Scoperta senza AI (statistica sui testi): proposte, nulla viene salvato ---
export interface DiscoverOptions { exclude_spam?: boolean; exclude_duplicates?: boolean }
export interface DiscoveredSubtheme { name: string; keywords: string[]; coverage: number }
export interface DiscoveredTheme extends DiscoveredSubtheme { subthemes: DiscoveredSubtheme[] }
export interface DiscoveredThemes {
  sample: number; exact: boolean; themes: DiscoveredTheme[]; coverage_total: number; method: "statistical";
}
export interface DiscoveredBrand { name: string; keywords: string[]; mentions: number; channels: number }
export interface DiscoveredBrands { sample: number; exact: boolean; brands: DiscoveredBrand[]; method: "statistical" }

function discoverQuery(opts: DiscoverOptions): string {
  const q: string[] = [];
  if (opts.exclude_spam === false) q.push("exclude_spam=false");
  if (opts.exclude_duplicates === false) q.push("exclude_duplicates=false");
  return q.length ? `?${q.join("&")}` : "";
}

/** Temi e sottotemi proposti dai dati (ogni membro, gratis, funziona con AI spenta). */
export async function discoverThemes(projectId: number, opts: DiscoverOptions = {}): Promise<DiscoveredThemes> {
  const r = await apiFetch(`/projects/${projectId}/themes/discover${discoverQuery(opts)}`, { method: "POST" });
  if (!r.ok) return themeFail(r, "discoverThemes");
  return r.json();
}

/** Brand proposti dai dati (solo admin/owner, gratis, funziona con AI spenta). */
export async function discoverBrands(projectId: number, opts: DiscoverOptions = {}): Promise<DiscoveredBrands> {
  const r = await apiFetch(`/projects/${projectId}/brands/discover${discoverQuery(opts)}`, { method: "POST" });
  if (!r.ok) {
    const body = await r.json().catch(() => ({}));
    if (r.status === 403) throw new Error("Solo un amministratore può cercare i brand nei dati.");
    throw new Error(typeof body?.detail === "string" ? body.detail : `discoverBrands failed: ${r.status}`);
  }
  return r.json();
}

export async function getThemesStatus(projectId: number): Promise<ThemesStatus> {
  const r = await apiFetch(`/projects/${projectId}/themes/status`);
  if (!r.ok) throw new Error(`getThemesStatus failed: ${r.status}`);
  return r.json();
}

export interface BrandComparisonRow {
  brand: string;
  volume: number;
  share_of_voice: number;
  sentiment: { positive: number; neutral: number; negative: number; unknown: number };
  drivers: { negative: string[]; positive: string[] };
  examples: { negative: string | null; positive: string | null };
}

export interface AskResult {
  answer: string;
  used_filter: { from: string | null; to: string | null; channel: string | null };
  caveats: string[];
  comparison: BrandComparisonRow[] | null;
}

export async function askData(projectId: number, question: string, model?: string, filters: AnalyticsFilters = {}): Promise<AskResult> {
  const r = await apiFetch(`/projects/${projectId}/ask${qs(filters)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, model: model ?? null }),
  });
  if (!r.ok) return aiFail(r, "askData");
  return r.json();
}

/** Outcome of a key check (free verification = `auth`, real request = `request`). `message` is the only text to show. */
export interface LlmKeyCheck {
  ok: boolean;
  code: string;
  message: string;
  at: string | null;
  /** OpenRouter only: credit left on the key (null = no limit or unknown) */
  credit_usd?: number | null;
}

export interface LlmKeyStatus {
  provider: string;
  label: string;
  configured: boolean;
  source: "db" | null;
  hint: string | null;
  updated_at: string | null;
  /** false = the key does not look like this service's (null = no key) */
  format_ok?: boolean | null;
  /** labels of the other services that have the very same key saved */
  same_as?: string[];
  auth?: LlmKeyCheck | null;
  request?: LlmKeyCheck | null;
}

async function keyFail(r: Response, label: string): Promise<never> {
  const body = await r.json().catch(() => ({}));
  throw new Error(typeof body?.detail === "string" ? body.detail : `${label} failed: ${r.status}`);
}

export async function listLlmKeys(): Promise<LlmKeyStatus[]> {
  const r = await apiFetch("/settings/llm-keys");
  if (!r.ok) throw new Error(`listLlmKeys failed: ${r.status}`);
  return r.json();
}

/** Saves the key; the server also runs the free verification and returns the new state. */
export async function setLlmKey(provider: string, key: string): Promise<LlmKeyStatus> {
  const r = await apiFetch(`/settings/llm-keys/${provider}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ key }),
  });
  if (!r.ok) return keyFail(r, "setLlmKey");
  return r.json();
}

export async function deleteLlmKey(provider: string): Promise<void> {
  const r = await apiFetch(`/settings/llm-keys/${provider}`, { method: "DELETE" });
  if (!r.ok) return keyFail(r, "deleteLlmKey");
}

/** Free check (no generation, no cost): 200 with the state even when the key is refused. */
export async function verifyLlmKey(provider: string): Promise<LlmKeyStatus> {
  const r = await apiFetch(`/settings/llm-keys/${provider}/verify`, { method: "POST" });
  if (!r.ok) return keyFail(r, "verifyLlmKey");
  return r.json();
}

/** Real request to the test model (costs a little). */
export async function testLlmKey(provider: string): Promise<LlmKeyCheck> {
  const r = await apiFetch(`/settings/llm-keys/${provider}/test`, { method: "POST" });
  if (!r.ok) return keyFail(r, "testLlmKey");
  return r.json();
}

export interface ThemeMention {
  id: number;
  author_handle: string | null;
  text: string | null;
  channel: string | null;
  sentiment: number | null;
  published_at: string | null;
  url: string | null;
}

export interface ThemeMentionsResult {
  theme_id: string;
  theme_name: string;
  total: number;
  mentions: ThemeMention[];
}

export async function getThemeMentions(projectId: number, themeId: string, filters: AnalyticsFilters = {}): Promise<ThemeMentionsResult> {
  const r = await apiFetch(`/projects/${projectId}/themes/${themeId}/mentions${qs(filters)}`);
  if (!r.ok) throw new Error(`getThemeMentions failed: ${r.status}`);
  return r.json();
}

export interface Me {
  user: { id: number; email: string; name: string | null; role: "owner" | "admin" | "member" };
  org: { id: number; name: string };
}

export interface Member {
  id: number;
  email: string;
  name: string | null;
  role: "owner" | "admin" | "member";
  email_verified: boolean;
}

export interface Invitation {
  id: number;
  email: string;
  role: "admin" | "member";
  status: string;
  created_at: string;
}

export async function register(email: string, password: string, orgName?: string): Promise<{ dev_link: string }> {
  const r = await apiFetch("/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, org_name: orgName ?? null }),
  });
  if (!r.ok) throw Object.assign(new Error(`register failed: ${r.status}`), { status: r.status });
  return r.json();
}

export async function verifyEmail(token: string): Promise<{ ok: boolean }> {
  const r = await apiFetch("/auth/verify", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token }),
  });
  if (!r.ok) throw Object.assign(new Error(`verifyEmail failed: ${r.status}`), { status: r.status });
  return r.json();
}

export async function login(email: string, password: string, noticeVersion?: string): Promise<{ ok: boolean }> {
  const r = await apiFetch("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, ...(noticeVersion ? { notice_version: noticeVersion } : {}) }),
  });
  if (!r.ok) {
    const detail = await r.json().catch(() => ({}));
    throw Object.assign(new Error(typeof detail.detail === "string" ? detail.detail : `login failed: ${r.status}`),
      { status: r.status, detail: typeof detail.detail === "string" ? detail.detail : undefined });
  }
  return r.json();
}

/** Banner informativo della pagina di accesso (RNF-PRIV-OBB-003). */
export interface LoginNotice { title: string; text: string; require_accept: boolean; version: string }
export async function getLoginNotice(): Promise<LoginNotice | null> {
  const r = await apiFetch("/login-notice");
  if (!r.ok) return null;
  return (await r.json()).notice ?? null;
}

export async function logout(): Promise<void> {
  await apiFetch("/auth/logout", { method: "POST" });
}

export async function getMe(): Promise<Me> {
  const r = await apiFetch("/auth/me");
  if (!r.ok) throw Object.assign(new Error(`getMe failed: ${r.status}`), { status: r.status });
  return r.json();
}

export async function requestReset(email: string): Promise<{ dev_link?: string }> {
  const r = await apiFetch("/auth/password-reset/request", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
  if (!r.ok) throw Object.assign(new Error(`requestReset failed: ${r.status}`), { status: r.status });
  return r.json();
}

export async function confirmReset(token: string, newPassword: string): Promise<{ ok: boolean }> {
  const r = await apiFetch("/auth/password-reset/confirm", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, new_password: newPassword }),
  });
  if (!r.ok) throw Object.assign(new Error(`confirmReset failed: ${r.status}`), { status: r.status });
  return r.json();
}

export async function acceptInvite(token: string, name: string, password: string): Promise<{ ok: boolean }> {
  const r = await apiFetch("/auth/accept-invite", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, name, password }),
  });
  if (!r.ok) throw Object.assign(new Error(`acceptInvite failed: ${r.status}`), { status: r.status });
  return r.json();
}

export async function listMembers(): Promise<Member[]> {
  const r = await apiFetch("/orgs/members");
  if (!r.ok) throw new Error(`listMembers failed: ${r.status}`);
  return r.json();
}

export async function invite(email: string, role: "admin" | "member"): Promise<{ id: number; dev_link: string }> {
  const r = await apiFetch("/orgs/invitations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, role }),
  });
  if (!r.ok) {
    const body = await r.json().catch(() => ({}));
    throw Object.assign(new Error(`invite failed: ${r.status}`),
      { status: r.status, detail: typeof body.detail === "string" ? body.detail : undefined });
  }
  return r.json();
}

export async function listInvitations(): Promise<Invitation[]> {
  const r = await apiFetch("/orgs/invitations");
  if (!r.ok) throw new Error(`listInvitations failed: ${r.status}`);
  return r.json();
}

export async function revokeInvitation(id: number): Promise<void> {
  const r = await apiFetch(`/orgs/invitations/${id}`, { method: "DELETE" });
  if (!r.ok) throw new Error(`revokeInvitation failed: ${r.status}`);
}

export async function setMemberRole(id: number, role: "owner" | "admin" | "member"): Promise<Member> {
  const r = await apiFetch(`/orgs/members/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ role }),
  });
  if (!r.ok) throw Object.assign(new Error(`setMemberRole failed: ${r.status}`), { status: r.status });
  return r.json();
}

export async function removeMember(id: number): Promise<void> {
  const r = await apiFetch(`/orgs/members/${id}`, { method: "DELETE" });
  if (!r.ok) throw Object.assign(new Error(`removeMember failed: ${r.status}`), { status: r.status });
}

export interface ThemeNetworkNode { id: string; name: string; volume: number; reach: number; sentiment_score: number | null; media: { label: string; count: number }[]; post_types: { type: string; count: number }[] }
export interface ThemeNetworkEdge { source: string; target: string; weight: number }
export interface ThemeNetworkStats { classified: number; multi_theme: number; cross_theme_pct: number; isolated: string[] }
export interface ThemeNetworkSubNode { id: string; theme_id: string; label: string; volume: number }
export interface ThemeNetworkSubEdge { source: string; target: string }
export interface ThemeNetwork { nodes: ThemeNetworkNode[]; edges: ThemeNetworkEdge[]; stats: ThemeNetworkStats; needs_generation: boolean; subnodes: ThemeNetworkSubNode[]; subedges: ThemeNetworkSubEdge[] }

export async function fetchThemeNetwork(projectId: number, filters: AnalyticsFilters = {}, subnodes = false): Promise<ThemeNetwork> {
  const base = qs(filters);
  const url = `/projects/${projectId}/analytics/theme-network${base}${subnodes ? `${base ? "&" : "?"}subnodes=1` : ""}`;
  const r = await apiFetch(url);
  if (!r.ok) throw new Error(`fetchThemeNetwork failed: ${r.status}`);
  return r.json();
}

export interface MomentumKpi { key: string; label: string; kind: "count" | "share"; current: number; previous: number | null; delta: number | null }
export interface ThemeMover { id: string; name: string; volume: number; delta_volume_pct: number; sentiment_score: number | null }
export interface Momentum { kpis: MomentumKpi[]; movers: { rising: ThemeMover[]; falling: ThemeMover[] }; needs_generation: boolean }

export async function fetchMomentum(projectId: number, filters: AnalyticsFilters = {}): Promise<Momentum> {
  const r = await apiFetch(`/projects/${projectId}/analytics/momentum${qs(filters)}`);
  if (!r.ok) throw new Error(`fetchMomentum failed: ${r.status}`);
  return r.json();
}

export async function fetchBrandComparison(projectId: number, filters: AnalyticsFilters = {}): Promise<BrandComparisonRow[]> {
  const r = await apiFetch(`/projects/${projectId}/analytics/brand-comparison${qs(filters)}`);
  if (!r.ok) throw new Error(`fetchBrandComparison failed: ${r.status}`);
  return (await r.json()).brands;
}

export interface EntitySentiment { pos: number; neu: number; neg: number }
export interface EntityItem { entity: string; volume: number; sentiment: EntitySentiment }
export interface Entities { hashtags: EntityItem[]; mentions: EntityItem[] }

export async function fetchEntities(projectId: number, filters: AnalyticsFilters = {}): Promise<Entities> {
  const r = await apiFetch(`/projects/${projectId}/analytics/entities${qs(filters)}`);
  if (!r.ok) throw new Error(`fetchEntities failed: ${r.status}`);
  return r.json();
}

export interface SentimentEnrichStatus {
  status: "idle" | "running" | "done" | "error" | "stopped";
  total: number;
  done: number;
  failed: number;
  remaining: number;
  stop_reason?: string | null;   // con status "stopped": codice dell'AI (es. "ai_disabled")
  rules_count?: number;          // mention con il solo voto di base gratuito (dizionario)
  mode?: "rules" | "student";    // quale lavoro è in corso / ha girato per ultimo
  phase?: "teacher" | "training" | "applying";   // solo mode "student"
  report?: {                     // esito della prova dell'allievo
    ok: boolean; reason: "pochi_esempi" | "non_migliora" | null;
    accuracy: number | null; baseline: number | null; taught: number;
  };
}

export async function getSentimentEnrichStatus(projectId: number): Promise<SentimentEnrichStatus> {
  const r = await apiFetch(`/projects/${projectId}/sentiment/enrich/status`);
  if (!r.ok) throw new Error(`getSentimentEnrichStatus failed: ${r.status}`);
  return r.json();
}

export async function startSentimentEnrich(projectId: number): Promise<{ total: number }> {
  const r = await apiFetch(`/projects/${projectId}/sentiment/enrich`, { method: "POST" });
  if (!r.ok) return aiFail(r, "startSentimentEnrich");
  return r.json();
}

export async function startSentimentRules(projectId: number): Promise<{ total: number }> {
  const r = await apiFetch(`/projects/${projectId}/sentiment/rules`, { method: "POST" });
  if (!r.ok) throw new Error(`startSentimentRules failed: ${r.status}`);
  return r.json();
}

export async function startSentimentStudent(projectId: number): Promise<{ total: number }> {
  const r = await apiFetch(`/projects/${projectId}/sentiment/student`, { method: "POST" });
  if (!r.ok) return aiFail(r, "startSentimentStudent");
  return r.json();
}

export interface AgeStatus { status: "idle" | "running" | "done" | "error"; total: number; done: number; remaining: number; }

export async function getAgeStatus(projectId: number): Promise<AgeStatus> {
  const r = await apiFetch(`/projects/${projectId}/age/status`);
  if (!r.ok) throw new Error(`getAgeStatus failed: ${r.status}`);
  return r.json();
}

export async function startAgeEstimate(projectId: number): Promise<{ total: number }> {
  const r = await apiFetch(`/projects/${projectId}/age/estimate`, { method: "POST" });
  if (!r.ok) throw new Error(`startAgeEstimate failed: ${r.status}`);
  return r.json();
}

export interface AgeRefineStatus { status: "idle" | "running" | "done" | "error" | "stopped"; total: number; done: number; failed: number; remaining: number; stop_reason?: string | null; }

export async function getAgeRefineStatus(projectId: number): Promise<AgeRefineStatus> {
  const r = await apiFetch(`/projects/${projectId}/age/refine/status`);
  if (!r.ok) throw new Error(`getAgeRefineStatus failed: ${r.status}`);
  return r.json();
}

export async function startAgeRefine(projectId: number, topN?: number): Promise<{ total: number }> {
  const q = topN != null ? `?top_n=${topN}` : "";
  const r = await apiFetch(`/projects/${projectId}/age/refine${q}`, { method: "POST" });
  if (!r.ok) return aiFail(r, "startAgeRefine");
  return r.json();
}


// ---------------------------------------------------------------------------------------------
// RepTech (enti vigilati, interlocuzioni) — /projects/{id}/reptech/*

export type SentimentClass = "fortemente negativo" | "negativo" | "neutro" | "positivo" | "fortemente positivo";
export const SENTIMENT_CLASSES: SentimentClass[] = [
  "fortemente negativo", "negativo", "neutro", "positivo", "fortemente positivo",
];

export interface ReptechFilters {
  period?: string;            // "AAAA" | "AAAA-MM"
  entities?: string[];
  categories?: string[];
  topics?: string[];
  sentiments?: SentimentClass[];
  score_min?: number;
  score_max?: number;
  channels?: string[];
  langs?: string[];
  model?: number;             // RF-IA-RETR-OBB-001: risultati di un modello del registro (default: attivo)
}

/** Query string con chiavi ripetute per i filtri multi-valore (?entities=a&entities=b). */
export function reptechQuery(f: ReptechFilters, extra: Record<string, string | number | undefined> = {}): string {
  const p = new URLSearchParams();
  if (f.period) p.set("period", f.period);
  for (const key of ["entities", "categories", "topics", "sentiments", "channels", "langs"] as const) {
    for (const v of f[key] ?? []) p.append(key, v);
  }
  if (f.score_min !== undefined) p.set("score_min", String(f.score_min));
  if (f.score_max !== undefined) p.set("score_max", String(f.score_max));
  if (f.model !== undefined) p.set("model", String(f.model));
  for (const [k, v] of Object.entries(extra)) if (v !== undefined) p.set(k, String(v));
  return p.toString();
}

export type SentimentSplit = Record<SentimentClass, number>;
export interface MonthlyKind { month: string; explicit: number; implicit: number; total: number }
export interface TopicRow { topic: string; count: number; sentiment: SentimentSplit; avg_score: number | null }
export interface Popularity { total: number; avg: number | null; monthly_avg: { month: string; avg: number }[] }
export interface PopularityPair { reposts: Popularity; likes: Popularity }
export interface RankedEntity { entity: string; name: string; count: number; negative: number; negative_pct: number | null }

export interface GeneralTopicRow {
  topic: number; label: string; keywords: string[]; count: number; pct: number | null;
  sentiment: SentimentSplit; avg_score: number | null;
}

/** Utenti che scrivono agli enti (RF-SOCIAL-OBB-015). */
export interface AuthorStats {
  users: number; multi_post_users: number; multi_entity_users: number; avg_posts_per_user: number | null;
  top: { author: string; posts: number; entities: string[]; entity_names?: string[] }[];
}

export interface ReptechSocial {
  posts: {
    total: number; private: number; explicit: number; implicit: number;
    explicit_private: number; implicit_private: number; implicit_pct: number | null;
    monthly: MonthlyKind[]; sentiment: SentimentSplit; avg_score: number | null; avg_score_private: number | null;
    topics: TopicRow[]; topics_private?: TopicRow[]; general_topics?: GeneralTopicRow[]; tones?: TonePoint[]; tone_refined?: number;
    authors?: AuthorStats;
    popularity: { explicit: PopularityPair; implicit: PopularityPair; all: PopularityPair;
      explicit_private?: PopularityPair; implicit_private?: PopularityPair; private?: PopularityPair };
  };
  entity_posts: { total: number; to_users: number; to_users_pct: number | null; monthly: { month: string; count: number }[];
    replies_to_private?: number; no_repost?: number; reposts?: number; citing_users?: number };
  interlocutions: {
    total: number; explicit: number; implicit: number; monthly: MonthlyKind[];
    reiterations: number; reiterations_pct: number | null; topics: TopicRow[]; sentiment: SentimentSplit;
    general_topics?: GeneralTopicRow[]; tones?: TonePoint[]; avg_score: number | null; popularity: PopularityPair;
    authors?: AuthorStats;
    explicit_answered: number; explicit_answered_pct: number | null; avg_first_response_minutes: number | null;
    response_methods: Record<string, number>; answered: number; outcomes: Record<"positivo" | "negativo" | "in_privato" | "non_determinato", number>;
    resolved: number; resolved_pct: number | null; private_handoff: number; avg_resolution_minutes: number | null;
  };
  anomalies?: SocialAnomaly[];
}

/** Anomalia sui social (RF-SOCIAL-QUAN-002): crescita repentina di un indicatore per ente. */
export interface SocialAnomaly {
  kind: "interlocutions" | "reposts" | "likes"; entity: string; name: string; month: string;
  value: number; baseline: number; severity: number;
}

export interface ReptechHome {
  totals: { posts: number; interlocutions: number; articles: number };
  posts: { top_volume: RankedEntity[]; top_negative: RankedEntity[] };
  interlocutions: { top_volume: RankedEntity[]; top_negative: RankedEntity[] };
  explicit_chart: { entity: string; name: string; explicit: number; unanswered: number; reclami: number | null; negative_pct: number | null }[];
  articles: { top_volume: RankedEntity[]; top_negative: RankedEntity[]; topics: TopicRow[] };
  topics: TopicRow[];
}

export interface EntityRow {
  entity: string; name: string; category: string | null; abi: string | null;
  posts: number; explicit: number; implicit: number; interlocutions: number; negative_pct: number | null;
  articles: number; avg_score: number | null; response_rate: number | null; avg_first_response_minutes: number | null;
  resolved_pct: number | null; avg_resolution_minutes: number | null;
}

export interface EntityCard {
  entity: { key: string; name: string; category: string | null; abi: string | null };
  stats: { year: number; reclami: number | null; esposti: number | null; ricorsi_abf: number | null; rapporti: number | null } | null;
  home: ReptechHome;
  social: ReptechSocial;
}

export interface ReptechFiltersMeta {
  entities: { key: string; name: string; category: string | null }[];
  categories: string[]; topics: string[]; channels: string[]; langs: string[];
  months: string[]; years: string[]; sentiments: SentimentClass[]; topic_names?: Record<string, string>;
  models?: { id: number; label: string; version: string; active: boolean; predictions: number }[];
}

export type ReptechMentionKind = "posts" | "interlocutions" | "articles" | "entity_posts" | "all";
export interface ReptechMention extends ToneFields {
  id: number; text: string | null; title: string | null; url: string | null; channel: string | null;
  language: string | null; author: string | null; published_at: string | null; likes: number | null; reposts: number | null;
  entity: string | null; entity_name: string | null; mention_kind: string | null; author_role: string | null;
  sentiment_class: SentimentClass | null; sentiment_score: number | null; sentiment_rationale: string | null;
  topic: string | null; topics: string[]; topic_evidence: string[]; topic_general?: number | null;
  interlocution: null | { response_text: string | null; response_at: string | null; response_minutes: number | null; match_method: string; reiteration: boolean;
    outcome: string | null; private_handoff: boolean; resolution_minutes: number | null; outcome_text: string | null };
}

export interface Anomaly {
  kind: "volume" | "sentiment"; entity: string; name: string; month: string;
  value: number; baseline: number; severity: number;
}

export interface ReptechNews {
  totals: {
    articles: number; tutela: number; tutela_pct: number | null; avg_score: number | null;
    avg_score_tutela: number | null; sentiment_tutela: SentimentSplit; unassigned_general: number;
  };
  sentiment: { class: SentimentClass; count: number; pct: number | null }[];
  ambiti: (TopicRow & { pct: number | null; keywords: { keyword: string; count: number }[] })[];
  general: GeneralTopicRow[];
  monthly_sentiment: ({ month: string; total: number } & Record<SentimentClass, number>)[];
  monthly_topics: { series: string[]; rows: ({ month: string } & Record<string, number | string>)[] };
  anomalies: Anomaly[];
}

export interface SourceCount { source: string; count: number }
export interface ReptechComparison {
  totals: { posts: number; articles: number; posts_score: number | null; articles_score: number | null };
  monthly: { month: string; posts: number; articles: number; posts_score: number | null; articles_score: number | null }[];
  sentiment: {
    class: SentimentClass; posts: number; articles: number; posts_pct: number | null; articles_pct: number | null;
    posts_by_source: SourceCount[]; articles_by_source: SourceCount[];
  }[];
}

export interface ReptechTopicDetail {
  topic: string; name: string;
  totals: { posts: number; articles: number; interlocutions: number; avg_score: number | null };
  sentiment: SentimentSplit;
  entities: { entity: string; name: string; posts: number; articles: number; count: number; share_pct: number | null;
    negative_pct: number | null; avg_score: number | null }[];
  monthly: { month: string; posts: number; articles: number }[];
  keywords: { keyword: string; count: number }[];
}

export interface TopicModelRun {
  id: number; status: "queued" | "running" | "done" | "failed"; model_version: string | null;
  n_docs: Record<string, number> | null; error: string | null; requested_by: string | null;
  created_at: string | null; started_at: string | null; finished_at: string | null;
}
export interface TopicModelStatus { latest: TopicModelRun | null; active: TopicModelRun | null; topics: Record<string, number> }

export interface DictionaryUpload {
  id: number; kind: "enti" | "tematico"; filename: string; note: string | null; user: string | null;
  uploaded_at: string | null; effective_from: string; status: "valid" | "invalid"; errors: string[];
  applied_now: boolean; deleted: boolean; can_delete: boolean; in_force: boolean;
}

export interface EnrichStatus {
  status: "idle" | "running" | "done" | "error" | "stopped"; stage?: string; total?: number; done?: number;
  failed?: number; classified?: number; excluded?: Record<string, number> | null; kind?: string; model_id?: number | null;
  warning?: string | null; error?: string | null; stop_reason?: string | null;
}

async function rtGet<T>(projectId: number, path: string, f: ReptechFilters = {}, extra = {}): Promise<T> {
  const r = await apiFetch(`/projects/${projectId}/reptech/${path}?${reptechQuery(f, extra)}`);
  if (!r.ok) throw new Error(`reptech ${path} failed: ${r.status}`);
  return r.json();
}

export const getReptechFiltersMeta = (pid: number) => rtGet<ReptechFiltersMeta>(pid, "filters-meta");
export const getReptechHome = (pid: number, f: ReptechFilters) => rtGet<ReptechHome>(pid, "home", f);
export const getReptechSocial = (pid: number, f: ReptechFilters) => rtGet<ReptechSocial>(pid, "social", f);
export const getReptechEntities = (pid: number, f: ReptechFilters) => rtGet<EntityRow[]>(pid, "entities", f);
export const getReptechEntityCard = (pid: number, key: string, f: ReptechFilters) =>
  rtGet<EntityCard>(pid, `entities/${encodeURIComponent(key)}`, f);

export const getReptechNews = (pid: number, f: ReptechFilters) => rtGet<ReptechNews>(pid, "news", f);
export const getReptechComparison = (pid: number, f: ReptechFilters) => rtGet<ReptechComparison>(pid, "comparison", f);
export const getReptechTopicDetail = (pid: number, topic: string, f: ReptechFilters) =>
  rtGet<ReptechTopicDetail>(pid, `topics/${encodeURIComponent(topic)}`, f);
export const getTopicModelStatus = (pid: number) => rtGet<TopicModelStatus>(pid, "topic-model");

export async function requestTopicModel(pid: number): Promise<TopicModelRun> {
  const r = await apiFetch(`/projects/${pid}/reptech/topic-model`, { method: "POST" });
  if (!r.ok) throw new Error(`topic model failed: ${r.status}`);
  return r.json();
}

/** Opzioni della lettura contenuti: ordinamento per sentiment, parola chiave, topic generale. */
export interface MentionQuery { order?: "date" | "sentiment"; keyword?: string; general_topic?: number; search?: string }

export async function listReptechMentions(
  pid: number, f: ReptechFilters, kind: ReptechMentionKind, limit = 20, offset = 0, q: MentionQuery = {},
): Promise<{ rows: ReptechMention[]; total: number }> {
  const r = await apiFetch(`/projects/${pid}/reptech/mentions?${reptechQuery(f, { kind, limit, offset, ...q })}`);
  if (!r.ok) throw new Error(`reptech mentions failed: ${r.status}`);
  return { rows: await r.json(), total: Number(r.headers.get("X-Total-Count") ?? 0) };
}

export async function listDictionaries(pid: number, kind?: "enti" | "tematico"): Promise<DictionaryUpload[]> {
  return rtGet<DictionaryUpload[]>(pid, "dictionaries", {}, { kind });
}

export async function uploadDictionary(
  pid: number, kind: "enti" | "tematico", file: File, note: string, applyNow: boolean,
): Promise<DictionaryUpload> {
  const form = new FormData();
  form.append("kind", kind);
  form.append("note", note);
  form.append("apply_now", String(applyNow));
  form.append("file", file);
  const r = await apiFetch(`/projects/${pid}/reptech/dictionaries`, { method: "POST", body: form });
  if (!r.ok) {
    const detail = await r.json().catch(() => ({}));
    throw new Error(typeof detail.detail === "string" ? detail.detail : `upload failed: ${r.status}`);
  }
  return r.json();
}

export async function deleteDictionary(pid: number, uploadId: number): Promise<void> {
  const r = await apiFetch(`/projects/${pid}/reptech/dictionaries/${uploadId}`, { method: "DELETE" });
  if (!r.ok) {
    const detail = await r.json().catch(() => ({}));
    throw new Error(typeof detail.detail === "string" ? detail.detail : `delete failed: ${r.status}`);
  }
}

export function dictionaryFileUrl(pid: number, uploadId: number): string {
  return `${BASE}/projects/${pid}/reptech/dictionaries/${uploadId}/file`;
}

export async function startReptechEnrich(pid: number): Promise<EnrichStatus> {
  const r = await apiFetch(`/projects/${pid}/reptech/enrich`, { method: "POST" });
  if (!r.ok) throw new Error(`enrich failed: ${r.status}`);
  return r.json();
}

export const getReptechEnrichStatus = (pid: number) => rtGet<EnrichStatus>(pid, "enrich/status");

// --- Area Supervisor: monitoraggio modelli e interscambio flussi ------------------------------

export interface RegistryModel {
  id: number; version: string; backend: string; label: string; params: Record<string, string>;
  active: boolean; predictions: number; created_at: string | null; rebuildable: boolean;
}
export type AnalysisKind = "all" | "sentiment" | "topic" | "interlocution" | "tone";
/** Campi del tono (RF-SOCIAL-QUAL-001), comuni a contenuti, playground e dashboard. */
export interface ToneFields {
  tone?: string | null; tone_label?: string | null; tone_confidence?: number | null; tone_evidence?: string[];
  tone_source?: string | null; sentiment_refined_from?: string | null;
}
export interface TonePoint { tone: string; label: string; count: number; pct: number | null; avg_score: number | null; negative_pct: number | null }
export interface AnalyzeResult extends ToneFields {
  text: string; source_type: string; entity: string | null; entity_name: string | null; mention_kind: string | null;
  masked_text: string; model: string | null;
  sentiment_class?: SentimentClass | null; sentiment_score?: number | null; rationale?: string | null;
  interlocution?: boolean | null; error?: string | null;
  topic?: string | null; topic_name?: string | null; topic_confidence?: number; topic_evidence?: string[]; topics?: string[];
  general_topic?: { id: number; label: string; matched: string[] } | null;
}
export interface FileResult { name: string; content_base64: string }
export interface EvalSummary {
  rows: number; model: string | null; file: FileResult;
  sentiment?: { n: number; missing: number; neg_precision: number; neg_recall: number; macro_f1: number;
    points: Record<string, number>; requirement_points: number; confusion: { gold: string; pred: string; n: number }[] };
  topic?: { n: number; misclassification: number; unclassified: number; accuracy: number;
    points: Record<string, number>; requirement_points: number };
  tone?: { n: number; accuracy: number; macro_f1: number;
    per_tone: { tone: string; label: string; support: number; precision: number; recall: number; f1: number }[];
    calibration: { from: number; to: number; n: number; accuracy: number }[] };
  tone_refinement?: { changed: number; macro_f1_without_tone: number; macro_f1_with_tone: number; delta_macro_f1: number;
    neg_recall_without_tone: number; neg_recall_with_tone: number; neg_precision_without_tone: number; neg_precision_with_tone: number };
}
export interface BiasMode { n: number; changed_pct: number | null; by_substitute: { substitute: string; n: number; changed_pct: number; mean_delta: number }[] }
export interface BiasSummary { rows: number; substitutes: string[]; model: string | null; file: FileResult; modes: Record<string, BiasMode> }
export interface TopicRunRow extends TopicModelRun {
  metrics: Record<string, { n_topics: number; diversity_pct?: number; coherence_npmi?: number; coherence_umass?: number; coherence_npmi_pct?: number | null }> | null;
}

async function rtJson<T>(pid: number, path: string, init: RequestInit): Promise<T> {
  const r = await apiFetch(`/projects/${pid}/reptech/${path}`, init);
  if (!r.ok) {
    const body = await r.json().catch(() => ({}));
    if (r.status === 409 && typeof body.detail === "string" && typeof body.code === "string") throw new AiError(body.detail, body.code);
    throw new Error(typeof body.detail === "string" ? body.detail : `${path} failed: ${r.status}`);
  }
  return r.json();
}
const jsonBody = (body: unknown): RequestInit => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

function form(fields: Record<string, string | number | undefined | null>, file: File): FormData {
  const f = new FormData();
  for (const [k, v] of Object.entries(fields)) if (v !== undefined && v !== null && v !== "") f.append(k, String(v));
  f.append("file", file);
  return f;
}

export const listModels = (pid: number) => rtGet<RegistryModel[]>(pid, "models");
export const runModel = (pid: number, body: { backend: "llm" | "lexicon"; llm_model?: string; activate?: boolean }) =>
  rtJson<EnrichStatus>(pid, "models/run", jsonBody(body));
export const activateModel = (pid: number, id: number) => rtJson<EnrichStatus>(pid, `models/${id}/activate`, { method: "POST" });
export const listTopicRuns = (pid: number) => rtGet<TopicRunRow[]>(pid, "topic-model/runs");
export const playgroundAnalyze = (pid: number, body: { text: string; analysis: AnalysisKind; target?: string; source?: string; model_id?: number }) =>
  rtJson<AnalyzeResult>(pid, "playground/analyze", jsonBody(body));
export const monitorEvaluate = (pid: number, file: File, modelId?: number) =>
  rtJson<EvalSummary>(pid, "monitor/evaluate", { method: "POST", body: form({ model_id: modelId }, file) });
export const monitorBias = (pid: number, file: File, substitutes: string, modelId?: number) =>
  rtJson<BiasSummary>(pid, "monitor/bias", { method: "POST", body: form({ model_id: modelId, substitutes }, file) });

/** Playground batch: stesso Excel con le colonne dei risultati (download). */
export async function playgroundBatch(pid: number, file: File, analysis: AnalysisKind, modelId?: number): Promise<{ blob: Blob; name: string; rows: number }> {
  const r = await apiFetch(`/projects/${pid}/reptech/playground/batch`, { method: "POST", body: form({ analysis, model_id: modelId }, file) });
  if (!r.ok) {
    const detail = await r.json().catch(() => ({}));
    throw new Error(typeof detail.detail === "string" ? detail.detail : `batch failed: ${r.status}`);
  }
  const name = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") ?? "")?.[1] ?? "risultati.xlsx";
  return { blob: await r.blob(), name, rows: Number(r.headers.get("X-Rows") ?? 0) };
}

export const listIndicatorMonths = (pid: number) => rtGet<{ current: string; months: string[] }>(pid, "interchange/indicators");
export function indicatorFileUrl(pid: number, kind: "social" | "news", month: string, format: "xlsx" | "csv"): string {
  return `${BASE}/projects/${pid}/reptech/interchange/indicators/${kind}/${month}?format=${format}`;
}

// --- Reportistica (RF-WEB-DASH-GEN-OBB-004) ------------------------------------------------

export type ReportKind = "ente" | "tematico" | "periodico" | "classifica";
export type ReportFormat = "pdf" | "xlsx" | "csv";
export async function downloadReptechReport(pid: number, kind: ReportKind, format: ReportFormat, f: ReptechFilters,
  params: { entity?: string; year?: number; topic?: string } = {}): Promise<{ blob: Blob; name: string }> {
  const r = await apiFetch(`/projects/${pid}/reptech/reports/${kind}?${reptechQuery(f, { format, ...params })}`);
  if (!r.ok) {
    const detail = await r.json().catch(() => ({}));
    throw new Error(typeof detail.detail === "string" ? detail.detail : `report failed: ${r.status}`);
  }
  const name = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") ?? "")?.[1] ?? `report.${format}`;
  return { blob: await r.blob(), name };
}

// --- Vista annuale (RF-WEB-DASH-VIS-OBB-001…004) -------------------------------------------

export interface AnnualEntity {
  entity: string; name: string; category: string | null; posts: number; interlocutions: number;
  rapporti: number | null; reclami: number | null; esposti: number | null; ricorsi_abf: number | null;
  finanziamenti: number | null; raccolta: number | null; has_stats: boolean; octile: number | null;
  posts_100k: number | null; interlocutions_100k: number | null; reclami_100k: number | null; esposti_100k: number | null;
  ricorsi_abf_100k: number | null; finanziamenti_100k: number | null; raccolta_100k: number | null;
}
export interface AnnualYear {
  entities: AnnualEntity[];
  medians: Record<string, { raw: number | null; per_100k: number | null }>;
  correlations: Record<string, { spearman: number | null; n: number }>;
  totals: { posts: number; interlocutions: number; entities_with_stats: number };
}
export interface ReptechAnnual { year: number | null; years: number[]; available_years: number[]; by_year: Record<string, AnnualYear> }

export const getReptechAnnual = (pid: number, f: ReptechFilters, year?: number) =>
  rtGet<ReptechAnnual>(pid, "annual", { ...f, period: undefined, topics: undefined, sentiments: undefined }, { year });

// --- Fonti automatiche (/projects/{id}/sources) ---------------------------------------------

export interface DataSourceRow {
  id: number; kind: string; name: string; config: Record<string, string | number | null>; interval_minutes: number;
  enabled: boolean; created_by: string | null; created_at: string | null; last_run_at: string | null;
  last_status: "ok" | "error" | null; last_fetched: number | null; last_new: number | null; last_error: string | null; total_new: number;
}

async function srcJson<T>(pid: number, path: string, init?: RequestInit): Promise<T> {
  const r = await apiFetch(`/projects/${pid}/sources${path}`, init);
  if (!r.ok) {
    const detail = await r.json().catch(() => ({}));
    throw new Error(typeof detail.detail === "string" ? detail.detail : `sources failed: ${r.status}`);
  }
  return r.status === 204 ? (undefined as T) : r.json();
}
// --- Brand tracciati: proposta AI (/projects/{id}/brands/suggest) ---------------------------

export interface BrandSuggestion { name: string; keywords: string[]; sample_mentions: number }
export async function suggestBrands(projectId: number, model?: string): Promise<{ suggestions: BrandSuggestion[]; checked: number }> {
  const r = await apiFetch(`/projects/${projectId}/brands/suggest`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(model ? { model } : {}),
  });
  if (!r.ok) return aiFail(r, "brands suggest");
  return r.json();
}

export const listSourceKinds = (pid: number) => srcJson<{ kind: string; label: string }[]>(pid, "/kinds");
export const listSources = (pid: number) => srcJson<DataSourceRow[]>(pid, "");
export const createSource = (pid: number, body: { kind: string; name: string; config: Record<string, unknown>; interval_minutes: number }) =>
  srcJson<DataSourceRow>(pid, "", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
export const updateSource = (pid: number, id: number, body: Partial<Pick<DataSourceRow, "enabled" | "interval_minutes" | "name">>) =>
  srcJson<DataSourceRow>(pid, `/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
export const deleteSource = (pid: number, id: number) => srcJson<void>(pid, `/${id}`, { method: "DELETE" });
export const runSource = (pid: number, id: number) =>
  srcJson<{ status: string; fetched: number; new: number; error: string | null; source: DataSourceRow }>(pid, `/${id}/run`, { method: "POST" });

// --- Configurazione: help online (RNF-ACC-OBB-003) e controlli sui campi (RNF-ACC-OBB-005) ---

export interface HelpEntry { audience: "tutti" | "utente" | "supervisor"; audience_label: string; title: string; body: string;
  customized: boolean; has_default: boolean; updated_by: string | null }
export interface HelpSection { section: string; label: string; entries: HelpEntry[]; editable: boolean }
export interface HelpIndexRow { section: string; label: string; entries: number }

async function jsonOrError<T>(r: Response, what: string): Promise<T> {
  if (!r.ok) {
    const detail = await r.json().catch(() => ({}));
    throw new Error(typeof detail.detail === "string" ? detail.detail : `${what}: ${r.status}`);
  }
  return r.json();
}
export const getHelpIndex = async () => jsonOrError<HelpIndexRow[]>(await apiFetch("/help"), "help");
export const getHelp = async (section: string) => jsonOrError<HelpSection>(await apiFetch(`/help/${encodeURIComponent(section)}`), "help");
export const saveHelp = async (section: string, audience: string, title: string, body: string) =>
  jsonOrError<HelpSection>(await apiFetch(`/help/${encodeURIComponent(section)}/${audience}`, {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title, body }) }), "help");
export const resetHelp = async (section: string, audience: string) =>
  jsonOrError<HelpSection>(await apiFetch(`/help/${encodeURIComponent(section)}/${audience}`, { method: "DELETE" }), "help");

export const getFieldRules = async (pid: number) =>
  jsonOrError<import("@/lib/fieldRules").FieldRuleRow[]>(await apiFetch(`/projects/${pid}/reptech/field-rules`), "regole");
export const saveFieldRule = async (pid: number, field: string, rule: import("@/lib/fieldRules").FieldRule) =>
  jsonOrError<import("@/lib/fieldRules").FieldRuleRow[]>(await apiFetch(`/projects/${pid}/reptech/field-rules/${field}`, {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(rule) }), "regole");
export const resetFieldRule = async (pid: number, field: string) =>
  jsonOrError<import("@/lib/fieldRules").FieldRuleRow[]>(await apiFetch(`/projects/${pid}/reptech/field-rules/${field}`, { method: "DELETE" }), "regole");

// --- Registro di sicurezza (RNF-SEC-OBB-010/011/012) ---

export interface AuditRow { id: number; ts: string; event: string; label: string; outcome: "ok" | "fail"; user: string | null;
  ip: string | null; detail: Record<string, unknown> | null; request_id: string | null }
export interface AuditQuery { event?: string; outcome?: string; user?: string; from?: string; to?: string }
const auditParams = (q: AuditQuery, extra: Record<string, string> = {}) =>
  new URLSearchParams(Object.entries({ ...q, ...extra }).filter(([, v]) => v) as [string, string][]).toString();
export async function listAudit(q: AuditQuery, limit: number, offset: number): Promise<{ rows: AuditRow[]; total: number }> {
  const r = await apiFetch(`/audit/events?${auditParams(q, { limit: String(limit), offset: String(offset) })}`);
  const rows = await jsonOrError<AuditRow[]>(r, "registro");
  return { rows, total: Number(r.headers.get("X-Total-Count") ?? rows.length) };
}
export async function exportAudit(q: AuditQuery): Promise<Blob> {
  const r = await apiFetch(`/audit/events.csv?${auditParams(q)}`);
  if (!r.ok) throw new Error(`esportazione: ${r.status}`);
  return r.blob();
}
export const verifyAudit = async () =>
  jsonOrError<{ ok: boolean; checked: number; broken_at: number | null }>(await apiFetch("/audit/verify"), "verifica");
export const auditAlerts = async () =>
  jsonOrError<{ hours: number; failed_logins: number; locked_accounts: number; denied_access: number; alert: boolean }>(
    await apiFetch("/audit/alerts"), "allarmi");
export const auditEventTypes = async () =>
  jsonOrError<{ event: string; label: string }[]>(await apiFetch("/audit/event-types"), "eventi");

// --- Conservazione, estrazione e cancellazione dei dati (RNF-PRIV-OBB-004) ---

export interface RetentionPolicy {
  social_months: number | null; news_months: number | null; updated_by: string | null; updated_at: string | null;
  last_run_at: string | null;
  last_run_result: { at: string; status: "ok" | "error"; social?: number; news?: number; deleted?: number } | null;
  min_months: number; max_months: number; editable: boolean;
}
export interface RetentionPreview {
  social: { months: number | null; cutoff: string | null; count: number };
  news: { months: number | null; cutoff: string | null; count: number };
  total: number;
}
const retBase = (pid: number) => `/projects/${pid}/reptech/retention`;
const monthsParam = (m: number | null) => (m === null ? "" : String(m));

export const getRetention = async (pid: number) => jsonOrError<RetentionPolicy>(await apiFetch(retBase(pid)), "conservazione");
export const saveRetention = async (pid: number, social_months: number | null, news_months: number | null) =>
  jsonOrError<RetentionPolicy>(await apiFetch(retBase(pid), {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ social_months, news_months }) }), "conservazione");
export const previewRetention = async (pid: number, social: number | null, news: number | null) =>
  jsonOrError<RetentionPreview>(await apiFetch(`${retBase(pid)}/preview?${new URLSearchParams({
    social_months: monthsParam(social), news_months: monthsParam(news) }).toString()}`), "anteprima");
export const matchingContents = async (pid: number, f: ContentFilters) =>
  jsonOrError<Counts>(await apiFetch(`${retBase(pid)}/matching?${filtersQuery(f)}`), "conteggio");
export async function exportContents(pid: number, f: ContentFilters): Promise<{ blob: Blob; name: string }> {
  const r = await apiFetch(`${retBase(pid)}/export.csv?${filtersQuery(f)}`);
  if (!r.ok) {
    const detail = await r.json().catch(() => ({}));
    throw new Error(typeof detail.detail === "string" ? detail.detail : `estrazione: ${r.status}`);
  }
  const name = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") ?? "")?.[1] ?? "contenuti.csv";
  return { blob: await r.blob(), name };
}
export const deleteContents = async (pid: number, f: ContentFilters, expected_total: number) =>
  jsonOrError<Counts>(await apiFetch(`${retBase(pid)}/delete`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kind: f.kind, date_from: f.date_from || null, date_to: f.date_to || null,
      entity: f.entity || null, confirm: true, expected_total }) }), "cancellazione");

// ---------------------------------------------------------------------------
// Brandwatch
// ---------------------------------------------------------------------------

export async function bwTokenSave(email: string, password: string): Promise<void> {
  const r = await apiFetch("/me/brandwatch-token", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password }) });
  if (!r.ok) {
    const detail = await r.json().then((d: { detail?: string }) => d.detail).catch(() => null);
    throw new Error(detail ?? `Errore ${r.status}`);
  }
}

export async function bwTokenStatus(): Promise<{ has_token: boolean; created_at: string | null }> {
  const r = await apiFetch("/me/brandwatch-token");
  if (!r.ok) throw new Error(`bwTokenStatus failed: ${r.status}`);
  return r.json();
}

export async function bwTokenDelete(): Promise<void> {
  const r = await apiFetch("/me/brandwatch-token", { method: "DELETE" });
  if (!r.ok && r.status !== 204) throw new Error(`bwTokenDelete failed: ${r.status}`);
}

export async function fetchBwProjects(): Promise<{ id: number; name: string }[]> {
  const r = await apiFetch("/sources/brandwatch/projects");
  if (!r.ok) throw new Error(`fetchBwProjects failed: ${r.status}`);
  return r.json();
}

export async function fetchBwQueries(bwProjectId: number): Promise<{ id: number; name: string }[]> {
  const r = await apiFetch(`/sources/brandwatch/projects/${bwProjectId}/queries`);
  if (!r.ok) throw new Error(`fetchBwQueries failed: ${r.status}`);
  return r.json();
}

export async function bwPull(projectId: number, body: { bw_project_id: number; bw_query_id: number; start_date: string; end_date: string }): Promise<{ total: number; inserted: number; skipped: number }> {
  const r = await apiFetch(`/projects/${projectId}/sources/brandwatch/pull`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(`bwPull failed: ${r.status}`);
  return r.json();
}

export async function bwSyncConfig(projectId: number, body: { enabled: boolean; schedule: string; bw_project_id: number; bw_query_id: number }): Promise<void> {
  const r = await apiFetch(`/projects/${projectId}/sources/brandwatch/sync-config`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(`bwSyncConfig failed: ${r.status}`);
}

export async function bwSyncDelete(projectId: number): Promise<void> {
  const r = await apiFetch(`/projects/${projectId}/sources/brandwatch/sync-config`, { method: "DELETE" });
  if (!r.ok && r.status !== 204) throw new Error(`bwSyncDelete failed: ${r.status}`);
}

// ---- Lens (VeraLab-style dashboard) ----
export async function getLensRows(projectId: number): Promise<import("@/lib/lens/types").LensPayload> {
  const r = await apiFetch(`/projects/${projectId}/lens/rows`);
  if (!r.ok) throw new Error(`getLensRows failed: ${r.status}`);
  const { normalizeLensPayload } = await import("@/lib/lens/compat");
  return normalizeLensPayload(await r.json());
}

/** account owners of the threads (max 40, most mentions first); [] when the data has no thread owners. Light: no rows. */
export async function getLensOwners(projectId: number): Promise<import("@/lib/lens/types").LensOwner[]> {
  const r = await apiFetch(`/projects/${projectId}/lens/owners`);
  if (!r.ok) throw new Error(`getLensOwners failed: ${r.status}`);
  const body = await r.json();
  return Array.isArray(body?.owners) ? body.owners : [];
}

export async function getLensPosts(projectId: number, ids: number[]): Promise<import("@/lib/lens/types").LensPost[]> {
  const r = await apiFetch(`/projects/${projectId}/lens/posts`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ids }),
  });
  if (!r.ok) throw new Error(`getLensPosts failed: ${r.status}`);
  const { normalizeLensPosts } = await import("@/lib/lens/compat");
  return normalizeLensPosts(await r.json());
}
