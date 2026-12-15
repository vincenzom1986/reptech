import type { ReactNode } from "react";
import { Tooltip as UiTooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";

/** Suggerimento al passaggio del mouse e al focus da tastiera. `children` deve essere focalizzabile. */
export function Tooltip({ content, children }: { content: ReactNode; children: ReactNode }) {
  return (
    <TooltipProvider delayDuration={150}>
      <UiTooltip>
        <TooltipTrigger asChild>{children}</TooltipTrigger>
        <TooltipContent className="max-w-xs">{content}</TooltipContent>
      </UiTooltip>
    </TooltipProvider>
  );
}
