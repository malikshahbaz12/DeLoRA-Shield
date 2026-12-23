/**
 * The run control: which run and which round the console shows, as one instrument. The first part
 * says in words what the run is and opens the run picker (r); the second lists its rounds; the
 * arrows step ([ and ]). When a newer round exists that the page did not move to by itself
 * (app/useRoundFollower.ts), a button beside it opens that one. On a Studio page it names what the
 * page shows (app/useShellRun.ts).
 */
import { ChevronDown, ChevronLeft, ChevronRight, ChevronsRight } from "lucide-react";
import { useId, useState } from "react";

import { useExperiments } from "../../api/queries";
import { useRoundFollower } from "../../app/useRoundFollower";
import { useShellRun, type ShellRound } from "../../app/useShellRun";
import { Button } from "../../design/primitives/Button";
import { IconButton } from "../../design/primitives/IconButton";
import { Popover } from "../../design/primitives/Popover";
import { Select } from "../../design/primitives/Select";
import { cn } from "../../lib/cn";
import { formatCount } from "../../lib/format";
import { VerdictBar } from "../shared/VerdictBar";
import { RunPicker } from "./RunPicker";

/** One part of the control: the frame around all parts draws the border. */
const part = "h-full rounded-none focus-visible:-outline-offset-2";

export function ExperimentRoundPicker({ className }: { className?: string }) {
  const shell = useShellRun();
  const { newer, followed, view } = useRoundFollower(shell);
  const experiments = useExperiments();
  const [open, setOpen] = useState(false);
  const panel = useId();
  const none = experiments.data?.items.length === 0 && shell.label === null;
  const name = newer === null ? "" : (newer.round ?? newer.exp);
  return (
    <div className={cn("flex min-w-0 items-center", className)}>
      <div className="flex h-8 min-w-0 flex-1 items-stretch divide-x divide-border overflow-hidden rounded-sm border border-ink-subtle bg-surface">
        <Popover
          label="Choose a run"
          flush
          open={open}
          onOpenChange={setOpen}
          trigger={
            <button
              type="button"
              role="combobox"
              aria-label="Experiment"
              aria-expanded={open}
              aria-controls={panel}
              data-run-control
              title={shell.label?.title}
              disabled={none}
              className={cn(
                part,
                "flex min-w-0 flex-1 items-center gap-2 px-2 text-left text-sm text-ink transition-colors hover:bg-surface-sunken aria-expanded:bg-surface-sunken disabled:cursor-not-allowed disabled:text-ink-muted",
              )}
            >
              {shell.label === null ? (
                <span className="flex-1 truncate text-ink-muted">
                  {none ? "No runs yet" : "Loading runs…"}
                </span>
              ) : (
                <>
                  <span
                    className={cn(
                      "max-w-64 shrink truncate font-medium",
                      shell.label.folder && "font-mono",
                    )}
                  >
                    {shell.label.name}
                  </span>
                  {shell.label.detail !== "" && (
                    <span className="min-w-0 flex-1 truncate text-ink-muted">
                      {shell.label.detail}
                    </span>
                  )}
                </>
              )}
              <ChevronDown aria-hidden className="ml-auto size-4 shrink-0 text-ink-muted" />
            </button>
          }
        >
          <RunPicker
            id={panel}
            shell={shell}
            onDone={() => {
              setOpen(false);
            }}
          />
        </Popover>
        <Select
          label="Round"
          mono
          inset
          value={shell.round ?? undefined}
          onValueChange={shell.setRound}
          placeholder={shell.page === null || shell.page === "session" ? "Round" : "No round"}
          disabled={shell.rounds.length === 0}
          className="shrink-0"
          options={shell.rounds.map((r) => ({
            value: r.round_id,
            label: r.result_available ? r.round_id : `${r.round_id} (no result)`,
            hint: <RoundHint round={r} />,
          }))}
        />
        <div className="flex shrink-0">
          <IconButton
            label="Previous round"
            icon={ChevronLeft}
            size="sm"
            className={part}
            disabled={shell.prevRound === undefined}
            onClick={() => {
              if (shell.prevRound !== undefined) shell.setRound(shell.prevRound);
            }}
          />
          <IconButton
            label="Next round"
            icon={ChevronRight}
            size="sm"
            className={part}
            disabled={shell.nextRound === undefined}
            onClick={() => {
              if (shell.nextRound !== undefined) shell.setRound(shell.nextRound);
            }}
          />
        </div>
      </div>
      <span role="status">
        {newer !== null ? (
          <Button
            size="sm"
            className="ml-2 animate-fade"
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

/** How the clients of a round divided, beside its name in the list. */
function RoundHint({ round }: { round: ShellRound }) {
  if (!round.verdict_counts || Object.values(round.verdict_counts).every((n) => n === 0))
    return null;
  return (
    <span className="flex items-center gap-3">
      <VerdictBar counts={round.verdict_counts} className="w-24 bg-transparent" />
      <span className="w-6 text-right tabular">{formatCount(round.n_clients)}</span>
    </span>
  );
}
