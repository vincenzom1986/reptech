import { afterEach, expect, test, vi } from "vitest";
import { createProject } from "./api";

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

import type { Project } from "./api";
