import { ContentFilters, Counts, filtersQuery } from "@/lib/retention";

const BASE = "/api";

async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const r = await fetch(`${BASE}${path}`, { credentials: "include", ...init });
  if (r.status === 401 && !path.startsWith("/auth")) {
    window.dispatchEvent(new Event("auth:unauthorized"));
  }
  return r;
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
  gender_breakdown: CoverageBreakdown;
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
export interface IndicesResult {
  visibility: { value: number; series: SeriesPoint[]; weights: Record<string, number>; basis: string; delta: number | null; extremes: IndexExtremes | null };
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
  if (!r.ok) throw new Error(`fetchPeakSummary failed: ${r.status}`);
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
export interface AiModelsResponse { default: string; models: AiModel[] }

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
  if (!r.ok) throw new Error(`generateInsight failed: ${r.status}`);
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
}

export interface ThemesMeta { generated_at: string | null; model: string | null; count: number; focus: string }

export interface ThemesResult {
  needs_generation: boolean;
  themes: Theme[];
  classified: number;
  unclassified: number;
  total: number;
  meta: ThemesMeta | null;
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
  if (!r.ok) throw new Error(`generateThemes failed: ${r.status}`);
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
  if (!r.ok) throw new Error(`askData failed: ${r.status}`);
  return r.json();
}

export interface LlmKeyStatus {
  provider: string;
  label: string;
  configured: boolean;
  source: "db" | "env" | null;
  hint: string | null;
  updated_at: string | null;
}

export async function listLlmKeys(): Promise<LlmKeyStatus[]> {
  const r = await apiFetch("/settings/llm-keys");
  if (!r.ok) throw new Error(`listLlmKeys failed: ${r.status}`);
  return r.json();
}

