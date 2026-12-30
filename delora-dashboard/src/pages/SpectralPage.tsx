/**
 * Spectral (I-19): "Why were these clients flagged?" First every client's score under the round's
 * threshold, across the page. Below it the clients in PCA space (7/12, 3D with a 2D fallback) on
 * the left, where an open client drawer does not cover them, and beside them the spectrum with the
 * rule that decided. Last the verdict log. A client under the pointer in one chart is marked in
 * the other. Colours come from engine verdicts only; the simulation ground-truth overlay is opt-in,
 * shown only for simulated runs that have /evaluation, and draws rings without recolouring
 * (ADR-006).
 */
import { Orbit, Users } from "lucide-react";
import { lazy, Suspense, useCallback, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { useEvaluation, useProjection } from "../api/queries";
import { prov } from "../app/provenance";
import { useRoundData } from "../app/useRoundData";
import { useSelectedClient, useSelectionSearch } from "../app/useRunSelection";
import { EigenScreeChart, screeCaption, screeData } from "../components/charts/EigenScreeChart";
import { leadScore } from "../components/charts/statistic";
import { useChartColors } from "../components/charts/useChartColors";
import { ClientDrawer } from "../components/clients/ClientDrawer";
import { ClientEvidence } from "../components/clients/ClientEvidence";
import { RoundPhaseStepper } from "../components/round/RoundPhaseStepper";
import { RoundNotice, NotCompared, ranStage1 } from "../components/round/RoundNotice";
import { RunPage } from "../components/round/RunPage";
import { Stage1Rule } from "../components/round/Stage1Rule";
import { VerdictLog } from "../components/spectral/VerdictLog";
import { EmptyState } from "../components/shared/EmptyState";
import { QueryState } from "../components/shared/QueryState";
import { SourceLine } from "../components/shared/SourceLine";
import { ClientStatisticChart } from "../components/spectral/ClientStatisticChart";
import type { ClusterCanvasHandle, ViewPreset } from "../components/spectral/ClusterCanvas3D";
import { ClusterScatter2D } from "../components/spectral/ClusterScatter2D";
import { PLOT_PX } from "../components/spectral/plotFrame";
import { NoUpdateFiles } from "../components/spectral/NoUpdateFiles";
import { attackerIds } from "../components/spectral/projection";
import { Mark2D } from "../components/spectral/Shapes2D";
import { hasWebGL } from "../components/spectral/webgl";
import { ButtonGroup } from "../design/primitives/ButtonGroup";
import { Display } from "../design/primitives/Display";
import { Panel } from "../design/primitives/Panel";
import { SegmentedControl } from "../design/primitives/SegmentedControl";
import { ChartSkeleton, LineSkeleton, Skeleton } from "../design/primitives/Skeleton";
import { Switch } from "../design/primitives/Switch";
import { formatCount, formatHash, formatRate, formatScore } from "../lib/format";
import { orderedScoreKeys, scoreField } from "../lib/scoreFields";
import { VERDICTS, VERDICT_ORDER } from "../lib/verdicts";

const ClusterCanvas3D = lazy(() => import("../components/spectral/ClusterCanvas3D"));

const CAMERAS: [ViewPreset, string, string][] = [
  ["reset", "Reset", "The whole box, as at the start"],
  ["top", "Top", "PC1 across, PC2 up"],
  ["side", "Side", "PC3 across, PC2 up"],
];
const TRACE_PX = 280;
/** The two drawings of the display end on one line. */
const SPECTRUM_PX = PLOT_PX;

function Legend({ overlay }: { overlay: boolean }) {
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm" aria-label="Legend">
      {VERDICT_ORDER.map((v) => (
        <li key={v} className="flex items-center gap-1.5" title={VERDICTS[v].help}>
          <svg width="16" height="16" aria-hidden>
            <Mark2D
              verdict={v}
              x={8}
              y={8}
              r={5}
              fill={v === "ALLOW" ? "var(--ds-ink-subtle)" : `var(${VERDICTS[v].cssVar})`}
              stroke="var(--ds-surface)"
            />
          </svg>
          {VERDICTS[v].label} <span className="sr-only">({VERDICTS[v].shape})</span>
        </li>
      ))}
      <li className="flex items-center gap-1.5">
        <svg width="16" height="16" aria-hidden>
          <circle cx={8} cy={8} r={6} fill="none" className="stroke-accent" strokeWidth={2} />
        </svg>
        Selected client
      </li>
      {overlay && (
        <li className="flex items-center gap-1.5">
          <svg width="16" height="16" aria-hidden>
            <circle cx={8} cy={8} r={6} fill="none" className="stroke-ink" strokeWidth={1} />
          </svg>
          Simulation ground truth: attacker
        </li>
      )}
    </ul>
  );
}

