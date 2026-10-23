export function weekRange(weekStart: string): { from: string; to: string } {
  const d = new Date(weekStart);
  const end = new Date(d);
  end.setUTCDate(d.getUTCDate() + 6);
  return { from: weekStart, to: end.toISOString().slice(0, 10) };
}
