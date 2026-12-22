/**
 * Switch (Radix), restyled as a slide switch. The visible label is part of the control, so
 * clicking the text toggles it too. On: accent. Off: an outline with at least 3:1 contrast.
 *
 *   <Switch label="Evaluation overlay" checked={on} onCheckedChange={setOn} />
 */
import { Switch as R } from "radix-ui";
import { useId, type ReactNode } from "react";

import { cn } from "../../lib/cn";

export interface SwitchProps {
  label: ReactNode;
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
  disabled?: boolean;
  description?: ReactNode;
}

export function Switch({
  label,
  checked,
  onCheckedChange,
  disabled = false,
  description,
}: SwitchProps) {
  const id = useId();
  return (
    <div className="inline-flex items-start gap-2">
      <R.Root
        id={id}
        checked={checked}
        onCheckedChange={onCheckedChange}
        disabled={disabled}
        aria-describedby={description !== undefined ? `${id}-d` : undefined}
        className={cn(
          "group relative mt-0.5 inline-flex h-4 w-7 shrink-0 items-center rounded-sm border transition-colors",
          "border-ink-subtle bg-surface data-[state=checked]:border-accent data-[state=checked]:bg-accent",
          "disabled:cursor-not-allowed disabled:border-border-strong disabled:bg-surface-sunken",
        )}
      >
        <R.Thumb
          className={cn(
            "block h-2.5 w-3 translate-x-0.5 rounded-[2px] bg-ink-muted transition-transform",
            "data-[state=checked]:translate-x-3 data-[state=checked]:bg-surface",
            "group-disabled:bg-border-strong",
          )}
        />
      </R.Root>
      <span className={cn("text-base", disabled && "text-ink-muted")}>
        <label htmlFor={id}>{label}</label>
        {description !== undefined && (
          <span id={`${id}-d`} className="block text-sm text-ink-muted">
            {description}
          </span>
        )}
      </span>
    </div>
  );
}
