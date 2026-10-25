import { splitBrand, useBranding } from "@/lib/branding";

export function Brand() {
  const b = useBranding();
  const [head, tail] = splitBrand(b.name);
  return (
    <div className="flex items-center gap-2.5 px-1">
      <div className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-primary to-[hsl(var(--primary-2))] text-primary-foreground shadow-[0_6px_18px_hsl(var(--primary)/0.35)]">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden>
          <path d="M4 14c3-1 5-4 8-9 1 4 3 6 8 7-4 1-6 3-8 8-1-4-4-6-8-6Z" fill="currentColor" />
        </svg>
      </div>
      <div className="leading-tight">
        <div className="text-[15px] font-bold tracking-tight">{head}{tail && <span className="text-primary">{tail}</span>}</div>
        {b.tagline && <div className="text-[10px] uppercase tracking-[0.06em] text-muted-foreground">{b.tagline}</div>}
      </div>
    </div>
  );
}
