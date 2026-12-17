/**
 * Switch (Radix), restyled. The visible label is part of the control, so clicking the text
 * toggles it too.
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
          "relative mt-0.5 inline-flex h-4 w-7 shrink-0 items-center rounded-full border border-border",
          "bg-surface-sunken data-[state=checked]:border-accent data-[state=checked]:bg-accent disabled:opacity-50",
        )}
      >
        <R.Thumb className="block size-3 translate-x-0.5 rounded-full bg-ink data-[state=checked]:translate-x-3.5 data-[state=checked]:bg-surface" />
      </R.Root>
      <span className="text-base">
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
