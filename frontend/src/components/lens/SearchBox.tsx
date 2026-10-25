import { Input } from "@/components/ui/input";

/** Usage: <SearchBox value={q} onChange={setQ} placeholder="Cerca…" ariaLabel="Cerca nella tabella" /> */
export function SearchBox({ value, onChange, placeholder = "Cerca…", ariaLabel }: {
  value: string; onChange: (v: string) => void; placeholder?: string; ariaLabel: string;
}) {
  return (
    <Input type="search" className="h-8 min-w-[160px] flex-1 text-[12.5px]" value={value} placeholder={placeholder}
      aria-label={ariaLabel} onChange={(e) => onChange(e.target.value)} />
  );
}
