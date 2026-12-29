/**
 * Token colours for SVG and three.js, which need real colour values. One theme, so the values are
 * read once per mount, and again when the reader switches high contrast on or off.
 *
 * Chart rules (PRODUCTION ADDENDUM): series use ink, accent and slate tints (`series`, in that
 * order, always paired with a dash pattern or shape); verdict colours only when the series IS a
 * verdict; gridlines in the border colour; axes and labels in ink-muted at 12 px.
 */
import { useMemo } from "react";

import { tokenValue } from "../../design/tokens";
import { useMedia } from "../../lib/media";

const FALLBACK: Record<string, string> = {
  ink: "#0b1836",
  "ink-muted": "#465064",
  "ink-subtle": "#667085",
  border: "#e3e7ed",
  "border-strong": "#afbac9",
  surface: "#ffffff",
  "surface-sunken": "#f3f5f8",
  accent: "#1550c8",
  "allow-mark": "#16a37a",
  "quarantine-mark": "#d97b00",
  "block-mark": "#d92d45",
  "reject-mark": "#667085",
};

export function useChartColors() {
  const forced = useMedia("(forced-colors: active)");
  return useMemo(() => {
    const t = (name: string) => tokenValue(`--ds-${name}`) || (FALLBACK[name] ?? "");
    const text = t("ink");
    const accent = t("accent");
    const muted = t("ink-muted");
    const subtle = t("ink-subtle");
    return {
      /** The colours are the reader's own (a contrast theme of the system). */
      forced,
      text,
      muted,
      subtle,
      border: t("border"),
      borderStrong: t("border-strong"),
      surface: t("surface"),
      sunken: t("surface-sunken"),
      accent,
      allow: t("allow-mark"),
      quarantine: t("quarantine-mark"),
      block: t("block-mark"),
      reject: t("reject-mark"),
      /** Non-verdict series, in order: ink, accent, then slate tints. */
      series: [text, accent, muted, subtle] as const,
    };
  }, [forced]);
}
