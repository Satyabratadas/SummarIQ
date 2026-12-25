import { Tooltip as TooltipPrimitive } from "radix-ui";
import type { ReactElement } from "react";

export const TooltipProvider = TooltipPrimitive.Provider;

/** From shadcn/ui, as one component. The button inside still needs its own label. */
export function Tooltip({ text, side = "bottom", children }: { text: string; side?: "left" | "right" | "bottom"; children: ReactElement }) {
  return (
    <TooltipPrimitive.Root>
      <TooltipPrimitive.Trigger asChild>{children}</TooltipPrimitive.Trigger>
      <TooltipPrimitive.Portal>
        <TooltipPrimitive.Content
          side={side}
          sideOffset={6}
          className="z-50 rounded-lg bg-foreground px-2.5 py-1.5 text-xs text-background"
        >
          {text}
        </TooltipPrimitive.Content>
      </TooltipPrimitive.Portal>
    </TooltipPrimitive.Root>
  );
}
