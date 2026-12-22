/**
 * Drawer: a 480 px panel from the right (Radix Dialog underneath), with a focus trap; Esc or the
 * close button dismiss it and focus returns to the trigger. Used for ClientDrawer.
 *
 *   <Drawer open={id !== null} onOpenChange={(o) => !o && close()} title={id}>…</Drawer>
 */
import { X } from "lucide-react";
import { Dialog as R } from "radix-ui";
import type { ReactNode } from "react";

import { IconButton } from "./IconButton";

export interface DrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
}

export function Drawer({ open, onOpenChange, title, description, actions, children }: DrawerProps) {
  return (
    <R.Root open={open} onOpenChange={onOpenChange}>
      <R.Portal>
        <R.Overlay className="fixed inset-0 z-40 animate-fade bg-ink/20" />
        <R.Content className="fixed top-0 right-0 z-50 flex h-full w-[min(480px,100vw)] animate-slide flex-col border-l border-border-strong bg-surface shadow-overlay">
          <div className="flex items-start justify-between gap-4 border-b border-border px-4 py-3">
            <div className="min-w-0">
              <R.Title className="truncate text-md font-semibold">{title}</R.Title>
              {description !== undefined ? (
                <R.Description className="text-sm text-ink-muted">{description}</R.Description>
              ) : (
                <R.Description className="sr-only">Details</R.Description>
              )}
            </div>
            <div className="flex items-center gap-1">
              {actions}
              <R.Close asChild>
                <IconButton label="Close" icon={X} size="sm" />
              </R.Close>
            </div>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto p-4">{children}</div>
        </R.Content>
      </R.Portal>
    </R.Root>
  );
}
