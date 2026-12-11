/**
 * Icon-only button. `label` is required and becomes aria-label and the tooltip text, so an icon
 * button is never unnamed.
 *
 *   <IconButton label="Next round" icon={ChevronRight} onClick={next} />
 */
import type { LucideIcon } from "lucide-react";
import { forwardRef, type ButtonHTMLAttributes } from "react";

import { cn } from "../../lib/cn";
import { buttonClass, type ButtonSize, type ButtonVariant } from "./Button";

export interface IconButtonProps extends Omit<
  ButtonHTMLAttributes<HTMLButtonElement>,
  "aria-label" | "children"
> {
  label: string;
  icon: LucideIcon;
  variant?: ButtonVariant;
  size?: ButtonSize;
}

export const IconButton = forwardRef<HTMLButtonElement, IconButtonProps>(function IconButton(
  { label, icon: Icon, variant = "ghost", size = "md", className, type, title, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type ?? "button"}
      aria-label={label}
      title={title ?? label}
      className={cn(buttonClass(variant, size), size === "sm" ? "w-7 px-0" : "w-8 px-0", className)}
      {...rest}
    >
      <Icon aria-hidden className="size-4" />
    </button>
  );
});
