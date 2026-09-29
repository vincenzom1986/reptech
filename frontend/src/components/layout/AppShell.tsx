import { ReactNode } from "react";

export function AppShell({ sidebar, children }: { sidebar: ReactNode; children: ReactNode }) {
  return (
    <div className="flex h-screen overflow-hidden bg-background text-foreground">
      {/* WCAG 2.4.1: salto dei blocchi ripetuti (barra laterale) per tastiera e screen reader */}
      <a href="#contenuto" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground">
        Vai al contenuto
      </a>
      {sidebar}
      <main id="contenuto" tabIndex={-1} className="flex min-w-0 flex-1 flex-col overflow-hidden outline-none">{children}</main>
    </div>
  );
}
