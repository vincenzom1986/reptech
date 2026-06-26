export interface Extreme { label: string; value: number }

export function minMax<T>(points: T[], valueKey: keyof T, labelKey: keyof T): { max: Extreme | null; min: Extreme | null } {
  if (points.length === 0) return { max: null, min: null };
  let max = points[0], min = points[0];
  for (const p of points) {
    if ((p[valueKey] as number) > (max[valueKey] as number)) max = p;
    if ((p[valueKey] as number) < (min[valueKey] as number)) min = p;
  }
  return {
    max: { label: String(max[labelKey]), value: Number(max[valueKey]) },
    min: { label: String(min[labelKey]), value: Number(min[valueKey]) },
  };
}
