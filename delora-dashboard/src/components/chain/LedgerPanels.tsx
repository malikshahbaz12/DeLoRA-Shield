/**
 * The page's upper half once a bridge has seen the contracts: the rounds of the chain on one side,
 * and the chosen round on the other. The choice is that of the whole console (?exp=&round=), so a
 * round that is open elsewhere is open here as well.
 */
import type { UseQueryResult } from "@tanstack/react-query";
import { Link2, Unplug } from "lucide-react";
import { useCallback, useMemo } from "react";

import type { Schemas } from "../../api/client";
import { useStudioSessions } from "../../api/queries";
import { prov } from "../../app/provenance";
import { runLabel } from "../../app/useShellRun";
import { Display } from "../../design/primitives/Display";
import { Panel } from "../../design/primitives/Panel";
import { TableSkeleton } from "../../design/primitives/Skeleton";
import { Banner } from "../shared/Banner";
import { CopyCommand } from "../shared/CopyCommand";
import { EmptyState } from "../shared/EmptyState";
import { QueryState } from "../shared/QueryState";
import { SourceLine } from "../shared/SourceLine";
import {
  bridgeRuns,
  ledgerAnswer,
  type Bridge,
  type LedgerDetail,
  type LedgerRound,
} from "./ledger";
import { LedgerTrack, type RunWords } from "./LedgerTrack";
import { RoundOnChain } from "./RoundOnChain";

/** What a run on the chain is called: by its settings, or by its id while the list lacks it. */
export function useRunWords(
  experiments: readonly Schemas["ExperimentSummary"][],
  rounds: readonly LedgerRound[],
) {
  // The names of Studio sessions are asked for only when one of them is on the chain.
  const studio = new Set(experiments.filter((e) => e.experiment === "studio").map((e) => e.id));
  const sessions = useStudioSessions(rounds.some((r) => studio.has(r.run_id)));
  return useCallback(
    (run: string): RunWords => {
      const e = experiments.find((x) => x.id === run);
      if (e === undefined) return { name: run, detail: "", title: run };
      const session = sessions.data?.items.find((s) => s.id === e.variant)?.name;
      return runLabel(e, session);
    },
    [experiments, sessions.data],
  );
}

/** No round yet: what is missing depends on whether a run is attached. */
export function NoRoundsOnChain({
  runs,
  bridge,
}: {
  runs: readonly Schemas["ChainRun"][];
  bridge: Bridge | null | undefined;
}) {
  if (runs.length > 0) {
    return (
      <EmptyState
        icon={Link2}
        message={
          bridgeRuns(bridge)
            ? "The attached run has no verdicts yet. Its first round appears here as soon as the firewall has judged it."
            : "A run is attached, and the bridge is not running. Start it to settle the rounds."
        }
        {...(bridgeRuns(bridge) ? {} : { command: "make bridge" })}
      />
    );
  }
  return (
    <EmptyState
      icon={Unplug}
      message="The contracts are ready, and no run is settled on them yet. A rehearsal sends generated updates through the whole way, up to a slash."
      command="make rehearse"
    />
  );
}

/** The run on the other pages is not on the chain, so another one is shown here, with the reason. */
export function NotOnChain({
  run,
  words,
  attached,
  bridge,
}: {
  run: string;
  words: RunWords;
  attached: Schemas["ChainRun"] | undefined;
  bridge: Bridge | null | undefined;
}) {
  const name = [words.name, words.detail].filter((x) => x !== "").join(", ");
  if (attached !== undefined) {
    const instead = "Until then the newest round of the chain is shown.";
    return (
      <Banner tone="info" title="The selected run is not on the chain yet.">
        {attached.problem !== null ? (
          `${name} is attached. The bridge does not go on with it: ${attached.problem}. ${instead}`
        ) : bridgeRuns(bridge) ? (
          `${name} is attached to the bridge, which settles the oldest rounds first. Its rounds appear here when their turn comes. ${instead}`
        ) : (
          <>
            {name} is attached, and the bridge is not running. {instead} To start it:{" "}
            <CopyCommand command="make bridge" />
          </>
        )}
      </Banner>
    );
  }
  return (
    <Banner tone="info" title="The selected run is not on the chain.">
      {name} was not attached to the bridge, so the newest round of the chain is shown instead. To
      settle its rounds as well: <CopyCommand command={`delora-bridge attach --run ${run}`} />
    </Banner>
  );
}

export function LedgerPanels({
  rounds,
  shown,
  detail,
  onSelect,
  wordsOf,
  bridge,
  explorer,
}: {
  rounds: readonly LedgerRound[];
  shown: LedgerRound;
  detail: UseQueryResult<LedgerDetail>;
  onSelect: (r: LedgerRound) => void;
  wordsOf: (run: string) => RunWords;
  bridge: Bridge | null | undefined;
  explorer: string | null;
}) {
  // While another round loads, all of the panel stays with the one before.
  const drawn = detail.data ?? shown;
  const words = wordsOf(drawn.run_id);
  const clientHref = useMemo(
    () => (client: string) =>
      `/clients?${new URLSearchParams({ exp: drawn.run_id, round: drawn.round_id, client }).toString()}`,
    [drawn.run_id, drawn.round_id],
  );
  return (
    <div className="grid grid-cols-1 items-start gap-6 min-[1280px]:grid-cols-12">
      <Panel
        title="Rounds"
        bodyClassName=""
        className="min-w-0 min-[1280px]:order-last min-[1280px]:col-span-3"
      >
        <LedgerTrack rounds={rounds} selected={shown} wordsOf={wordsOf} onSelect={onSelect} />
      </Panel>
      <Display
        title={ledgerAnswer(drawn, detail.data?.client_rows)}
        lede={
          <span title={words.title}>
            {[words.name, words.detail].filter((x) => x !== "").join(", ")},{" "}
            <span className="font-mono">{drawn.round_id}</span>
          </span>
        }
        className="min-w-0 min-[1280px]:col-span-9"
      >
        <QueryState
          query={detail}
          loadingView={
            <div className="px-6 pb-4">
              <TableSkeleton />
            </div>
          }
        >
          {(d) => (
            <RoundOnChain round={d} bridge={bridge} explorer={explorer} clientHref={clientHref} />
          )}
        </QueryState>
        <SourceLine
          source={prov.chainRound(drawn.run_id, drawn.round_id)}
          className="border-t border-border bg-surface-sunken px-6 py-2"
        />
      </Display>
    </div>
  );
}