const ANSWERS = "The spectrum of the round's updates, and where each client sits in it.";

/** What the round's spectrum says first. */
export function spectralAnswer(result: { eigenvalues: number[] | null }): string {
  const first = screeData(result.eigenvalues ?? [])[0];
  return first === undefined
    ? "No spectrum was recorded for this round"
    : `One direction holds ${formatRate(first.share)} of this round`;
}

/** The plot with its legend and its source, at the heights they will have. */
function Reading() {
  return (
    <>
      <ChartSkeleton height={PLOT_PX} caption={false} />
      <div className="mt-3 h-22 space-y-5 border-t border-border pt-4">
        <LineSkeleton />
        <LineSkeleton width="w-64" />
      </div>
      <LineSkeleton small className="mt-2" width="w-64" />
    </>
  );
}

export default function SpectralPage() {
  const { sel, round, clients, available, missing, source } = useRoundData();
  const [params, setParams] = useSearchParams();
  const [clientId, setClientId] = useSelectedClient();
  const search = useSelectionSearch();
  const colors = useChartColors();
  const canvas = useRef<ClusterCanvasHandle>(null);
  const [webgl, setWebgl] = useState(hasWebGL);
  // The browser may take the 3D view away at any time; the reader's choice in the address stays.
  const [lost, setLost] = useState(false);
  const onLost = useCallback(() => {
    setLost(true);
  }, []);
  const [pointed, setPointed] = useState<string | null>(null);

  const simulated = sel.experiment?.simulated === true;
  // Without Stage 1 there is nothing to project, and nothing to ask for.
  const skipped = round.data !== undefined && !ranStage1(round.data.result);
  const projection = useProjection(sel.exp, sel.round, { enabled: available && !skipped });
  const noFiles = projection.data === undefined && projection.error?.slug === "update-missing";
  // A Studio run's roles stay in the Studio's database (ADR-006): there is no answer to ask for.
  const studio = sel.experiment?.experiment === "studio";
  const evaluation = useEvaluation(sel.exp, sel.round, {
    enabled: available && simulated && !studio,
  });
  const overlayAvailable = simulated && evaluation.data !== undefined;
  const overlay = overlayAvailable && params.get("overlay") === "truth";
  const view2d = !webgl || lost || params.get("view") === "2d";

  const setParam = useCallback(
    (key: string, value: string | null) => {
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          if (value === null) next.delete(key);
          else next.set(key, value);
          return next;
        },
        { replace: true },
      );
    },
    [setParams],
  );

  const attackers = overlay ? attackerIds(evaluation.data) : null;
  const byId = useMemo(
    () => new Map((clients.data?.items ?? []).map((c) => [c.client_id, c])),
    [clients.data],
  );
  const topScores = useCallback(
    (id: string) => {
      const c = byId.get(id);
      if (!c) return "";
      const scores = c.scores as Record<string, number>;
      return orderedScoreKeys(scores)
        .slice(0, 2)
        .map((k) => `${scoreField(k).label}: ${formatScore(scores[k])}`)
        .join(", ");
    },
    [byId],
  );
  const selected = clientId === null ? undefined : byId.get(clientId);
  const judged = useMemo(
    () =>
      round.data && clients.data
        ? { result: round.data.result, clients: clients.data.items }
        : undefined,
    [round.data, clients.data],
  );
  const lead = leadScore(judged);
  const exp = sel.exp ?? "";
  const rid = sel.round ?? "";

  const headline =
    round.data !== undefined
      ? spectralAnswer(round.data.result)
      : round.isError
        ? "This round could not be read"
        : "Reading the round";
  return (
    <RunPage title="Spectral" description={ANSWERS} strip missing={missing} sel={sel}>
      <RoundNotice result={round.data?.result} />
      <Display
        title={headline}
        foot={
          round.isPending ? (
            <div className="h-22 space-y-2 bg-surface-sunken px-6 py-4">
              <LineSkeleton width="w-40" />
              <LineSkeleton />
            </div>
          ) : (
            round.data !== undefined &&
            !skipped && (
              <Stage1Rule bare result={round.data.result} className="bg-surface-sunken px-6 py-3" />
            )
          )
        }
        lede={
          round.data !== undefined ? (
            skipped ? undefined : (
              screeCaption(round.data.result)
            )
          ) : round.isPending ? (
            <LineSkeleton />
          ) : undefined
        }
        actions={
          webgl &&
          !skipped &&
          !noFiles && (
            <>
              {!view2d && (
                <ButtonGroup
                  label="Camera"
                  actions={CAMERAS.map(([preset, label, title]) => ({
                    key: preset,
                    label,
                    title,
                    onClick: () => canvas.current?.view(preset),
                  }))}
                />
              )}
              <SegmentedControl
                label="Dimensions"
                value={view2d ? "2d" : "3d"}
                onChange={(v) => {
                  if (lost) {
                    setWebgl(hasWebGL());
                    setLost(false);
                  }
                  setParam("view", v === "2d" ? "2d" : null);
                }}
                segments={[
                  { value: "3d", label: "3D" },
                  { value: "2d", label: "2D" },
                ]}
              />
            </>
          )
        }
      >
        <div className="grid grid-cols-1 gap-x-10 gap-y-6 px-6 pt-4 pb-5 min-[1280px]:grid-cols-12">
          {/* At the left: the drawer of a selected client covers the right of the page. */}
          <section aria-label="Clients in PCA space" className="min-w-0 min-[1280px]:col-span-7">
            <h3 className="text-base font-semibold">Clients in PCA space</h3>
            <p className="mb-2 text-xs text-ink-muted">
              Clients whose updates point the same way stand close together.
              {!skipped && projection.isPending && <LineSkeleton small />}
              {projection.data !== undefined &&
                projection.data.points.length > 0 &&
                ` The three axes hold ${formatRate(
                  projection.data.explained_variance_ratio.slice(0, 3).reduce((a, b) => a + b, 0),
                )} of the variance between the ${formatCount(projection.data.points.length)} clients.`}
              {projection.data !== undefined &&
                projection.data.excluded.length > 0 &&
                ` ${formatCount(projection.data.excluded.length)} rejected at Stage 0 are not shown.`}
            </p>
            {skipped ? (
              <NotCompared what="projection" />
            ) : (
              <QueryState
                query={projection}
                loadingView={<Reading />}
                empty={(d) => d.points.length === 0}
                emptyView={
                  <EmptyState
                    icon={Orbit}
                    message="No projection: fewer than two clients reached Stage 1 in this round."
                  />
                }
                errorView={() => (noFiles ? <NoUpdateFiles /> : undefined)}
              >
                {(p) => (
                  <>
                    {!webgl && (
                      <p className="mb-2 text-sm text-ink-muted" role="note">
                        3D view unavailable on this device; showing PC1 by PC2.
                      </p>
                    )}
                    {webgl && lost && (
                      <p className="mb-2 text-sm text-ink-muted" role="status">
                        The browser stopped the 3D view. The same clients stand here by PC1 and PC2;
                        choose 3D to open it again.
                      </p>
                    )}
                    {view2d ? (
                      <ClusterScatter2D
                        projection={p}
                        selectedId={clientId}
                        onSelect={setClientId}
                        attackers={attackers}
                        topScores={topScores}
                        pointedId={pointed}
                        onPoint={setPointed}
                      />
                    ) : (
                      <Suspense fallback={<ChartSkeleton height={PLOT_PX} caption={false} />}>
                        <ClusterCanvas3D
                          ref={canvas}
                          projection={p}
                          colors={colors}
                          selectedId={clientId}
                          onSelect={setClientId}
                          attackers={attackers}
                          topScores={topScores}
                          pointedId={pointed}
                          onPoint={setPointed}
                          onLost={onLost}
                        />
                      </Suspense>
                    )}
                    <div className="mt-3 space-y-3 border-t border-border pt-3">
                      <Legend overlay={overlay} />
                      {overlayAvailable ? (
                        <Switch
                          label="Simulation ground truth"
                          description="Rings the clients the simulator made attackers. Colours stay the engine's verdicts."
                          checked={overlay}
                          onCheckedChange={(on) => {
                            setParam("overlay", on ? "truth" : null);
                          }}
                        />
                      ) : studio ? (
                        <p className="text-sm text-ink-muted">
                          The roles you assigned are shown{" "}
                          <Link to={`/studio/sessions/${(sel.exp ?? "").replace(/^studio--/, "")}`}>
                            in the Studio session
                          </Link>
                          .
                        </p>
                      ) : evaluation.isLoading ? (
                        <Skeleton className="h-5 w-64" />
                      ) : (
                        <p className="text-sm text-ink-muted">
                          {simulated
                            ? "No ground truth recorded for this round."
                            : "Ground truth exists only for simulated runs."}
                        </p>
                      )}
                    </div>
                    <div className="mt-2 flex items-baseline justify-between gap-4">
                      <SourceLine
                        source={{
                          ...prov.projection(exp, rid),
                          note: `Computed from the round's updates, input hash ${formatHash(p.input_hash)}.`,
                        }}
                      />
                      <Link to={{ pathname: "/clients", search }} className="shrink-0 text-sm">
                        View as table
                      </Link>
                    </div>
                  </>
                )}
              </QueryState>
            )}
          </section>
          <div className="min-w-0 space-y-5 min-[1280px]:col-span-5">
            <QueryState
              query={round}
              loadingView={<ChartSkeleton height={SPECTRUM_PX} />}
              empty={() => skipped}
              emptyView={<NotCompared what="spectrum" />}
            >
              {(d) => (
                <EigenScreeChart
                  result={d.result}
                  source={source.round}
                  height={SPECTRUM_PX}
                  sentence={false}
                />
              )}
            </QueryState>
          </div>
        </div>
      </Display>

      <RoundPhaseStepper round={round.data} clients={clients.data?.items} />

      <QueryState
        query={clients}
        loadingView={<ChartSkeleton height={TRACE_PX} />}
        frame={(content) => <Panel title="Every client's score">{content}</Panel>}
        empty={() => skipped}
        emptyView={<NotCompared what="scores" />}
      >
        {(c) =>
          round.data === undefined ? null : (
            <ClientStatisticChart
              panel
              scores
              height={TRACE_PX}
              result={round.data.result}
              clients={c.items}
              source={source.clients}
              selectedId={clientId}
              onSelect={setClientId}
              pointedId={pointed}
              onPoint={setPointed}
            />
          )
        }
      </QueryState>

      <Panel
        title="Verdict log"
        description={
          lead === null
            ? "What the firewall decided in this round and why, excluded clients first"
            : `What the firewall decided in this round and why, with the ${scoreField(lead.key).label.toLowerCase()} of every excluded client`
        }
        actions={
          <Link to={{ pathname: "/audit", search }} className="text-sm">
            Open audit log
          </Link>
        }
      >
        <QueryState
          query={clients}
          empty={(d) => d.items.length === 0}
          emptyView={<EmptyState icon={Users} message="No clients in this round." />}
        >
          {(c) => <VerdictLog clients={c.items} lead={lead} onSelect={setClientId} />}
        </QueryState>
      </Panel>

      <ClientDrawer
        client={selected}
        open={clientId !== null}
        onClose={() => {
          setClientId(null);
        }}
        source={source.clients}
        round={judged}
      >
        <ClientEvidence exp={sel.exp} clientId={clientId} round={sel.round} />
      </ClientDrawer>
    </RunPage>
  );
}
