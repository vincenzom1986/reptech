export function TopList({ title, rows }: { title: string; rows: { label: string; value: string }[] }) {
  return (
    <div className="p-4 border rounded-lg">
      <h3 className="font-semibold mb-2 text-sm">{title}</h3>
      <ul className="space-y-1 text-sm">
        {rows.length === 0 && <li className="text-gray-400">nessun dato</li>}
        {rows.map((r, i) => (
          <li key={i} className="flex justify-between gap-2">
            <span className="truncate">{r.label}</span>
            <span className="text-gray-500 shrink-0">{r.value}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
