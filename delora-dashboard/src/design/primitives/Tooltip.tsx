/**
 * Tooltip (Radix), restyled. Opens on hover and keyboard focus, closes on Esc. Tooltips add
 * information only; anything essential must also be visible.
 *
 *   <Tooltip content="Arrives in M4"><span tabIndex={0}>Temporal</span></Tooltip>
 */
import { Tooltip as R } from "radix-ui";
import type { ReactNode } from "react";

export function TooltipProvider({ children }: { children: ReactNode }) {
  return (
    <R.Provider delayDuration={300} skipDelayDuration={100}>
      {children}
    </R.Provider>
  );
}

export interface TooltipProps {
  content: ReactNode;
  children: ReactNode;
  side?: "top" | "right" | "bottom" | "left";
}

export function Tooltip({ content, children, side = "top" }: TooltipProps) {
  return (
    <R.Root>
      <R.Trigger asChild>{children}</R.Trigger>
      <R.Portal>
        <R.Content
          side={side}
          sideOffset={4}
          collisionPadding={8}
          className="z-50 max-w-80 rounded-sm border border-border bg-surface px-2 py-1 text-sm text-text shadow-popover"
        >
          {content}
        </R.Content>
      </R.Portal>
    </R.Root>
  );
}
