/**
 * SegmentedControl: one choice out of two to four that change how the same data is shown (chart
 * or table, linear or log, 3D or 2D). One frame, hairlines between the choices, the current one in
 * the selection colours. Each choice is a toggle button, so Tab and Enter work as everywhere.
 *
 *   <SegmentedControl label="View" value={view} onChange={setView}
 *     segments={[{ value: "chart", label: "Chart", name: "Chart view" }, …]} />
 */
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

/** One frame with hairlines between its parts, shared with ButtonGroup. */
export const GROUP_FRAME =
  "inline-flex h-8 shrink-0 divide-x divide-border-strong rounded-sm border border-border-strong bg-surface";
export const GROUP_PART =
  "relative inline-flex items-center gap-1.5 px-2.5 text-sm font-medium whitespace-nowrap transition-colors " +
  "first:rounded-l-[3px] last:rounded-r-[3px] hover:bg-surface-sunken hover:text-ink focus-visible:z-10 " +
  "disabled:cursor-not-allowed disabled:bg-surface-sunken disabled:text-ink-muted";

export interface Segment<V extends string> {
  value: V;
  label: ReactNode;
  /** Accessible name when the visible label is short; it must contain the label's words. */
  name?: string;
  icon?: LucideIcon;
  disabled?: boolean;
  title?: string;
}

export function SegmentedControl<V extends string>({
  label,
  value,
  onChange,
  segments,
  className,
}: {
  label: string;
  value: V;
  onChange: (value: V) => void;
  segments: readonly Segment<V>[];
  className?: string;
}) {
  return (
    <div role="group" aria-label={label} className={cn(GROUP_FRAME, className)}>
      {segments.map((s) => {
        const Icon = s.icon;
        return (
          <button
            key={s.value}
            type="button"
            aria-pressed={s.value === value}
            aria-label={s.name}
            title={s.title}
            disabled={s.disabled === true}
            onClick={() => {
              onChange(s.value);
            }}
            className={cn(
              GROUP_PART,
              "text-ink-muted aria-pressed:bg-accent-weak aria-pressed:text-accent",
            )}
          >
            {Icon && <Icon aria-hidden className="size-4 shrink-0" />}
            {s.label}
          </button>
        );
      })}
    </div>
  );
}
