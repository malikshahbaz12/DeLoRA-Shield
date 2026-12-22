/**
 * Popover (Radix), restyled: the one element allowed the soft popover shadow. Use it for small
 * interactive content (filters, provenance details); use Tooltip for plain text.
 *
 *   <Popover trigger={<Button size="sm">Filters</Button>} label="Filters">…</Popover>
 */
import { Popover as R } from "radix-ui";
import type { ReactNode } from "react";

export interface PopoverProps {
  trigger: ReactNode;
  children: ReactNode;
  label: string;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  align?: "start" | "center" | "end";
}

export function Popover({
  trigger,
  children,
  label,
  open,
  onOpenChange,
  align = "start",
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
          className="z-50 max-w-96 animate-rise rounded-md border border-border-strong bg-surface p-3 text-base shadow-overlay"
        >
          {children}
        </R.Content>
      </R.Portal>
    </R.Root>
  );
}
