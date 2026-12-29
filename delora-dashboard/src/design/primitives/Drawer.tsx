/**
 * Drawer: a 480 px panel from the right (Radix Dialog underneath), with a focus trap; Esc or the
 * close button dismiss it and focus returns to what opened it. Used for ClientDrawer. From the left it
 * has the width of the navigation, which it holds on a narrow window.
 *
 *   <Drawer open={id !== null} onOpenChange={(o) => !o && close()} title={id}>…</Drawer>
 */
import { X } from "lucide-react";
import { Dialog as R } from "radix-ui";
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";
import { IconButton } from "./IconButton";
import { useReturnFocus } from "./useReturnFocus";

export interface DrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
  side?: "left" | "right";
}

export function Drawer({
  open,
  onOpenChange,
  title,
  description,
  actions,
  children,
  side = "right",
}: DrawerProps) {
  const returnFocus = useReturnFocus(open);
  return (
    <R.Root open={open} onOpenChange={onOpenChange}>
      <R.Portal>
        <R.Overlay className="fixed inset-0 z-40 animate-fade bg-ink/20" />
        <R.Content
          onCloseAutoFocus={returnFocus}
          className={cn(
            "fixed top-0 z-50 flex h-full flex-col border-border-strong bg-surface shadow-overlay",
            side === "right"
              ? "right-0 w-[min(480px,100vw)] animate-slide border-l"
              : "left-0 w-64 animate-fade border-r",
          )}
        >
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
          <div className={cn("min-h-0 flex-1 overflow-y-auto", side === "right" && "p-4")}>
            {children}
          </div>
        </R.Content>
      </R.Portal>
    </R.Root>
  );
}
