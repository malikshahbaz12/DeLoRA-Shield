/**
 * Labelled form controls for the Studio forms (I-30): every control has a visible label, its hint
 * and error are tied to it with aria-describedby, and an error sets aria-invalid.
 */
import { useId, type ReactNode } from "react";
import { Controller, type Control, type FieldPath, type FieldValues } from "react-hook-form";

import { inputClass } from "../../design/primitives/Input";
import { Select } from "../../design/primitives/Select";
import { Switch } from "../../design/primitives/Switch";
import { paramError, type ParamSpec } from "./studioForm";

function Described({
  id,
  hint,
  error,
  children,
}: {
  id: string;
  hint?: ReactNode;
  error?: string | undefined;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1 text-sm">
      {children}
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

function describedBy(id: string, hint: unknown, error: unknown): string | undefined {
  return (
    [error !== undefined ? `${id}-err` : null, hint !== undefined ? `${id}-hint` : null]
      .filter(Boolean)
      .join(" ") || undefined
  );
}

export function NumberField({
  label,
  value,
  onChange,
  error,
  hint,
  min,
  max,
  step,
  allowEmpty = false,
}: {
  label: string;
  value: number | null;
  onChange: (v: number | null) => void;
  error?: string | undefined;
  hint?: ReactNode;
  min?: number | undefined;
  max?: number | undefined;
  step?: number | "any";
  allowEmpty?: boolean;
}) {
  const id = useId();
  return (
    <Described id={id} hint={hint} error={error}>
      <label className="flex flex-col gap-1">
        <span className="text-ink-muted">{label}</span>
        <input
          type="number"
          inputMode="decimal"
          min={min}
          max={max}
          step={step}
          className={inputClass({ invalid: error !== undefined, mono: true })}
          aria-invalid={error !== undefined}
          aria-describedby={describedBy(id, hint, error)}
          value={value === null || Number.isNaN(value) ? "" : value}
          onChange={(e) => {
            const raw = e.target.value;
            onChange(raw === "" ? (allowEmpty ? null : Number.NaN) : e.target.valueAsNumber);
          }}
        />
      </label>
    </Described>
  );
}

export function TextField({
  label,
  value,
  onChange,
  error,
  hint,
  list,
  placeholder,
  mono = true,
  maxLength,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  error?: string | undefined;
  hint?: ReactNode;
  list?: string;
  placeholder?: string;
  mono?: boolean;
  maxLength?: number | undefined;
}) {
  const id = useId();
  return (
    <Described id={id} hint={hint} error={error}>
      <label className="flex flex-col gap-1">
        <span className="text-ink-muted">{label}</span>
        <input
          type="text"
          autoComplete="off"
          spellCheck={false}
          list={list}
          placeholder={placeholder}
          maxLength={maxLength}
          className={inputClass({ invalid: error !== undefined, mono })}
          aria-invalid={error !== undefined}
          aria-describedby={describedBy(id, hint, error)}
          value={value}
          onChange={(e) => {
            onChange(e.target.value);
          }}
        />
      </label>
    </Described>
  );
}

export function ChoiceField({
  label,
  value,
  onChange,
  options,
  hint,
  error,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: readonly { value: string; label: ReactNode; disabled?: boolean }[];
  hint?: ReactNode;
  error?: string | undefined;
}) {
  const id = useId();
  return (
    <Described id={id} hint={hint} error={error}>
      <Select
        label={label}
        showLabel
        stacked
        value={value}
        onValueChange={onChange}
        options={options}
      />
    </Described>
  );
}

/** react-hook-form wiring for a number field. */
export function NumberControl<T extends FieldValues>({
  control,
  name,
  ...rest
}: {
  control: Control<T>;
  name: FieldPath<T>;
  label: string;
  hint?: ReactNode;
  min?: number;
  max?: number;
  step?: number | "any";
  allowEmpty?: boolean;
}) {
  return (
    <Controller
      control={control}
      name={name}
      render={({ field, fieldState }) => (
        <NumberField
          {...rest}
          value={field.value}
          onChange={field.onChange}
          error={fieldState.error?.message}
        />
      )}
    />
  );
}

/** One input per attack parameter, from its JSON schema (capabilities). */
export function AttackParamFields({
  specs,
  values,
  onChange,
  errors,
}: {
  specs: readonly ParamSpec[];
  values: Record<string, unknown>;
  onChange: (next: Record<string, unknown>) => void;
  errors?: Record<string, { message?: string | undefined } | undefined> | undefined;
}) {
  if (specs.length === 0) return null;
  const set = (name: string, v: unknown) => {
    onChange({ ...values, [name]: v });
  };
  return (
    <fieldset className="border-t border-border pt-3">
      <legend className="float-left mb-3 w-full text-xs font-medium text-ink-muted">
        Attack parameters
      </legend>
      <div className="clear-both grid grid-cols-1 gap-x-3 gap-y-4 sm:grid-cols-2">
        {specs.map((s) => {
          const v = values[s.name];
          const error = errors?.[s.name]?.message ?? undefined;
          const live = error ?? (v === undefined ? undefined : (paramError(s, v) ?? undefined));
          if (s.kind === "enum") {
            return (
              <ChoiceField
                key={s.name}
                label={s.label}
                hint={s.description}
                value={typeof v === "string" ? v : String(s.default)}
                onChange={(x) => {
                  set(s.name, x);
                }}
                options={s.options.map((o) => ({ value: o, label: o }))}
                error={live}
              />
            );
          }
          if (s.kind === "boolean") {
            return (
              <Switch
                key={s.name}
                label={s.label}
                description={s.description}
                checked={v === true}
                onCheckedChange={(x) => {
                  set(s.name, x);
                }}
              />
            );
          }
          if (s.kind === "string") {
            return (
              <TextField
                key={s.name}
                label={s.label}
                hint={s.description}
                maxLength={s.maxLength ?? undefined}
                value={typeof v === "string" ? v : ""}
                onChange={(x) => {
                  set(s.name, x);
                }}
                error={live}
              />
            );
          }
          const bounds = [
            s.min !== null ? `${s.exclusiveMin ? ">" : "≥"} ${String(s.min)}` : null,
            s.max !== null ? `≤ ${String(s.max)}` : null,
          ]
            .filter(Boolean)
            .join(", ");
          return (
            <NumberField
              key={s.name}
              label={s.label}
              hint={[
                s.description,
                bounds === "" ? null : `(${bounds})`,
                s.optional ? "Leave blank for the default." : null,
              ]
                .filter(Boolean)
                .join(" ")}
              value={
                typeof v === "number"
                  ? v
                  : v === undefined || v === null || v === ""
                    ? null
                    : Number(v)
              }
              onChange={(x) => {
                set(s.name, x ?? "");
              }}
              step={s.kind === "integer" ? 1 : "any"}
              {...(s.min !== null && !s.exclusiveMin ? { min: s.min } : {})}
              {...(s.max !== null ? { max: s.max } : {})}
              error={live}
            />
          );
        })}
      </div>
    </fieldset>
  );
}
