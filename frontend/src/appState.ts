export function nextProjectIdAfterRefresh(
  current: number | null,
  projects: Array<{ id: number }>,
): number | null {
  if (current != null && projects.some((p) => p.id === current)) return current;
  return projects[0]?.id ?? null;
}
