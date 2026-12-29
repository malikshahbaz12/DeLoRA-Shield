/**
 * Toaster (I-26): bottom-right stack of at most 3 toasts (lib/toast.ts), newest at the bottom.
 * Each auto-dismisses after 5 s; the timer pauses while the pointer moves onto the stack or the
 * stack holds focus. A pointer that only rests where a toast comes up does not pause it: the toast
 * would cover what the reader was about to press for good. The stack never lies over the control that
 * has the focus: it moves above it. The region is a polite live region, so screen readers announce a
 * toast without interrupting.
 */
import { CircleAlert, CircleCheck, Info, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { cn } from "../../lib/cn";
import { dismissToast, TOAST_MS, useToasts, type Toast } from "../../lib/toast";
import { useClearOfFocus } from "./useClearOfFocus";

const ICON = { info: Info, success: CircleCheck, error: CircleAlert } as const;

function ToastItem({ toast, paused }: { toast: Toast; paused: boolean }) {
  const remaining = useRef(TOAST_MS);
  useEffect(() => {
    if (paused) return;
    const started = Date.now();
    const timer = window.setTimeout(() => {
      dismissToast(toast.id);
    }, remaining.current);
    return () => {
      window.clearTimeout(timer);
      remaining.current -= Date.now() - started;
    };
  }, [paused, toast.id]);
  const Icon = ICON[toast.tone];
  return (
    <li
      data-testid="toast"
      className="flex w-80 animate-rise items-start gap-3 rounded-md border border-border-strong bg-surface p-3 text-base shadow-overlay"
    >
      <Icon
        aria-hidden
        className={cn(
          "mt-0.5 size-4 shrink-0",
          toast.tone === "error"
            ? "text-block"
            : toast.tone === "success"
              ? "text-allow"
              : "text-ink-muted",
        )}
      />
      <p className="min-w-0 flex-1 text-ink">{toast.message}</p>
      {toast.action && (
        <button
          type="button"
          onClick={() => {
            toast.action?.onClick();
            dismissToast(toast.id);
          }}
          className="-my-0.5 min-h-6 min-w-6 shrink-0 text-sm font-medium text-accent hover:text-accent-hover"
        >
          {toast.action.label}
        </button>
      )}
      <button
        type="button"
        aria-label="Dismiss notification"
        onClick={() => {
          dismissToast(toast.id);
        }}
        className="-m-1 inline-flex size-6 shrink-0 items-center justify-center rounded-sm text-ink-muted hover:bg-surface-sunken hover:text-ink"
      >
        <X aria-hidden className="size-4" />
      </button>
    </li>
  );
}

export function Toaster() {
  const toasts = useToasts();
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const stack = useRef<HTMLDivElement>(null);
  const bottom = useClearOfFocus(stack, toasts);
  // A toast that is dismissed takes its button with it, and no browser says "blur" or "leave" then.
  if (hovered && toasts.length === 0) setHovered(false);
  useEffect(() => {
    if (!stack.current?.contains(document.activeElement)) setFocused(false);
  }, [toasts]);
  return (
    <section
      aria-label="Notifications"
      className="pointer-events-none fixed right-4 z-[60]"
      style={{ bottom }}
    >
      {/* eslint-disable-next-line jsx-a11y/no-noninteractive-element-interactions -- hover/focus only pause the auto-dismiss timer */}
      <div
        ref={stack}
        role="status"
        aria-live="polite"
        className="pointer-events-auto"
        onMouseMove={() => {
          setHovered(true);
        }}
        onMouseLeave={() => {
          setHovered(false);
        }}
        onFocus={() => {
          setFocused(true);
        }}
        onBlur={() => {
          setFocused(false);
        }}
      >
        <ul className="flex flex-col gap-2">
          {toasts.map((t) => (
            <ToastItem key={t.id} toast={t} paused={hovered || focused} />
          ))}
        </ul>
      </div>
    </section>
  );
}
