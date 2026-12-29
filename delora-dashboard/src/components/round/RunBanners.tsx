/**
 * Run provenance banners, all in the neutral Simulated treatment: "Replay of an imported run" for
 * runs added with delora-admin import-run, "Simulator run" for simulator
 * rounds, "Fast preview (synthetic lab run)" or "Lab run" for Detection Lab output. Shown on every page that displays round data.
 * The line has its place before it is known, so that the page below it does not move.
 */
import type { Schemas } from "../../api/client";
import { Banner } from "../shared/Banner";

export function RunBanners({
  experiment,
  expected = false,
}: {
  experiment: Schemas["ExperimentSummary"] | undefined;
  /** The run is still being read, and is of a kind that has such a line. */
  expected?: boolean;
}) {
  if (experiment === undefined && expected) return <div aria-hidden className="-mt-3 h-6" />;
  const note = noteFor(experiment);
  // It belongs to the page's title, so it stands closer to it than the panels do.
  return note === null ? null : <div className="-mt-3">{note}</div>;
}

function noteFor(experiment: Schemas["ExperimentSummary"] | undefined) {
  if (!experiment) return null;
  if (experiment.source === "imported") {
    return (
      <Banner tone="simulated" title="Replay of an imported run">
        A completed run made on another machine (a GPU host) and imported with delora-admin
        import-run. Every number comes from its files; nothing here is live.
      </Banner>
    );
  }
  if (experiment.lab) {
    return experiment.lab_mode === "synthetic" ? (
      <Banner tone="simulated" title="Fast preview (synthetic lab run)">
        Generated update vectors run through the real firewall; no model was trained. Not part of
        any reported result.
      </Banner>
    ) : (
      <Banner tone="simulated" title="Lab run">
        Detection Lab job: every client trained a LoRA adapter with the real training code. Not part
        of any reported result.
      </Banner>
    );
  }
  if (experiment.simulated) {
    return (
      <Banner tone="simulated" title="Simulator run">
        All clients were trained one after another on one computer; any attackers were injected by
        the simulator.
      </Banner>
    );
  }
  return null;
}
