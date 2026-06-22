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

export interface IngestResult {
  dataset_id: number;
  rows_total: number;
  rows_ok: number;
  rows_skipped: number;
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

export async function ingestCsv(
  projectId: number,
  file: File,
  mapping: Record<string, string>,
): Promise<IngestResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("mapping", JSON.stringify(mapping));
  const r = await fetch(`${BASE}/projects/${projectId}/ingest/csv`, { method: "POST", body: form });
  if (!r.ok) throw new Error(`ingestCsv failed: ${r.status}`);
  return r.json();
}

export async function listMentions(projectId: number): Promise<Mention[]> {
  const r = await fetch(`${BASE}/projects/${projectId}/mentions`);
  if (!r.ok) throw new Error(`listMentions failed: ${r.status}`);
  return r.json();
}
