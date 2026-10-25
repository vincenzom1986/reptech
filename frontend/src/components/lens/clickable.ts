import type { KeyboardEvent } from "react";

/** Props that make a non-button element behave as a button (keyboard + screen reader). */
export function clickableProps(label: string, onActivate: () => void) {
  return {
    role: "button" as const,
    tabIndex: 0,
    "aria-label": label,
    title: label,
    onClick: (e: { stopPropagation: () => void }) => { e.stopPropagation(); onActivate(); },
    onKeyDown: (e: KeyboardEvent) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); onActivate(); }
    },
  };
}

export const CLICK_CLS = "cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
