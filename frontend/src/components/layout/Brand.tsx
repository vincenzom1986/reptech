import { splitBrand, useBranding } from "@/lib/branding";

export function Brand() {
  const b = useBranding();
  const [head, tail] = splitBrand(b.name);
  return (
    <div className="flex items-center gap-2.5 px-1">
      <div className="grid h-8 w-8 place-items-center rounded-lg bg-primary text-primary-foreground shadow-[0_1px_2px_hsl(var(--foreground)/0.07)]">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden>
          <path d="M4 14c3-1 5-4 8-9 1 4 3 6 8 7-4 1-6 3-8 8-1-4-4-6-8-6Z" fill="currentColor" />
        </svg>
      </div>
      <div className="leading-tight">
        <div className="font-display text-sm font-bold tracking-tight">{head}{tail && <span className="text-primary">{tail}</span>}</div>
        {b.tagline && <div className="text-[10px] text-muted-foreground">{b.tagline}</div>}
      </div>
    </div>
  );
}
