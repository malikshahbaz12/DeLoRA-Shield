/**
 * Experiment select, round select and previous/next buttons, all synced to ?exp=&round=.
 */
import { ChevronLeft, ChevronRight } from "lucide-react";

import { useRunSelection } from "../../app/useRunSelection";
import { IconButton } from "../../design/primitives/IconButton";
import { Select } from "../../design/primitives/Select";

export function ExperimentRoundPicker() {
  const sel = useRunSelection();
  const experiments = sel.experiments.data?.items ?? [];
  return (
    <div className="flex min-w-0 items-center gap-1">
      <Select
        label="Experiment"
        mono
        value={sel.exp ?? undefined}
        onValueChange={sel.setExperiment}
        placeholder={sel.experiments.isPending ? "Loading runs…" : "No runs"}
        disabled={experiments.length === 0}
        className="min-w-0 [&_button]:max-w-80"
        options={[...experiments]
          .sort((a, b) => a.id.localeCompare(b.id))
          .map((e) => ({ value: e.id, label: e.id }))}
      />
      <Select
        label="Round"
        mono
        value={sel.round ?? undefined}
        onValueChange={sel.setRound}
        placeholder="Round"
        disabled={sel.rounds.length === 0}
        options={sel.rounds.map((r) => ({
          value: r.round_id,
          label: r.result_available ? r.round_id : `${r.round_id} (no result)`,
        }))}
      />
      <IconButton
        label="Previous round"
        icon={ChevronLeft}
        size="sm"
        disabled={sel.prevRound === undefined}
        onClick={() => {
          if (sel.prevRound !== undefined) sel.setRound(sel.prevRound);
        }}
      />
      <IconButton
        label="Next round"
        icon={ChevronRight}
        size="sm"
        disabled={sel.nextRound === undefined}
        onClick={() => {
          if (sel.nextRound !== undefined) sel.setRound(sel.nextRound);
        }}
      />
    </div>
  );
}
