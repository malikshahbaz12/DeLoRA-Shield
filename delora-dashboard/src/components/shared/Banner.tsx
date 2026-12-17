/**
 * Banner: a full-width notice. Tones: info, warning, simulated (the neutral Simulated treatment:
 * dashed outline on surface-sunken plus the word "Simulated"), not-available (a feature arrives in
 * a later milestone).
 *
 *   <Banner tone="simulated" title="Simulator run">…</Banner>   -> [Simulated] Simulator run …
 */
import { CircleAlert, FlaskConical, Info, Hourglass, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";
import { SimulatedTag } from "./SimulatedTag";

export type BannerTone = "info" | "warning" | "simulated" | "not-available";

const TONES: Record<BannerTone, { icon: LucideIcon; cls: string }> = {
  info: { icon: Info, cls: "border-border bg-surface text-ink" },
  warning: { icon: CircleAlert, cls: "border-quarantine bg-quarantine-bg text-ink" },
  simulated: {
    icon: FlaskConical,
    cls: "border-dashed border-border-strong bg-surface-sunken text-ink",
  },
  "not-available": { icon: Hourglass, cls: "border-border bg-surface-sunken text-ink" },
};

const ICON_TONE: Record<BannerTone, string> = {
  info: "text-accent",
  warning: "text-quarantine",
  simulated: "text-ink",
  "not-available": "text-ink-muted",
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
      className={cn("flex items-start gap-3 rounded-md border px-4 py-2", cls)}
    >
      {tone === "simulated" ? (
        <SimulatedTag className="-my-0.5" />
      ) : (
        <Icon aria-hidden className={cn("mt-0.5 size-4 shrink-0", ICON_TONE[tone])} />
      )}
      <div className="min-w-0 flex-1 text-base">
        <span className="font-medium">{title}</span>
        {children !== undefined && <span className="ml-2 text-ink-muted">{children}</span>}
      </div>
      {actions !== undefined && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </div>
  );
}
