/**
 * Button. Variants: primary (accent fill, one per view), secondary (bordered), ghost (text only),
 * danger (destructive). Sizes sm (32 px) and md (36 px), the only control heights. `loading`
 * disables it and shows a spinner while keeping the label, so screen readers hear the same name.
 *
 * States: hover and pressed change the ground; a toggle that is on (aria-pressed) wears the
 * selection colours; a menu button keeps its ground while its menu is open; a disabled button is
 * flat and grey but its label stays readable (it is never faded with opacity).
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
    "border border-accent bg-accent text-surface hover:border-accent-hover hover:bg-accent-hover " +
    "disabled:border-border disabled:bg-surface-sunken disabled:text-ink-muted",
  secondary:
    "border border-border-strong bg-surface text-ink hover:bg-surface-sunken active:bg-border " +
    "aria-expanded:bg-surface-sunken aria-pressed:border-accent aria-pressed:bg-accent-weak " +
    "aria-pressed:text-accent disabled:border-border disabled:bg-surface-sunken disabled:text-ink-muted",
  ghost:
    "border border-transparent bg-transparent text-ink hover:bg-surface-sunken active:bg-border " +
    "aria-expanded:bg-surface-sunken aria-pressed:bg-accent-weak aria-pressed:text-accent " +
    "disabled:bg-transparent disabled:text-ink-subtle",
  danger:
    "border border-block bg-surface text-block hover:bg-block-bg active:bg-block-bg " +
    "disabled:border-border disabled:bg-surface-sunken disabled:text-ink-muted",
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
    "inline-flex shrink-0 items-center justify-center rounded-sm font-medium whitespace-nowrap no-underline",
    "transition-colors disabled:cursor-not-allowed",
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
