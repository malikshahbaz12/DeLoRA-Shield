/**
 * Banner: a notice above the content. Tones: info, warning, not-available (a feature arrives in a
 * later milestone), each in a frame; and simulated, which is one quiet line that starts with the
 * dashed tag "Simulated": it is true of the whole page and asks for nothing.
 *
 *   <Banner tone="simulated" title="Simulator run">…</Banner>   -> [Simulated] Simulator run …
 */
import { CircleAlert, Info, Hourglass, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";
import { SimulatedTag } from "./SimulatedTag";

export type BannerTone = "info" | "warning" | "simulated" | "not-available";

const TONES: Record<Exclude<BannerTone, "simulated">, { icon: LucideIcon; cls: string }> = {
  info: { icon: Info, cls: "border-border-strong bg-surface" },
  warning: { icon: CircleAlert, cls: "border-quarantine bg-quarantine-bg" },
  "not-available": { icon: Hourglass, cls: "border-border bg-surface-sunken" },
};

export function Banner({
  tone,
  title,
  children,
  actions,
}: {
  tone: BannerTone;
  title: ReactNode;
  children?: ReactNode;
  actions?: ReactNode;
}) {
  if (tone === "simulated") {
    return (
      <div role="status" className="flex items-start gap-2.5">
        <SimulatedTag />
        <p className="min-w-0 flex-1 pt-0.5 text-sm">
          <span className="font-medium">{title}</span>
          {children !== undefined && <span className="ml-2 text-ink-muted">{children}</span>}
        </p>
        {actions}
      </div>
    );
  }
  const { icon: Icon, cls } = TONES[tone];
  return (
    <div
      role={tone === "warning" ? "alert" : "status"}
      className={cn(
        "flex items-center gap-x-3 gap-y-2 rounded-md border px-4 py-2 text-ink max-sm:flex-wrap",
        cls,
      )}
    >
      <Icon
        aria-hidden
        className={cn("size-4 shrink-0", tone === "warning" ? "text-quarantine" : "text-ink-muted")}
      />
      <div className="min-w-0 flex-1 text-base">
        <span className="font-medium">{title}</span>
        {children !== undefined && <span className="ml-2 text-ink-muted">{children}</span>}
      </div>
      {/* On a phone under the text, which keeps the whole width. */}
      {actions !== undefined && (
        <div className="flex shrink-0 items-center gap-2 max-sm:w-full max-sm:pl-7">{actions}</div>
      )}
    </div>
  );
}
