/**
 * Text input look, shared by every form and filter: 32 px high, a border with at least 3:1
 * contrast (WCAG 1.4.11), red when invalid, flat when disabled. `mono` for ids, hashes and numbers.
 *
 *   <Input aria-label="Client id" value={q} onChange={…} widthClass="w-48" />
 *   <input className={inputClass({ invalid: true, mono: true })} />
 */
import { forwardRef, type InputHTMLAttributes } from "react";

import { cn } from "../../lib/cn";

export function inputClass({
  invalid = false,
  mono = false,
  widthClass = "w-full",
}: { invalid?: boolean; mono?: boolean; widthClass?: string } = {}): string {
  return cn(
    "h-8 min-w-0 rounded-sm border bg-surface px-2 text-ink transition-colors",
    widthClass,
    mono ? "font-mono text-sm placeholder:text-ink-muted" : "text-base placeholder:text-ink-subtle",
    invalid ? "border-block" : "border-ink-subtle hover:border-ink-muted",
    "disabled:cursor-not-allowed disabled:border-border-strong disabled:bg-surface-sunken disabled:text-ink-muted",
  );
}

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  invalid?: boolean;
  mono?: boolean;
  /** Replaces the full width, e.g. "w-48" in a toolbar. */
  widthClass?: string;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  { invalid = false, mono = false, widthClass = "w-full", className, type = "text", ...rest },
  ref,
) {
  return (
    <input
      ref={ref}
      type={type}
      aria-invalid={invalid || undefined}
      className={cn(inputClass({ invalid, mono, widthClass }), className)}
      {...rest}
    />
  );
});

/** The look of a native checkbox: 16 px, accent when checked. */
export const checkboxClass = "size-4 shrink-0 accent-accent";
