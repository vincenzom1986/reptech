const BASE = "/api";

export interface Project {
  id: number;
  name: string;
  description: string | null;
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

export async function listProjects(): Promise<Project[]> {
  const r = await fetch(`${BASE}/projects`);
  if (!r.ok) throw new Error(`listProjects failed: ${r.status}`);
  return r.json();
}

export async function createProject(name: string, description?: string): Promise<Project> {
  const r = await fetch(`${BASE}/projects`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, description: description ?? null }),
  });
  if (!r.ok) throw new Error(`createProject failed: ${r.status}`);
  return r.json();
}

export async function listMentions(projectId: number): Promise<Mention[]> {
  const r = await fetch(`${BASE}/projects/${projectId}/mentions`);
  if (!r.ok) throw new Error(`listMentions failed: ${r.status}`);
  return r.json();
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
  const r = await fetch(`${BASE}/schema/fields`);
  if (!r.ok) throw new Error(`getSchemaFields failed: ${r.status}`);
  return r.json();
}

export async function previewIngest(projectId: number, files: File[]): Promise<IngestPreview> {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  const r = await fetch(`${BASE}/projects/${projectId}/ingest/preview`, { method: "POST", body: form });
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
  const r = await fetch(`${BASE}/projects/${projectId}/ingest/confirm`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ upload_id: uploadId, files }),
  });
  if (!r.ok) throw new Error(`confirmIngest failed: ${r.status}`);
  return r.json();
}