export async function setLlmKey(provider: string, key: string): Promise<LlmKeyStatus> {
  const r = await apiFetch(`/settings/llm-keys/${provider}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ key }),
  });
  if (!r.ok) throw new Error(`setLlmKey failed: ${r.status}`);
  return r.json();
}

export async function deleteLlmKey(provider: string): Promise<void> {
  const r = await apiFetch(`/settings/llm-keys/${provider}`, { method: "DELETE" });
  if (!r.ok) throw new Error(`deleteLlmKey failed: ${r.status}`);
}

export async function testLlmKey(provider: string): Promise<{ ok: boolean; error?: string }> {
  const r = await apiFetch(`/settings/llm-keys/${provider}/test`, { method: "POST" });
  if (!r.ok) throw new Error(`testLlmKey failed: ${r.status}`);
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
  user: { id: number; email: string; name: string | null; role: "owner" | "admin" | "member"; source?: "local" | "bank" };
  org: { id: number; name: string };
  password?: import("@/lib/service").PasswordStatus;
}

export interface Member {
  id: number;
  email: string;
  name: string | null;
  role: "owner" | "admin" | "member" | "none";
  email_verified: boolean;
  source?: "local" | "bank";
  active?: boolean;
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

/** Regole della password per chi non è ancora entrato (pagina dell'invito). */
export async function getPasswordRules(): Promise<{ strict: boolean; min_length: number }> {
  const r = await apiFetch("/auth/password-rules");
  if (!r.ok) throw new Error(`getPasswordRules failed: ${r.status}`);
  return r.json();
}

export async function acceptInvite(token: string, name: string, password: string): Promise<{ ok: boolean }> {
  const r = await apiFetch("/auth/accept-invite", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, name, password }),
  });
  if (!r.ok) {
    const detail = ((await r.json().catch(() => null)) as { detail?: unknown } | null)?.detail;
    throw Object.assign(new Error(`acceptInvite failed: ${r.status}`), { status: r.status, detail: typeof detail === "string" ? detail : null });
  }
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
  if (!r.ok) throw Object.assign(new Error(`invite failed: ${r.status}`), { status: r.status });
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

export interface ExecutiveSummary { headline: string; bullets: string[]; needs_generation: boolean }

export async function fetchExecutiveSummary(
  projectId: number, filters: AnalyticsFilters = {}, model?: string,
): Promise<ExecutiveSummary> {
  let query = qs(filters);
  if (model) query = addQueryParam(query, "model", model);
  const r = await apiFetch(`/projects/${projectId}/analytics/executive-summary${query}`);
  if (!r.ok) throw new Error(`fetchExecutiveSummary failed: ${r.status}`);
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
  status: "idle" | "running" | "done" | "error";
  total: number;
  done: number;
  failed: number;
  remaining: number;
}

export async function getSentimentEnrichStatus(projectId: number): Promise<SentimentEnrichStatus> {
  const r = await apiFetch(`/projects/${projectId}/sentiment/enrich/status`);
  if (!r.ok) throw new Error(`getSentimentEnrichStatus failed: ${r.status}`);
  return r.json();
}

export async function startSentimentEnrich(projectId: number): Promise<{ total: number }> {
  const r = await apiFetch(`/projects/${projectId}/sentiment/enrich`, { method: "POST" });
  if (!r.ok) throw new Error(`startSentimentEnrich failed: ${r.status}`);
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

export interface AgeRefineStatus { status: "idle" | "running" | "done" | "error"; total: number; done: number; failed: number; remaining: number; }

export async function getAgeRefineStatus(projectId: number): Promise<AgeRefineStatus> {
  const r = await apiFetch(`/projects/${projectId}/age/refine/status`);
  if (!r.ok) throw new Error(`getAgeRefineStatus failed: ${r.status}`);
  return r.json();
}

export async function startAgeRefine(projectId: number, topN?: number): Promise<{ total: number }> {
  const q = topN != null ? `?top_n=${topN}` : "";
  const r = await apiFetch(`/projects/${projectId}/age/refine${q}`, { method: "POST" });
  if (!r.ok) throw new Error(`startAgeRefine failed: ${r.status}`);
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
/** Media e andamento sui soli contenuti per cui la fonte fornisce il dato (`available`): un dato mancante non è uno zero. */
export interface Popularity { total: number; avg: number | null; available?: number; monthly_avg: { month: string; avg: number }[] }
export interface PopularityPair { reposts: Popularity; likes: Popularity }
export interface RankedEntity { entity: string; name: string; count: number; negative: number; negative_pct: number | null }

export interface GeneralTopicRow {
  topic: number; label: string; keywords: string[]; count: number; pct: number | null;
  sentiment: SentimentSplit; avg_score: number | null;
}

/** Utenti che scrivono agli enti (RF-SOCIAL-OBB-015). */
export interface AuthorStats {
  users: number; multi_post_users: number; multi_entity_users: number; avg_posts_per_user: number | null;
  /** L'utente è la coppia fonte + account: `channel` è la fonte su cui vive l'account. */
  top: { author: string; channel?: string; posts: number; entities: string[]; entity_names?: string[] }[];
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
    reiterations: number; reiterations_pct: number | null; reiterations_same_topic?: number; topics: TopicRow[]; sentiment: SentimentSplit;
    general_topics?: GeneralTopicRow[]; tones?: TonePoint[]; avg_score: number | null; popularity: PopularityPair;
    authors?: AuthorStats;
    explicit_answered: number; explicit_answered_pct: number | null; avg_first_response_minutes: number | null;
    /** Le stesse due misure su tutte le interlocuzioni (esplicite e implicite); le precedenti sono sulle sole esplicite. */
    answered_pct?: number | null; avg_first_response_minutes_all?: number | null;
    response_methods: Record<string, number>; answered: number; outcomes: Record<"positivo" | "negativo" | "in_privato" | "non_determinato", number>;
    resolved: number; resolved_pct: number | null; private_handoff: number; avg_resolution_minutes: number | null;
    /** tre tempi (RF-SOCIAL-OBB-005): medie sulle interlocuzioni con risposta che hanno il valore */
    avg_intervention_minutes?: number | null; avg_entity_resolution_minutes?: number | null; avg_user_confirmation_minutes?: number | null;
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
  language: string | null; language_origin?: "fonte" | "dedotta" | null; author: string | null; published_at: string | null; likes: number | null; reposts: number | null;
  entity: string | null; entity_name: string | null; mention_kind: string | null; author_role: string | null;
  /** solo per i post degli utenti: utente privato o no, e perché ("elenco:<categoria>" | "fonte:<tipo dichiarato>") */
  is_private_user?: boolean | null; non_private_reason?: string | null;
  sentiment_class: SentimentClass | null; sentiment_score: number | null; sentiment_rationale: string | null;
  /** come è stato ottenuto lo score: proposto dal modello, valore atteso sulle probabilità, valore fisso della classe */
  sentiment_score_method?: "modello" | "valore_atteso" | "classe" | null;
  topic: string | null; topics: string[]; topic_evidence: string[]; topic_general?: number | null;
  interlocution: null | { response_text: string | null; response_at: string | null; response_minutes: number | null; match_method: string; reiteration: boolean; reiteration_same_topic?: boolean;
    outcome: string | null; private_handoff: boolean; resolution_minutes: number | null; outcome_text: string | null;
    /** contenuto che dà l'esito: quando, chi lo ha pubblicato e, per l'esito positivo senza risposta dato da
     *  un post dell'ente (decisione Q17), la spiegazione da mostrare */
    outcome_at?: string | null; outcome_by?: "ente" | "utente" | null; outcome_note?: string | null;
    /** tempi dall'interlocuzione: intervento dell'ente, risoluzione dichiarata dall'ente, conferma dell'utente */
    intervention_at?: string | null; intervention_minutes?: number | null; entity_resolution_minutes?: number | null; user_confirmation_minutes?: number | null };
  /** una scheda per ente valutato (D11): prima l'ente filtrato, poi l'ente principale, poi gli altri. I post
   *  degli enti ne hanno una sola, sull'ente autore. Facoltativa per le risposte dei server precedenti. */
  evaluations?: ReptechEvaluation[];
}
/** Valutazione di un contenuto per un ente nominato (coppia contenuto-ente). */
export interface ReptechEvaluation {
  entity_key: string | null; entity_name: string | null; kind: string | null; is_primary: boolean;
  sentiment_class: SentimentClass | null; sentiment_score: number | null; topic_primary: string | null;
  tone: string | null; is_interlocution: boolean | null; interlocution: ReptechMention["interlocution"];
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
  status: "idle" | "running" | "done" | "error"; stage?: string; total?: number; done?: number;
  failed?: number; classified?: number; excluded?: Record<string, number> | null; kind?: string; model_id?: number | null;
  warning?: string | null; error?: string | null;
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
    const detail = await r.json().catch(() => ({}));
    throw new Error(typeof detail.detail === "string" ? detail.detail : `${path} failed: ${r.status}`);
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
  /** Perimetro dell'anno (Dizionario Enti in vigore al 31/12): enti dei tre anni che non ne fanno parte. */
  perimeter?: { effective_from: string | null; entities: number; not_in_perimeter: string[] };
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

// --- Parametri del motore RepTech (finestre di tempo decise dal Supervisore) ---

/** Motivo per cui i dati vanno ricalcolati («Ricalcola»). */
/** Motivo per cui i dati sono da ricalcolare; `label` arriva già pronta dal server (per «valutazioni» con il
 *  numero, es. «3 valutazioni per ente da fare»). */
export interface PendingRecalcReason { id: "regole" | "parametri" | "elenco" | "valutazioni"; label: string }
export type EngineParamKey = "response_window_days" | "reiteration_window_days" | "resolution_window_days";
/** Le tre finestre (interi) più i valori del «tipo di account» dichiarato dalla fonte che significano «non privato». */
export type EngineParamValues = Record<EngineParamKey, number> & { non_private_author_types: string[] };
export interface EngineParams {
  params: EngineParamValues; defaults: EngineParamValues;
  limits: Record<EngineParamKey, { min: number; max: number }> & { non_private_author_types: { type: "list"; max_items: number; max_length: number } };
  /** Valori con cui i dati sono stati calcolati l'ultima volta. `pending_recalc`: i dati vanno ricalcolati
   *  (regole del motore aggiornate, parametri modificati, elenco degli account non privati modificato). */
  applied: EngineParamValues; pending_recalc: boolean; pending_reasons: PendingRecalcReason[];
  updated_by: string | null; updated_at: string | null; editable: boolean;
}
export const getEngineParams = async (pid: number) =>
  jsonOrError<EngineParams>(await apiFetch(`/projects/${pid}/reptech/params`), "parametri del motore");
export const saveEngineParams = async (pid: number, values: Partial<EngineParamValues>) =>
  jsonOrError<EngineParams>(await apiFetch(`/projects/${pid}/reptech/params`, {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(values) }), "parametri del motore");

// --- Account non privati del progetto (testate, aziende, istituzioni…): gestiti dal Supervisore ---

export type NonPrivateCategory = "testata" | "azienda" | "istituzione" | "associazione" | "altro";
export interface NonPrivateAccount {
  id: number; channel: string; handle: string; category: NonPrivateCategory; category_label: string;
  note: string | null; created_by: string | null; created_at: string | null;
}
export interface NonPrivateAccounts {
  items: NonPrivateAccount[]; categories: { id: NonPrivateCategory; label: string }[]; editable: boolean;
  pending_recalc: boolean; pending_reasons: PendingRecalcReason[];
}
/** Esito del caricamento da CSV: righe aggiunte, doppioni ignorati, righe non valide con il motivo. */
export interface NonPrivateImport extends NonPrivateAccounts {
  added: number; duplicates: number; invalid: { line: number; error: string }[];
}
export const getNonPrivateAccounts = async (pid: number) =>
  jsonOrError<NonPrivateAccounts>(await apiFetch(`/projects/${pid}/reptech/non-private-accounts`), "account non privati");
export const addNonPrivateAccount = async (pid: number, body: { channel: string; handle: string; category: string; note?: string }) =>
  jsonOrError<NonPrivateAccount>(await apiFetch(`/projects/${pid}/reptech/non-private-accounts`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }), "account non privati");
export async function removeNonPrivateAccount(pid: number, id: number): Promise<void> {
  const r = await apiFetch(`/projects/${pid}/reptech/non-private-accounts/${id}`, { method: "DELETE" });
  if (!r.ok) {
    const detail = await r.json().catch(() => ({}));
    throw new Error(typeof detail.detail === "string" ? detail.detail : `account non privati: ${r.status}`);
  }
}
export async function importNonPrivateAccounts(pid: number, file: File): Promise<NonPrivateImport> {
  const f = new FormData();
  f.append("file", file);
  return jsonOrError<NonPrivateImport>(
    await apiFetch(`/projects/${pid}/reptech/non-private-accounts/import`, { method: "POST", body: f }), "account non privati");
}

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

// --- Classificazione testi (prova RDI) ----------------------------------------------------------
export type RdiFieldType = "text" | "number" | "select" | "bool" | "model";
export interface RdiField {
  key: string; group: string; type: RdiFieldType; label: string; description: string;
  default: string | number | boolean; options?: { value: string; label: string }[]; min?: number; max?: number;
}
export type RdiValues = Record<string, string | number | boolean>;
export interface RdiSettingsResponse { schema: RdiField[]; values: RdiValues; defaults: RdiValues; models: AiModel[] }
export interface RdiStatus {
  worker: { online: boolean; seen_at: string | null; age_seconds?: number;
    info: { env?: Record<string, string | null>; embedding_in_cache?: Record<string, boolean> } | null };
  inline: boolean; queue: { queued: number; running: number };
  llm: { model: string | null; key_configured: boolean }; embedding_model: string | null;
}
export interface RdiLlmTest { ok: boolean; model?: string; reply?: string; latency_ms?: number; error?: string }
export interface RdiTablePreview {
  name: string; formato: string; separatore: string | null; codifica: string | null; intestazione: string[];
  colonne: Record<string, string | null>; righe: number; avvisi: string[]; avvisi_totali: number;
  esempi: { id: string; testo: string; sentiment: string | null; topic: string[] | null }[];
  /** Tutte le righe lette (testo fino a 2000 caratteri); nel test, con il golden, anche le etichette attese. */
  righe_tutte?: RdiDataRow[];
  sentiment?: Record<string, number>; topic_piu_frequenti?: [string, number][]; senza_topic?: number;
}
export interface RdiDataRow {
  id: string; testo: string; sentiment: string | null; topic: string[] | null;
  sentiment_atteso?: string | null; topic_atteso?: string[] | null;
}
export interface RdiPreview {
  ok: boolean; errors: string[];
  /** Golden letto insieme al test (solo prove interne). */
  golden?: null | { name: string; righe: number; senza_test: number; test_senza_golden: number };
  taxonomy: null | { name: string; topic: number; macro_topic: number; specificazioni: number; con_propagazione: number;
    profondita_max: number; avvisi: string[]; nodi: { nome: string; padre: string | null; propagazione: boolean }[] };
  train: RdiTablePreview | null; test: RdiTablePreview | null;
}
export type RdiRunStatus = "queued" | "running" | "cancel_requested" | "done" | "failed" | "cancelled";
export interface RdiTopicScore { topic: string; supporto: number; trovati: number; mancati: number; in_piu: number; f1: number }
export interface RdiSummary {
  ok: boolean; secondi: number;
  sentiment: { motore?: string; punti_cv?: number; errore?: string; stima_prudente?: { punti: number } | null;
    dettaglio?: { n: number; confusione: Record<string, Record<string, number>>;
      per_classe: Record<string, { precision: number; recall: number; f1: number; supporto: number }> } | null };
  topic_analysis: { motore?: string; punti_cv?: number; test_senza_topic?: number; topic_medi_test?: number; errore?: string;
    stima_prudente?: { punti: number } | null; dettaglio?: { n: number; per_topic: RdiTopicScore[] } | null };
  topic_modeling: { metodo?: string; numero_topic?: number; outlier?: number; qualita?: Record<string, number>;
    punti_stimati?: number; errore?: string;
    scelta?: { criterio?: string; testo?: string } | null;
    stabilita?: { nota?: string; prove?: { seed: number; topic: number; outlier: number; punti: number; ari: number | null }[] } | null };
  validazione: { file: string; ok: boolean; errori: string[] }[];
  dati: { train?: number; test?: number }; tassonomia: Record<string, number>;
  /** Solo se il giro aveva un golden (prove interne / prova generale). */
  golden?: RdiGoldenScore;
  /** Casi incerti segnati per la revisione, per task (giri con revisione). */
  revisione?: Partial<Record<RdiTask, number>>;
}
export interface RdiGoldenScore {
  sentiment_punti?: number; topic_punti?: number; topic_punti_ur_letterale?: number; post_confrontati?: number;
  sentiment?: Record<string, number>; topic?: Record<string, number>; errore?: string;
}
export interface RdiRun {
  id: number; label: string | null; status: RdiRunStatus; created_at: string | null; started_at: string | null;
  finished_at: string | null; requested_by: string | null;
  files: { train: string; test: string; taxonomy: string; golden?: string | null }; has_golden?: boolean;
  stage: string | null; frac: number; error: string | null; summary: RdiSummary | null;
  engines: Record<string, string | null>; config?: RdiValues; log?: string[];
  /** Solo nel dettaglio: avanzamento dal vivo (casi incerti trovati finora, chiamate LLM). */
  live?: { incerti: Partial<Record<RdiTask, number>>; llm: RdiLlmStats | null };
  profile?: string | null; real_data?: boolean;
}
export type RdiTask = "sentiment" | "topic" | "topic_modeling";
export type RdiVersion = "corrected" | "model";
/** Valore di una decisione: etichetta di sentiment, lista di topic o id del topic modeling (-1 = outlier). */
export type RdiValue = string | string[] | number;
export interface RdiLlmStats { chiamate: number; errori: number; secondi_medi: number | null }
export interface RdiSimilar { text: string; label: string | string[]; similarity: number }
export interface RdiSentimentEvidence {
  probabilities: Record<string, number>; margin: number | null;
  local: { label: string; probability: number | null } | null; llm: { label: string } | null;
  rationale: string | null; similar: RdiSimilar[];
}
/** Topic candidato: probabilità del modello locale, soglia, in bilico = vicino alla soglia. */
export interface RdiTopicCandidate { topic: string; probability: number | null; threshold: number | null; in_bilico?: boolean }
export interface RdiTopicEvidence {
  candidates: RdiTopicCandidate[];
  /** Topic scelto più vicino alla soglia e topic escluso più vicino alla soglia (null se assenti). */
  decisions?: { selected: RdiTopicCandidate | null; excluded: RdiTopicCandidate | null };
  llm_topics: string[] | null; inherited: string[]; rationale: string | null; similar: RdiSimilar[];
}
export interface RdiTmRef { id: number; name: string; keywords: string[]; similarity: number | null }
export interface RdiTmEvidence { topic: RdiTmRef; nearest: RdiTmRef[]; representatives: { post_id: string; text: string }[] }
export interface RdiDecision { value: RdiValue; confirmed_model: boolean; note: string | null; decided_by: string | null; created_at: string | null }
export interface RdiCase {
  index: number; post_id: string; text: string; model: RdiValue; uncertainty: number; disagreement: boolean;
  reasons: string[]; evidence: RdiSentimentEvidence | RdiTopicEvidence | RdiTmEvidence; decision: RdiDecision | null;
  /** false = i due motori concordano: caso consultabile ma non da rivedere per primo. */
  priority?: boolean;
  /** Email di chi deve rivederlo, dopo «Dividi i casi». */
  assignee?: string | null;
}
export interface RdiTaskCounts { cases: number; reviewed: number; corrected: number }
export type RdiCounts = Record<RdiTask, RdiTaskCounts>;
export interface RdiOption { value: string | number; label: string; parent?: string | null; propagate?: boolean }
export interface RdiPerson { email: string; name: string }
export interface RdiReview {
  task: RdiTask; label: string; available: boolean; message: string | null; criterion: string; found: number;
  /** Casi per motivo, contati prima del limite di casi mostrati. */
  by_reason?: Record<string, number> | null;
  cases: RdiCase[]; options: RdiOption[]; counts: RdiCounts;
  priority?: Record<RdiTask, { cases: number; reviewed: number }>;
  /** Chi sta guardando, chi può rivedere e fra chi sono divisi i casi (email). */
  me?: string | null; people?: RdiPerson[]; assigned_to?: string[];
  rationale: { status: string; requested?: number; received?: number } | null;
}
export interface RdiCorrectionRow {
  task: RdiTask; task_label: string; post_id: string; text: string; model: RdiValue; value: RdiValue;
  model_label: string; value_label: string; note: string | null; decided_by: string | null; created_at: string | null;
}
export interface RdiCheck { file: string; ok: boolean; errori: string[]; avvisi?: string[]; stat?: Record<string, unknown> }
export interface RdiDelivery {
  version: RdiVersion; available: boolean; message: string | null; validation: RdiCheck[]; counts: RdiCounts;
  golden: RdiGoldenScore | null; tm_names: Record<string, string>; files: string[];
}
export interface RdiKitFile { name: string; data: string }
export interface RdiKit { variant: string; label: string; files: Partial<Record<"train" | "test" | "taxonomy" | "golden", RdiKitFile>> }
export interface RdiFiles { train: File; test: File; taxonomy: File; golden?: File | null }

function rdiForm(files: RdiFiles, fields: Record<string, string | undefined> = {}): FormData {
  const f = new FormData();
  f.append("train", files.train);
  f.append("test", files.test);
  f.append("taxonomy", files.taxonomy);
  if (files.golden) f.append("golden", files.golden);
  for (const [k, v] of Object.entries(fields)) if (v) f.append(k, v);
  return f;
}
const rdiJson = { method: "POST", headers: { "Content-Type": "application/json" } } as const;

export const getRdiSettings = async () => jsonOrError<RdiSettingsResponse>(await apiFetch("/rdi/settings"), "impostazioni");
export const saveRdiSettings = async (values: RdiValues) =>
  jsonOrError<{ values: RdiValues }>(await apiFetch("/rdi/settings", { ...rdiJson, method: "PUT", body: JSON.stringify({ values }) }), "salvataggio");
export const testRdiLlm = async (values?: RdiValues) =>
  jsonOrError<RdiLlmTest>(await apiFetch("/rdi/llm-test", { ...rdiJson, body: JSON.stringify({ values: values ?? null }) }), "prova LLM");
export const getRdiStatus = async () => jsonOrError<RdiStatus>(await apiFetch("/rdi/status"), "stato");
export type RdiColumns = Record<string, string | null>;
export const previewRdi = async (files: RdiFiles, trainColumns?: RdiColumns, testColumns?: RdiColumns) =>
  jsonOrError<RdiPreview>(await apiFetch("/rdi/preview", { method: "POST", body: rdiForm(files, {
    train_columns: trainColumns ? JSON.stringify(trainColumns) : undefined,
    test_columns: testColumns ? JSON.stringify(testColumns) : undefined }) }), "anteprima");
export const startRdiRun = async (files: RdiFiles, overrides: Record<string, unknown>, label?: string) =>
  jsonOrError<RdiRun>(await apiFetch("/rdi/runs", { method: "POST",
    body: rdiForm(files, { overrides: JSON.stringify(overrides), label }) }), "avvio");
/** Prova generale: kit finti A/B/C generati sul server (con golden), più a scelta Foundry spento. */
export const startRdiRehearsal = async (foundryDown: boolean) =>
  jsonOrError<{ runs: RdiRun[] }>(await apiFetch("/rdi/rehearsal", { ...rdiJson, body: JSON.stringify({ foundry_down: foundryDown }) }), "prova generale");
export const listRdiRuns = async () => jsonOrError<RdiRun[]>(await apiFetch("/rdi/runs"), "giri");
export const getRdiRun = async (id: number) => jsonOrError<RdiRun>(await apiFetch(`/rdi/runs/${id}`), "giro");
export const cancelRdiRun = async (id: number) =>
  jsonOrError<RdiRun>(await apiFetch(`/rdi/runs/${id}/cancel`, { method: "POST" }), "annullamento");
export async function deleteRdiRun(id: number): Promise<void> {
  const r = await apiFetch(`/rdi/runs/${id}`, { method: "DELETE" });
  if (!r.ok) await jsonOrError(r, "eliminazione");
}
export async function downloadRdi(id: number, file?: string, version?: RdiVersion): Promise<{ blob: Blob; name: string }> {
  const p = new URLSearchParams();
  if (file) p.set("file", file);
  if (version) p.set("version", version);
  const q = p.toString() ? `?${p.toString()}` : "";
  const r = await apiFetch(`/rdi/runs/${id}/download${q}`);
  if (!r.ok) await jsonOrError(r, "download");
  const name = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") ?? "")?.[1] ?? file ?? `rdi_giro_${id}.zip`;
  return { blob: await r.blob(), name };
}
export const retryRdiRun = async (id: number) =>
  jsonOrError<RdiRun>(await apiFetch(`/rdi/runs/${id}/retry`, { method: "POST" }), "riprova");
export const getRdiReview = async (id: number, task: RdiTask) =>
  jsonOrError<RdiReview>(await apiFetch(`/rdi/runs/${id}/review?task=${task}`), "revisione");
const reviewUrl = (id: number, task: RdiTask, postId: string) => `/rdi/runs/${id}/review/${task}/${encodeURIComponent(postId)}`;
export const saveRdiDecision = async (id: number, task: RdiTask, postId: string, value: RdiValue, note?: string | null,
  seen?: string | null) =>
  jsonOrError<{ decision: RdiDecision; counts: RdiCounts }>(await apiFetch(reviewUrl(id, task, postId),
    { ...rdiJson, method: "PUT", body: JSON.stringify({ value, note: note?.trim() || null, seen }) }), "decisione");
export async function deleteRdiDecision(id: number, task: RdiTask, postId: string, seen?: string | null): Promise<void> {
  const r = await apiFetch(`${reviewUrl(id, task, postId)}${seen ? `?seen=${encodeURIComponent(seen)}` : ""}`, { method: "DELETE" });
  if (!r.ok) await jsonOrError(r, "ripristino");
}
/** Divide i casi da rivedere dei task indicati, non ancora decisi, fra le persone indicate (lista vuota: annulla). */
export const assignRdiCases = async (id: number, people: string[], tasks: RdiTask[]) =>
  jsonOrError<{ assigned: Record<string, number> }>(await apiFetch(`/rdi/runs/${id}/review-assign`,
    { ...rdiJson, body: JSON.stringify({ people, tasks }) }), "divisione dei casi");
/** Decisioni su più casi in una sola operazione (tutte o nessuna): `save` con il valore di ogni post, `restore` le toglie. */
export interface RdiBulkResult { saved: number; confirmed: number; corrected: number; removed: number; counts: RdiCounts }
export const bulkRdiDecisions = async (id: number, task: RdiTask, action: "save" | "restore",
  items: { post_id: string; value?: RdiValue; seen?: string | null }[], note?: string | null) =>
  jsonOrError<RdiBulkResult>(await apiFetch(`/rdi/runs/${id}/review/${task}/bulk`,
    { ...rdiJson, body: JSON.stringify({ action, items, note: note?.trim() || null }) }), "decisione massiva");
export const listRdiCorrections = async (id: number) =>
  jsonOrError<RdiCorrectionRow[]>(await apiFetch(`/rdi/runs/${id}/corrections`), "registro");
export const getRdiDelivery = async (id: number, version: RdiVersion) =>
  jsonOrError<RdiDelivery>(await apiFetch(`/rdi/runs/${id}/delivery?version=${version}`), "consegna");
export const getRdiKit = async (variant: string) => jsonOrError<RdiKit>(await apiFetch(`/rdi/kit/${variant}`), "kit di prova");
/** Parametri dei dati sintetici: generati sul server con regole fisse, senza modelli linguistici né costi. */
export interface RdiSyntheticParams {
  formato: "A" | "B" | "C"; n_train: number; n_test: number; seed: number;
  negativo: number; positivo: number; neutro: number; fuori_tema: number; ironia: number | null; coerente: boolean;
}
export const generateRdiSynthetic = async (p: RdiSyntheticParams) =>
  jsonOrError<RdiKit>(await apiFetch("/rdi/synthetic", { ...rdiJson, body: JSON.stringify(p) }), "dati sintetici");
/** File di un kit (base64) come `File` del browser, da usare come un file scelto a mano. */
export function kitFile(f: RdiKitFile): File {
  const bin = atob(f.data);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new File([bytes], f.name);
}

// --- Modelli AI (solo amministratori) ------------------------------
export type AiKind = "llm" | "embedding";
export type AiResidency = "eu" | "global";
export interface AiDeployment { name: string; kind: AiKind; residency: AiResidency }
export interface AiProfile {
  name: string; description: string; values: RdiValues; updated_by: string | null; updated_at: string | null;
}
export interface AiConfigResponse {
  deployments: AiDeployment[]; profiles: AiProfile[]; active_profile: string | null; active_modified: boolean;
  current: RdiValues; residency_problems: string[]; kinds: string[]; residency: Record<AiResidency, string>;
}
export interface AiDeploymentTest { ok: boolean; reply?: string; latency_ms?: number; error?: string }

export const getAiConfig = async () => jsonOrError<AiConfigResponse>(await apiFetch("/ai-config"), "configurazione IA");
export const saveAiDeployments = async (deployments: AiDeployment[]) =>
  jsonOrError<{ deployments: AiDeployment[] }>(await apiFetch("/ai-config/deployments", {
    ...rdiJson, method: "PUT", body: JSON.stringify({ deployments }) }), "deployment");
export const testAiDeployment = async (name: string, kind: AiKind) =>
  jsonOrError<AiDeploymentTest>(await apiFetch("/ai-config/deployments/test", {
    ...rdiJson, body: JSON.stringify({ name, kind }) }), "prova deployment");
export const saveAiProfile = async (p: { name: string; values: RdiValues; description?: string; original_name?: string }) =>
  jsonOrError<{ profile: AiProfile }>(await apiFetch("/ai-config/profiles", {
    ...rdiJson, method: "PUT", body: JSON.stringify(p) }), "profilo");
export async function deleteAiProfile(name: string): Promise<void> {
  const r = await apiFetch(`/ai-config/profiles/${encodeURIComponent(name)}`, { method: "DELETE" });
  if (!r.ok) await jsonOrError(r, "eliminazione profilo");
}
export const activateAiProfile = async (name: string) =>
  jsonOrError<{ values: RdiValues; active_profile: string }>(await apiFetch(
    `/ai-config/profiles/${encodeURIComponent(name)}/activate`, { method: "POST" }), "attivazione profilo");


// --- Requisiti di servizio: avvisi di manutenzione, Help Desk, manuali, flussi anagrafica/ruoli, password ---
import type { ImportKind, ImportResult, Notice, NoticeCreated, PasswordStatus } from "@/lib/service";

const svcBody = (method: string, body: unknown): RequestInit =>
  ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const getCurrentNotices = async () => jsonOrError<Notice[]>(await apiFetch("/service/notices/current"), "avvisi");
export const listNotices = async () => jsonOrError<Notice[]>(await apiFetch("/service/notices"), "avvisi");
export const createNotice = async (starts_at: string, ends_at: string, message: string) =>
  jsonOrError<NoticeCreated>(await apiFetch("/service/notices", svcBody("POST", { starts_at, ends_at, message })), "avviso");
export const cancelNotice = async (id: number) =>
  jsonOrError<{ ok: boolean }>(await apiFetch(`/service/notices/${id}`, { method: "DELETE" }), "avviso");

export interface HelpdeskInfo { tollfree: string; international: string; hours: string; languages: string }
export interface SupportRequest {
  reference: string; kind: "assistenza" | "malfunzionamento"; lang: "it" | "en"; subject: string; body: string;
  section: string | null; email: string; created_at: string | null; forwarded: boolean;
}
export const getHelpdesk = async () => jsonOrError<HelpdeskInfo>(await apiFetch("/service/helpdesk"), "help desk");
export const listSupport = async (scope: "mine" | "all" = "mine") =>
  jsonOrError<SupportRequest[]>(await apiFetch(`/service/support?scope=${scope}`), "richieste");
export const createSupport = async (r: Pick<SupportRequest, "kind" | "lang" | "subject" | "body"> & { section?: string }) =>
  jsonOrError<SupportRequest>(await apiFetch("/service/support", svcBody("POST", r)), "richiesta");

export interface DirectoryFormat {
  format: "csv" | "json" | "xml"; delimiter: string; encoding: string; email_field: string; records: string; record: string;
  name_fields?: string[]; role_field?: string; user_codes?: string[]; supervisor_codes?: string[];
}
export interface ServiceConfig {
  helpdesk: HelpdeskInfo & { email: string };
  maintenance: { contacts: string[] };
  directory: { users: DirectoryFormat; roles: DirectoryFormat; max_removal_pct: number };
}
export const getServiceConfig = async () => jsonOrError<ServiceConfig>(await apiFetch("/service/config"), "configurazione");
export const saveServiceConfig = async (patch: unknown) =>
  jsonOrError<ServiceConfig>(await apiFetch("/service/config", svcBody("PUT", patch)), "configurazione");

export type MailSecurity = "starttls" | "ssl" | "none";
/** Posta in uscita dell'organizzazione: la password non torna mai dal server, solo `password_set`. */
export interface MailSettings {
  enabled: boolean; host: string; port: number; security: MailSecurity;
  username: string; from_address: string; from_name: string;
  password_set: boolean; source: "interfaccia" | "ambiente" | "console" | "nessuna"; env_configured: boolean;
}
export interface MailSettingsIn {
  enabled: boolean; host: string; port: number; security: MailSecurity;
  username: string; from_address: string; from_name: string;
  /** vuota o assente = resta quella salvata */
  password?: string; clear_password?: boolean;
}
export const getMailSettings = async () => jsonOrError<MailSettings>(await apiFetch("/service/mail"), "posta in uscita");
export const saveMailSettings = async (body: MailSettingsIn) =>
  jsonOrError<MailSettings>(await apiFetch("/service/mail", svcBody("PUT", body)), "posta in uscita");
export const sendTestMail = async (to: string) =>
  jsonOrError<{ ok: boolean; message: string; source: string }>(
    await apiFetch("/service/mail/test", svcBody("POST", { to })), "e-mail di prova");

export interface Manual { key: string; title: string; filename: string }
export const listManuals = async () => jsonOrError<Manual[]>(await apiFetch("/service/manuals"), "manuali");
export const manualUrl = (key: string) => `${BASE}/service/manuals/${key}.pdf`;

export const listDirectoryImports = async () => jsonOrError<ImportResult[]>(await apiFetch("/service/directory/imports"), "flussi");
export async function uploadDirectoryFile(kind: ImportKind, file: File, dryRun: boolean): Promise<ImportResult> {
  const f = new FormData();
  f.append("file", file);
  return jsonOrError<ImportResult>(await apiFetch(`/service/directory/${kind}?dry_run=${dryRun}`, { method: "POST", body: f }), "file");
}

export const changePassword = async (current_password: string, new_password: string) =>
  jsonOrError<{ ok: boolean; password: PasswordStatus }>(
    await apiFetch("/auth/password-change", svcBody("POST", { current_password, new_password })), "password");
export const samlLoginUrl = (noticeVersion?: string) =>
  `${BASE}/auth/saml/login${noticeVersion ? `?notice_version=${encodeURIComponent(noticeVersion)}` : ""}`;
