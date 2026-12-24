/**
 * Select (Radix), restyled. Typed options; `label` names it for screen readers (visible or not).
 *
 *   <Select label="Experiment" value={exp} onValueChange={setExp}
 *           options={items.map((e) => ({ value: e.id, label: e.id }))} />
 */
import { Check, ChevronDown } from "lucide-react";
import { Select as R } from "radix-ui";
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

export interface SelectOption {
  value: string;
  label: ReactNode;
  /** A code or a small mark beside the label in the open list; the closed control shows only the label. */
  hint?: ReactNode;
  disabled?: boolean;
}

export interface SelectProps {
  label: string;
  value: string | undefined;
  onValueChange: (value: string) => void;
  options: readonly SelectOption[];
  placeholder?: string;
  showLabel?: boolean;
  className?: string;
  disabled?: boolean;
  mono?: boolean;
  /** Label above a full-width trigger (forms) instead of beside it (toolbars). */
  stacked?: boolean;
  /** Without a border of its own: one part of a control that draws the border (the run control). */
  inset?: boolean;
}

export function Select({
  label,
  value,
  onValueChange,
  options,
  placeholder = "Select…",
  showLabel = false,
  className,
  disabled = false,
  mono = false,
  stacked = false,
  inset = false,
}: SelectProps) {
  return (
    <label
      className={cn(
        stacked ? "flex flex-col gap-1 text-sm" : "inline-flex items-center gap-2 text-sm",
        className,
      )}
    >
      <span className={showLabel ? "text-ink-muted" : "sr-only"}>{label}</span>
      {/* Empty text shows the placeholder; undefined would leave the choice to the control itself. */}
      <R.Root value={value ?? ""} onValueChange={onValueChange} disabled={disabled}>
        <R.Trigger
          aria-label={label}
          className={cn(
            "inline-flex min-w-0 items-center justify-between gap-2 px-2 text-base text-ink",
            "transition-colors hover:bg-surface-sunken data-[placeholder]:text-ink-muted",
            "data-[state=open]:bg-surface-sunken disabled:cursor-not-allowed disabled:text-ink-muted",
            inset
              ? "h-full focus-visible:-outline-offset-2 disabled:bg-transparent"
              : "h-8 rounded-sm border border-ink-subtle bg-surface hover:border-ink-muted disabled:border-border-strong disabled:bg-surface-sunken",
            mono && "font-mono text-sm",
            stacked && "w-full",
          )}
        >
          <span className="truncate">
            <R.Value placeholder={placeholder} />
          </span>
          <R.Icon>
            <ChevronDown aria-hidden className="size-4 text-ink-muted" />
          </R.Icon>
        </R.Trigger>
        <R.Portal>
          <R.Content
            position="popper"
            sideOffset={4}
            className="z-50 max-h-80 min-w-[var(--radix-select-trigger-width)] animate-rise overflow-hidden rounded-md border border-border-strong bg-surface shadow-overlay"
          >
            <R.Viewport className="p-1">
              {options.map((o) => (
                <R.Item
                  key={o.value}
                  value={o.value}
                  disabled={o.disabled === true}
                  className={cn(
                    "relative flex h-8 cursor-default items-center rounded-sm pr-2 pl-7 text-base outline-none select-none",
                    "data-[disabled]:text-ink-subtle data-[highlighted]:bg-surface-sunken data-[state=checked]:font-medium",
                    mono && "font-mono text-sm",
                  )}
                >
                  <R.ItemIndicator className="absolute left-2">
                    <Check aria-hidden className="size-4 text-accent" />
                  </R.ItemIndicator>
                  <R.ItemText>{o.label}</R.ItemText>
                  {o.hint !== undefined && (
                    <span className="ml-auto pl-6 font-mono text-xs font-normal text-ink-muted">
                      {o.hint}
                    </span>
                  )}
                </R.Item>
              ))}
            </R.Viewport>
          </R.Content>
        </R.Portal>
      </R.Root>
    </label>
  );
}
