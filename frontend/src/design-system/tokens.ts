/** Token del design system RepTech: classi Tailwind riusabili, così pagine diverse hanno la stessa
 *  gerarchia tipografica, gli stessi spazi e le stesse ombre. I colori restano quelli del tema
 *  (variabili HSL in index.css: superfici bianche, viola `--primary`). */

/** Sei livelli tipografici: dal titolo di pagina all'etichetta di colonna. */
export const typography = {
  heading: "text-xl font-semibold tracking-tight text-foreground",
  subheading: "text-sm font-semibold text-foreground",
  body: "text-sm text-foreground",
  muted: "text-sm text-muted-foreground",
  caption: "text-xs text-muted-foreground",
  label: "text-[11px] font-semibold uppercase tracking-wide text-muted-foreground",
} as const;

export const spacing = {
  /** margini interni della fascia di intestazione e delle pagine */
  pageGutter: "px-6 py-5",
  /** distanza verticale fra blocchi (card) di una pagina */
  sectionGap: "space-y-6",
  /** distanza fra controlli affiancati (pulsanti, filtri) */
  controlGap: "gap-2",
  /** contenuto delle card (densità compatta) */
  cardPadding: "px-5 py-4",
} as const;

export const shadow = {
  card: "shadow-[var(--shadow-card)]",
  pop: "shadow-[var(--shadow-pop)]",
} as const;

export const zIndex = {
  dropdown: "z-40",
  dialog: "z-50",
  tooltip: "z-[60]",
} as const;

/** Controlli nativi (input/select) con lo stesso aspetto degli input shadcn, in densità compatta. */
export const control = {
  base: "h-8 w-full rounded-md border border-input bg-background px-2 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50",
} as const;

export type TypographyToken = keyof typeof typography;
export type SpacingToken = keyof typeof spacing;
