export function Brand() {
  return (
    <div className="flex items-center gap-2.5 px-1">
      <div className="grid h-8 w-8 place-items-center rounded-lg bg-primary text-primary-foreground shadow-sm">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden>
          <path d="M4 14c3-1 5-4 8-9 1 4 3 6 8 7-4 1-6 3-8 8-1-4-4-6-8-6Z" fill="currentColor" />
        </svg>
      </div>
      <div className="leading-tight">
        <div className="text-sm font-semibold tracking-tight">Research<span className="text-primary">.Insight</span></div>
        <div className="text-[10px] text-muted-foreground">social & web listening</div>
      </div>
    </div>
  );
}
