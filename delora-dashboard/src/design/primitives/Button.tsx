/**
 * Button. Variants: primary (accent fill, one per view), secondary (bordered), ghost (text only),
 * danger (destructive). Sizes sm (32 px) and md (36 px), the only control heights. `loading` disables it and shows a spinner
 * while keeping the label, so screen readers hear the same name.
 *
 *   <Button variant="primary" onClick={run} loading={job.isPending}>Run scenario</Button>
 */
import { LoaderCircle } from "lucide-react";
import { forwardRef, type ButtonHTMLAttributes } from "react";

import { cn } from "../../lib/cn";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "sm" | "md";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
}

const VARIANT: Record<ButtonVariant, string> = {
  primary:
    "bg-accent text-surface border border-accent hover:bg-accent-hover hover:border-accent-hover",
  secondary: "bg-surface text-ink border border-border hover:bg-surface-sunken",
  ghost: "bg-transparent text-ink border border-transparent hover:bg-surface-sunken",
  danger: "bg-surface text-block border border-block hover:bg-block-bg",
};

const SIZE: Record<ButtonSize, string> = {
  sm: "h-8 px-3 text-sm gap-2",
  md: "h-9 px-4 text-base gap-2",
};

/** Square icon-only sizes: the same heights, no horizontal padding. */
const ICON_SIZE: Record<ButtonSize, string> = {
  sm: "size-8",
  md: "size-9",
};

export const buttonClass = (
  variant: ButtonVariant = "secondary",
  size: ButtonSize = "md",
  iconOnly = false,
) =>
  cn(
    "inline-flex shrink-0 items-center justify-center rounded-sm font-medium whitespace-nowrap",
    "disabled:cursor-not-allowed disabled:opacity-50",
    VARIANT[variant],
    iconOnly ? ICON_SIZE[size] : SIZE[size],
  );

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  {
    variant = "secondary",
    size = "md",
    loading = false,
    disabled,
    className,
    children,
    type,
    ...rest
  },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type ?? "button"}
      disabled={disabled === true || loading}
      aria-busy={loading || undefined}
      className={cn(buttonClass(variant, size), className)}
      {...rest}
    >
      {loading && <LoaderCircle aria-hidden className="size-4 shrink-0 animate-spin" />}
      {children}
    </button>
  );
});
