import { Brand } from "@/components/layout/Brand";

// What a visitor sees before signing in: who we are (logo + name), what the app does (h1), for whom (subtitle).
export function AuthIntro({ headline, subtitle }: { headline: string; subtitle: string }) {
  return (
    <header className="space-y-3 text-center">
      <div className="flex justify-center"><Brand /></div>
      <h1 className="font-display text-2xl font-semibold leading-tight tracking-tight text-balance">{headline}</h1>
      {subtitle && <p className="text-sm text-muted-foreground">{subtitle}</p>}
    </header>
  );
}
