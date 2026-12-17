/**
 * Token colours for SVG, Recharts and three.js, which need real colour values. One theme, so the
 * values are read once per mount.
 *
 * Chart rules (PRODUCTION ADDENDUM): series use ink, accent and slate tints (`series`, in that
 * order, always paired with a dash pattern or shape); verdict colours only when the series IS a
 * verdict; gridlines in the border colour; axes and labels in ink-muted at 12 px.
 */
import { useMemo } from "react";

import { tokenValue } from "../../design/tokens";

export function useChartColors() {
  return useMemo(() => {
    const t = (name: string, fallback: string) => tokenValue(name) || fallback;
    const text = t("--ds-ink", "#141a23");
    const accent = t("--ds-accent", "#1d4ed8");
    const muted = t("--ds-ink-muted", "#4b5563");
    const subtle = t("--ds-ink-subtle", "#6b7280");
    return {
      text,
      muted,
      subtle,
      border: t("--ds-border", "#dde1e6"),
      borderStrong: t("--ds-border-strong", "#c3c9d1"),
      surface: t("--ds-surface", "#ffffff"),
      sunken: t("--ds-surface-sunken", "#eef0f3"),
      accent,
      allow: t("--ds-allow", "#157f3d"),
      quarantine: t("--ds-quarantine", "#a15c07"),
      block: t("--ds-block", "#b42318"),
      reject: t("--ds-reject", "#475467"),
      /** Non-verdict series, in order: ink, accent, then slate tints. */
      series: [text, accent, muted, subtle] as const,
    };
  }, []);
}
