/**
 * A labelled text input for the account forms (I-33): visible label, optional hint, an error tied
 * to the input with aria-describedby and aria-invalid.
 */
import { useId, type InputHTMLAttributes, type ReactNode } from "react";

import { inputClass } from "../studio/fields";

export interface LabeledInputProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  hint?: ReactNode;
  error?: string | undefined;
}

export function LabeledInput({ label, hint, error, ...input }: LabeledInputProps) {
  const id = useId();
  const described = [hint !== undefined && `${id}-hint`, error !== undefined && `${id}-err`]
    .filter(Boolean)
    .join(" ");
  return (
    <div className="flex flex-col gap-1 text-sm">
      <label htmlFor={id} className="font-medium text-ink">
        {label}
      </label>
      <input
        id={id}
        className={inputClass(error !== undefined, false)}
        aria-invalid={error !== undefined}
        {...(described !== "" ? { "aria-describedby": described } : {})}
        {...input}
      />
      {hint !== undefined && (
        <p id={`${id}-hint`} className="text-xs text-ink-muted">
          {hint}
        </p>
      )}
      {error !== undefined && (
        <p id={`${id}-err`} className="text-xs text-block" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
