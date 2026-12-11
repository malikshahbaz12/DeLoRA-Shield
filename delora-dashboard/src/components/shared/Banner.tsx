/**
 * Banner: a full-width notice. Tones: info, warning, simulated (purple, for simulated runs),
 * not-available (a feature arrives in a later milestone).
 *
 *   <Banner tone="simulated" title="Simulated run">…</Banner>
 */
import { CircleAlert, FlaskConical, Info, Hourglass, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

export type BannerTone = "info" | "warning" | "simulated" | "not-available";

const TONES: Record<BannerTone, { icon: LucideIcon; cls: string }> = {
  info: { icon: Info, cls: "border-border bg-surface text-text" },
  warning: { icon: CircleAlert, cls: "border-quarantine bg-quarantine-bg text-text" },
  simulated: { icon: FlaskConical, cls: "border-simulated bg-surface text-text" },
  "not-available": { icon: Hourglass, cls: "border-border bg-surface-muted text-text" },
};

const ICON_TONE: Record<BannerTone, string> = {
  info: "text-accent",
  warning: "text-quarantine",
  simulated: "text-simulated",
  "not-available": "text-muted",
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
  const { icon: Icon, cls } = TONES[tone];
  return (
    <div
      role={tone === "warning" ? "alert" : "status"}
      className={cn(
        "flex items-start gap-3 rounded-md border px-4 py-2",
        tone === "simulated" && "border-l-4",
        cls,
      )}
    >
      <Icon aria-hidden className={cn("mt-0.5 size-4 shrink-0", ICON_TONE[tone])} />
      <div className="min-w-0 flex-1 text-base">
        <span className={cn("font-medium", tone === "simulated" && "text-simulated")}>{title}</span>
        {children !== undefined && <span className="ml-2 text-muted">{children}</span>}
      </div>
      {actions !== undefined && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </div>
  );
}
