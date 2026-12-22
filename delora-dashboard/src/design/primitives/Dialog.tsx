/**
 * Dialog (Radix), restyled: centred, focus trapped, Esc and the close button dismiss it, focus
 * returns to the trigger. A body taller than the window scrolls.
 *
 *   <Dialog open={open} onOpenChange={setOpen} title="Cancel job?" description="…">…</Dialog>
 */
import { X } from "lucide-react";
import { Dialog as R } from "radix-ui";
import type { ReactNode } from "react";

import { IconButton } from "./IconButton";

export interface DialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: ReactNode;
  children?: ReactNode;
  footer?: ReactNode;
}

export function Dialog({ open, onOpenChange, title, description, children, footer }: DialogProps) {
  return (
    <R.Root open={open} onOpenChange={onOpenChange}>
      <R.Portal>
        <R.Overlay className="fixed inset-0 z-40 animate-fade bg-ink/40" />
        <R.Content className="fixed top-1/2 left-1/2 z-50 flex max-h-[calc(100vh-32px)] w-[min(560px,calc(100vw-32px))] -translate-x-1/2 -translate-y-1/2 animate-rise flex-col rounded-lg border border-border-strong bg-surface shadow-overlay">
          <div className="flex shrink-0 items-start justify-between gap-4 border-b border-border px-4 py-3">
            <div>
              <R.Title className="text-md font-semibold">{title}</R.Title>
              {description !== undefined ? (
                <R.Description className="text-sm text-ink-muted">{description}</R.Description>
              ) : (
                <R.Description className="sr-only">{title}</R.Description>
              )}
            </div>
            <R.Close asChild>
              <IconButton label="Close" icon={X} size="sm" />
            </R.Close>
          </div>
          {/* A tall body scrolls inside the window; the title and footer stay in view. */}
          <div className="min-h-0 overflow-y-auto p-4">{children}</div>
          {footer !== undefined && (
            <div className="flex shrink-0 justify-end gap-2 border-t border-border px-4 py-3">
              {footer}
            </div>
          )}
        </R.Content>
      </R.Portal>
    </R.Root>
  );
}
