import { afterEach, expect, test, vi } from "vitest";
import { createProject, previewIngest } from "./api";
import type { Project, IngestPreview } from "./api";

afterEach(() => vi.restoreAllMocks());

test("createProject posts name and returns the project", async () => {
  const fake: Project = { id: 1, name: "Brand X", description: null, created_at: "2026-06-21T00:00:00Z" };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 201, headers: { "Content-Type": "application/json" } }),
  );
  const result = await createProject("Brand X");
  expect(result.name).toBe("Brand X");
  expect(spy).toHaveBeenCalledWith("/api/projects", expect.objectContaining({ method: "POST" }));
});

test("previewIngest posts files and returns a preview", async () => {
  const fake: IngestPreview = { upload_id: "u1", files: [] };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const file = new File(["Author,Message\n@joe,hi"], "e.csv", { type: "text/csv" });
  const result = await previewIngest(7, [file]);
  expect(result.upload_id).toBe("u1");
  expect(spy).toHaveBeenCalledWith("/api/projects/7/ingest/preview", expect.objectContaining({ method: "POST" }));
});
