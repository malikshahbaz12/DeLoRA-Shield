/** Token colours resolved for the current theme (SVG/canvas need real colour values). */
import { useMemo } from "react";

import { tokenValue, useTheme } from "../../design/theme";

export function useChartColors() {
  const [theme] = useTheme();
  return useMemo(() => {
    const t = (name: string, fallback: string) => tokenValue(name) || fallback;
    return {
      text: t("--ds-text", "#0f172a"),
      muted: t("--ds-text-muted", "#475569"),
      border: t("--ds-border", "#e2e8f0"),
      surface: t("--ds-surface", "#ffffff"),
      accent: t("--ds-accent", "#1d4ed8"),
      allow: t("--ds-allow", "#15803d"),
      quarantine: t("--ds-quarantine", "#b45309"),
      block: t("--ds-block", "#b91c1c"),
      reject: t("--ds-reject", "#475569"),
      simulated: t("--ds-simulated", "#7c3aed"),
    };
    // `theme` is the trigger: the token values it selects are read from the DOM.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [theme]);
}
