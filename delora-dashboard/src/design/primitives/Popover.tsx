/**
 * Popover (Radix), restyled: the one element allowed the soft popover shadow. Use it for small
 * interactive content (filters, provenance details); use Tooltip for plain text.
 *
 *   <Popover trigger={<Button size="sm">Filters</Button>} label="Filters">…</Popover>
 *
 * `flush`: the content sets its own width and draws to the edges (the run picker, the status).
 */
import { Popover as R } from "radix-ui";
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

export interface PopoverProps {
  trigger: ReactNode;
  children: ReactNode;
  label: string;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  align?: "start" | "center" | "end";
  flush?: boolean;
}

export function Popover({
  trigger,
  children,
  label,
  open,
  onOpenChange,
  align = "start",
  flush = false,
}: PopoverProps) {
  return (
    <R.Root {...(open !== undefined ? { open } : {})} {...(onOpenChange ? { onOpenChange } : {})}>
      <R.Trigger asChild>{trigger}</R.Trigger>
      <R.Portal>
        <R.Content
          aria-label={label}
          align={align}
          sideOffset={4}
          collisionPadding={8}
          className={cn(
            "z-50 animate-rise rounded-md border border-border-strong bg-surface text-base shadow-overlay",
            flush ? "overflow-hidden" : "max-w-96 p-3",
          )}
        >
          {children}
        </R.Content>
      </R.Portal>
    </R.Root>
  );
}
