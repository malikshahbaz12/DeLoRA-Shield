/**
 * Experiment select, round select and previous/next buttons, all synced to ?exp=&round=. When a
 * newer round exists that the page did not move to by itself (app/useRoundFollower.ts), a button
 * beside them opens it.
 */
import { ChevronLeft, ChevronRight, ChevronsRight } from "lucide-react";

import { useRoundFollower } from "../../app/useRoundFollower";
import { useRunSelection } from "../../app/useRunSelection";
import { Button } from "../../design/primitives/Button";
import { IconButton } from "../../design/primitives/IconButton";
import { Select } from "../../design/primitives/Select";

export function ExperimentRoundPicker() {
  const sel = useRunSelection();
  const { newer, followed, view } = useRoundFollower(sel);
  const experiments = sel.experiments.data?.items ?? [];
  const name = newer === null ? "" : (newer.round ?? newer.exp);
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
      <span role="status">
        {newer !== null ? (
          <Button
            size="sm"
            className="animate-fade"
            title={`New round available: ${name}`}
            onClick={view}
          >
            {newer.round === null ? "New run" : "New round"}
            <ChevronsRight aria-hidden className="size-4" />
            <span className="sr-only">available: {name}. View it.</span>
          </Button>
        ) : (
          followed !== null && <span className="sr-only">Now showing {followed}</span>
        )}
      </span>
    </div>
  );
}
