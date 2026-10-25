import { useCallback, useEffect, useState } from "react";

const KEY = "ri.hiddenProjects";

/** ids stored as JSON in this browser; null = nothing stored yet */
export function parseHidden(raw: string | null): number[] | null {
  if (raw === null) return null;
  try {
    const v = JSON.parse(raw);
    return Array.isArray(v) ? v.filter((x) => Number.isInteger(x)) : null;
  } catch {
    return null;
  }
}

/** First run only: with several projects, keep visible just the one called "Brandwatch" and hide the others.
 *  Without such a project (or with a single project) nothing is hidden. */
export function defaultHidden(projects: { id: number; name: string }[]): number[] {
  const keep = projects.find((p) => p.name.trim().toLowerCase() === "brandwatch");
  if (!keep || projects.length < 2) return [];
  return projects.filter((p) => p.id !== keep.id).map((p) => p.id);
}

function read(): number[] | null {
  try { return parseHidden(localStorage.getItem(KEY)); } catch { return null; }
}
function write(ids: number[]) {
  try { localStorage.setItem(KEY, JSON.stringify(ids)); } catch { /* storage blocked: the choice just lasts until reload */ }
}

/** Hide projects from the switcher menu. Nothing is deleted: the data stays, "Mostra nascosti" brings them back. */
export function useHiddenProjects(projects: { id: number; name: string }[]) {
  const [ids, setIds] = useState<number[]>(() => read() ?? []);
  const [showHidden, setShowHidden] = useState(false);
  useEffect(() => {
    if (projects.length > 0 && read() === null) {
      const d = defaultHidden(projects);
      write(d);
      setIds(d);
    }
  }, [projects]);
  const toggle = useCallback((id: number) => {
    setIds((prev) => {
      const next = prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id];
      write(next);
      return next;
    });
  }, []);
  return { hidden: new Set(ids), toggle, showHidden, setShowHidden };
}
