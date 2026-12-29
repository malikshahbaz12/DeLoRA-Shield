/**
 * A page about a run that has nothing to show: its title, one sentence that says why, and one way on
 * (app/missingRun.ts finds out what is missing). A session or a live run without a round is asked
 * for its name; when it is gone too, the address is as good as unknown.
 */
import { Hourglass, SearchX } from "lucide-react";
import { Link } from "react-router";

import type { ApiError } from "../../api/client";
import { useLiveRun } from "../../api/live";
import { useRetryFailed, useStudioSession } from "../../api/queries";
import type { MissingRun } from "../../app/missingRun";
import { defaultExperiment, type RunSelection } from "../../app/useRunSelection";
import { Button, buttonClass } from "../../design/primitives/Button";
import { Panel } from "../../design/primitives/Panel";
import { TextSkeleton } from "../../design/primitives/Skeleton";
import { EmptyState } from "../shared/EmptyState";
import { ErrorState } from "../shared/ErrorState";
import { PageHeader, type CrumbScope } from "../shell/PageHeader";
import { NoRunsYet } from "./NoRunsYet";

export function MissingRunPage({
  title,
  description,
  scope = "round",
  missing,
  sel,
}: {
  title: string;
  description: string;
  scope?: CrumbScope;
  missing: MissingRun;
  sel: RunSelection;
}) {
  return (
    <>
      <PageHeader title={title} scope={scope} description={description} />
      <Panel>
        <Reason missing={missing} sel={sel} />
      </Panel>
    </>
  );
}

function Reason({ missing, sel }: { missing: MissingRun; sel: RunSelection }) {
  switch (missing.kind) {
    case "none":
      return <NoRunsYet />;
    case "unjudged":
      return (
        <EmptyState
          icon={Hourglass}
          message="No round has a verdict yet; the first one appears here by itself."
        />
      );
    case "failed":
      return <Failed error={missing.error} />;
    case "session":
      return <SessionWithoutRound id={missing.id} run={missing.run} sel={sel} />;
    case "live":
      return <LiveRunWithoutRound id={missing.id} run={missing.run} sel={sel} />;
    case "no-rounds":
      return (
        <EmptyState
          icon={Hourglass}
          message="This run has no round yet; the first one appears here by itself."
        />
      );
    case "unknown":
      return <Unknown run={missing.run} sel={sel} />;
    case "unknown-round":
      return (
        <EmptyState
          icon={SearchX}
          message={`This run has no round named “${missing.round}”.`}
          action={
            <Button
              variant="primary"
              onClick={() => {
                sel.open(missing.run);
              }}
            >
              Show its newest round
            </Button>
          }
        />
      );
  }
}

function Failed({ error }: { error: ApiError }) {
  return <ErrorState error={error} onRetry={useRetryFailed()} />;
}

function Unknown({ run, sel }: { run: string; sel: RunSelection }) {
  const newest = defaultExperiment(sel.experiments.data?.items ?? []);
  return (
    <EmptyState
      icon={SearchX}
      message={`No run is named “${run}”. It may have been removed, or the link is incomplete.`}
      action={
        newest && (
          <Button
            variant="primary"
            onClick={() => {
              sel.open(newest.id);
            }}
          >
            Show the newest run
          </Button>
        )
      }
    />
  );
}

/** 403: sessions or live runs are off on this server, so nobody can say more about the run. */
const nobodyKnows = (error: ApiError) => error.status === 404 || error.status === 403;

interface Owned {
  id: string;
  run: string;
  sel: RunSelection;
}

function SessionWithoutRound({ id, run, sel }: Owned) {
  const session = useStudioSession(id);
  if (session.data !== undefined)
    return (
      <EmptyState
        icon={Hourglass}
        message={`“${session.data.name}” has not run a round yet.`}
        action={<WayOn to={`/studio/sessions/${id}`}>Open the session</WayOn>}
      />
    );
  if (session.error === null) return <TextSkeleton />;
  return nobodyKnows(session.error) ? (
    <Unknown run={run} sel={sel} />
  ) : (
    <Failed error={session.error} />
  );
}

function LiveRunWithoutRound({ id, run, sel }: Owned) {
  const live = useLiveRun(id);
  if (live.data !== undefined)
    return (
      <EmptyState
        icon={Hourglass}
        message={`“${live.data.name}” has no judged round yet.`}
        action={<WayOn to={`/live?live=${id}`}>Open the live run</WayOn>}
      />
    );
  if (live.error === null) return <TextSkeleton />;
  return nobodyKnows(live.error) ? <Unknown run={run} sel={sel} /> : <Failed error={live.error} />;
}

function WayOn({ to, children }: { to: string; children: string }) {
  return (
    <Link to={to} className={`${buttonClass("primary")} no-underline hover:text-surface`}>
      {children}
    </Link>
  );
}
