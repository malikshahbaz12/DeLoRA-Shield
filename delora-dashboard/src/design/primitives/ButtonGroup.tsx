/**
 * ButtonGroup: actions that belong together, joined in one frame like a SegmentedControl. Nothing
 * stays pressed: a choice that stays is a SegmentedControl.
 *
 *   <ButtonGroup label="Camera" actions={[{ key: "top", label: "Top", onClick: lookFromTop }]} />
 */
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";
import { GROUP_FRAME, GROUP_PART } from "./SegmentedControl";

export interface GroupAction {
  key: string;
  label: ReactNode;
  /** Accessible name when the visible label is short; it must contain the label's words. */
  name?: string;
  icon?: LucideIcon;
  disabled?: boolean;
  title?: string;
  onClick: () => void;
}

export function ButtonGroup({
  label,
  actions,
  className,
}: {
  label: string;
  actions: readonly GroupAction[];
  className?: string;
}) {
  return (
    <div role="group" aria-label={label} className={cn(GROUP_FRAME, className)}>
      {actions.map((a) => {
        const Icon = a.icon;
        return (
          <button
            key={a.key}
            type="button"
            aria-label={a.name}
            title={a.title}
            disabled={a.disabled === true}
            onClick={a.onClick}
            className={cn(GROUP_PART, "text-ink active:bg-border")}
          >
            {Icon && <Icon aria-hidden className="size-4 shrink-0" />}
            {a.label}
          </button>
        );
      })}
    </div>
  );
}
