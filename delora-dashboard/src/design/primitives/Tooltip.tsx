/**
 * Tooltip (Radix), restyled: white text on ink, so an explanation never looks like a surface with
 * data on it (chart readouts and popovers stay white). Opens on hover and keyboard focus, closes on
 * Esc. Tooltips add information only; anything essential must also be visible.
 *
 *   <Tooltip content="Arrives in M5"><span tabIndex={0}>Settle</span></Tooltip>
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
          sideOffset={6}
          collisionPadding={8}
          className="z-50 max-w-80 animate-fade rounded-sm bg-ink px-2.5 py-1.5 text-sm text-surface"
        >
          {content}
        </R.Content>
      </R.Portal>
    </R.Root>
  );
}
