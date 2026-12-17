/**
 * Toasts (I-26): a tiny store outside React so any code (mutations, copy buttons, event
 * listeners) can raise one without a provider. The Toaster (components/shell/Toaster.tsx) renders
 * them bottom right: at most 3, newest last, auto-dismissed after 5 s, paused while hovered or
 * focused, announced through a polite live region.
 *
 * Toasts are for passing news: a job finished, an export is ready, a value was copied, a
 * recoverable error (retry is possible). Errors that need action stay inline on the page.
 */
import { useSyncExternalStore } from "react";

export type ToastTone = "info" | "success" | "error";

export interface Toast {
  id: number;
  message: string;
  tone: ToastTone;
  action?: { label: string; onClick: () => void };
}

export const TOAST_LIMIT = 3;
export const TOAST_MS = 5000;

let toasts: readonly Toast[] = [];
let nextId = 1;
const listeners = new Set<() => void>();

function emit(next: readonly Toast[]) {
  toasts = next;
  for (const l of listeners) l();
}

/** Show a toast; returns its id. The oldest is dropped when more than TOAST_LIMIT are shown. */
export function toast(
  message: string,
  options: { tone?: ToastTone; action?: Toast["action"] } = {},
): number {
  const id = nextId++;
  const item: Toast = { id, message, tone: options.tone ?? "info" };
  if (options.action) item.action = options.action;
  emit([...toasts, item].slice(-TOAST_LIMIT));
  return id;
}

export function dismissToast(id: number): void {
  emit(toasts.filter((t) => t.id !== id));
}

export function clearToasts(): void {
  emit([]);
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** The current toasts (outside React; for tests and logs). */
export function toastsSnapshot(): readonly Toast[] {
  return toasts;
}

export function useToasts(): readonly Toast[] {
  return useSyncExternalStore(subscribe, () => toasts);
}
