/**
 * Verdict registry: the single place that maps an engine verdict to its label, icon, colour
 * tokens, 3D shape and help text. Colour always follows the engine's verdict, never simulation
 * labels (ADR-006). Verdict = colour + icon + word, never colour alone.
 */
import { CircleCheck, FileX, OctagonPause, OctagonX, type LucideIcon } from "lucide-react";

import type { Schemas } from "../api/client";

export type Verdict = Schemas["Verdict"];

export interface VerdictInfo {
  verdict: Verdict;
  label: string;
  icon: LucideIcon;
  /** Tailwind classes for text / tinted background / border, from the tokens. */
  text: string;
  bg: string;
  border: string;
  /** CSS custom property with the verdict colour (charts, 3D). */
  cssVar: string;
  shape: "sphere" | "octahedron" | "cube" | "tetrahedron";
  help: string;
}

export const VERDICTS: Record<Verdict, VerdictInfo> = {
  ALLOW: {
    verdict: "ALLOW",
    label: "Allowed",
    icon: CircleCheck,
    text: "text-allow",
    bg: "bg-allow-bg",
    border: "border-allow",
    cssVar: "--ds-allow-mark",
    shape: "sphere",
    help: "Passed every check this round; merged into the global model.",
  },
  QUARANTINE: {
    verdict: "QUARANTINE",
    label: "Quarantined",
    icon: OctagonPause,
    text: "text-quarantine",
    bg: "bg-quarantine-bg",
    border: "border-quarantine",
    cssVar: "--ds-quarantine-mark",
    shape: "octahedron",
    help: "Flagged by the spectral check; left out of this round and watched. Not slashed.",
  },
  BLOCK: {
    verdict: "BLOCK",
    label: "Blocked",
    icon: OctagonX,
    text: "text-block",
    bg: "bg-block-bg",
    border: "border-block",
    cssVar: "--ds-block-mark",
    shape: "cube",
    help: "Spectral flag confirmed by persistent direction over rounds; excluded. Where the run is settled on the chain, it is reported and loses its stake.",
  },
  REJECT: {
    verdict: "REJECT",
    label: "Rejected",
    icon: FileX,
    text: "text-reject",
    bg: "bg-reject-bg",
    border: "border-reject",
    cssVar: "--ds-reject-mark",
    shape: "tetrahedron",
    help: "Malformed or disallowed file; refused by Stage 0 validation before any analysis.",
  },
};

export const VERDICT_ORDER: readonly Verdict[] = ["ALLOW", "QUARANTINE", "BLOCK", "REJECT"];

export function verdictInfo(verdict: string): VerdictInfo | undefined {
  return (VERDICTS as Record<string, VerdictInfo | undefined>)[verdict];
}
