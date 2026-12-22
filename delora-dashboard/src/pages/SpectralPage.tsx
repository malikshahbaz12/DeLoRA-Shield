/**
 * Spectral (I-19): "Why were these clients flagged?" Eigenvalue spectrum (5/12), clients in PCA
 * space (7/12, 3D with a 2D fallback), per-client decision statistic, legend and phase stepper.
 * Colours come from engine verdicts only; the simulation ground-truth overlay is opt-in, shown only
 * for simulated runs that have /evaluation, and draws rings without recolouring (ADR-006).
 */
import { Orbit, Users } from "lucide-react";
import { lazy, Suspense, useCallback, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { useEvaluation, useProjection } from "../api/queries";
import { prov } from "../app/provenance";
import { useRoundData } from "../app/useRoundData";
import { useSelectedClient, useSelectionSearch } from "../app/useRunSelection";
import { EigenScreeChart } from "../components/charts/EigenScreeChart";
import { useChartColors } from "../components/charts/useChartColors";
import { ClientDrawer } from "../components/clients/ClientDrawer";
import { ClientEvidence } from "../components/clients/ClientEvidence";
import { RoundPhaseStepper } from "../components/round/RoundPhaseStepper";
import { RunBanners } from "../components/round/RunBanners";
import { PageHeader } from "../components/shell/PageHeader";
import { VerdictLog } from "../components/spectral/VerdictLog";
import { EmptyState } from "../components/shared/EmptyState";
import { QueryState } from "../components/shared/QueryState";
import { ClientStatisticChart } from "../components/spectral/ClientStatisticChart";
import type { ClusterCanvasHandle, ViewPreset } from "../components/spectral/ClusterCanvas3D";
import { ClusterScatter2D } from "../components/spectral/ClusterScatter2D";
import { attackerIds, axisLabels } from "../components/spectral/projection";
import { Mark2D } from "../components/spectral/Shapes2D";
import { hasWebGL } from "../components/spectral/webgl";
import { Button } from "../design/primitives/Button";
import { Panel } from "../design/primitives/Panel";
import { Skeleton } from "../design/primitives/Skeleton";
import { Switch } from "../design/primitives/Switch";
import { formatHash, formatRate, formatScore } from "../lib/format";
import { orderedScoreKeys, scoreField } from "../lib/scoreFields";
import { VERDICTS, VERDICT_ORDER } from "../lib/verdicts";

const ClusterCanvas3D = lazy(() => import("../components/spectral/ClusterCanvas3D"));

function Legend({ overlay }: { overlay: boolean }) {
  const colors = useChartColors();
  const colorOf = {
    ALLOW: colors.allow,
    QUARANTINE: colors.quarantine,
    BLOCK: colors.block,
    REJECT: colors.reject,
  };
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-2 text-sm" aria-label="Legend">
      {VERDICT_ORDER.map((v) => (
        <li key={v} className="flex items-center gap-2">
          <svg width="16" height="16" aria-hidden>
            <Mark2D verdict={v} x={8} y={8} r={5} fill={colorOf[v]} stroke={colors.surface} />
          </svg>
          {VERDICTS[v].label} <span className="text-xs text-ink-muted">({VERDICTS[v].shape})</span>
        </li>
      ))}
      <li className="flex items-center gap-2">
        <svg width="16" height="16" aria-hidden>
          <circle cx={8} cy={8} r={6} fill="none" stroke={colors.accent} strokeWidth={2} />
        </svg>
        Selected client
      </li>
      {overlay && (
        <li className="flex items-center gap-2">
          <svg width="16" height="16" aria-hidden>
            <circle cx={8} cy={8} r={6} fill="none" stroke={colors.text} strokeWidth={1} />
          </svg>
          Simulation ground truth: attacker
        </li>
      )}
    </ul>
  );
}

export default function SpectralPage() {
  const { sel, round, clients, source } = useRoundData();
  const [params, setParams] = useSearchParams();
  const [clientId, setClientId] = useSelectedClient();
  const search = useSelectionSearch();
  const colors = useChartColors();
  const canvas = useRef<ClusterCanvasHandle>(null);
  const [webgl] = useState(hasWebGL);

  const simulated = sel.experiment?.simulated === true;
  const projection = useProjection(sel.exp, sel.round);
  const evaluation = useEvaluation(sel.exp, sel.round, { enabled: simulated });
  const overlayAvailable = simulated && evaluation.isSuccess;
  const overlay = overlayAvailable && params.get("overlay") === "truth";
  const view2d = !webgl || params.get("view") === "2d";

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
        .join(" · ");
    },
    [byId],
  );
  const selected = clientId === null ? undefined : byId.get(clientId);
  const preset = useCallback(
    (p: ViewPreset) => {
      setParam("view", null);
      canvas.current?.view(p);
    },
    [setParam],
  );
  const exp = sel.exp ?? "";
  const rid = sel.round ?? "";

  if (sel.experiments.isSuccess && sel.experiments.data.items.length === 0) {
    return (
      <>
        <PageHeader title="Spectral" scope="round" description="Why clients were flagged." />
        <Panel>
          <EmptyState
            message="No runs yet; run the demo and its rounds appear here."
            command="make demo"
          />
        </Panel>
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Spectral"
        scope="round"
        description={
          sel.exp !== null && sel.round !== null ? (
            <span className="font-mono text-sm">
              {sel.exp} · {sel.round}
            </span>
          ) : (
            "Why clients were flagged."
          )
        }
      />
      <RunBanners experiment={sel.experiment} />
      <RoundPhaseStepper round={round.data} clients={clients.data?.items} />

      <div className="grid grid-cols-1 gap-6 min-[1280px]:grid-cols-12">
        <div className="space-y-6 min-[1280px]:col-span-5">
          <Panel title="Spectrum">
            <QueryState query={round}>
              {(d) => <EigenScreeChart result={d.result} source={source.round} />}
            </QueryState>
          </Panel>
          <Panel title="Decision statistic">
            <QueryState
              query={clients}
              empty={(d) => d.items.length === 0}
              emptyView={<EmptyState icon={Users} message="No clients in this round." />}
            >
              {(c) => (
                <QueryState query={round}>
                  {(r) => (
                    <ClientStatisticChart
                      result={r.result}
                      clients={c.items}
                      source={source.clients}
                      onSelect={(id) => {
                        setClientId(id);
                      }}
                    />
                  )}
                </QueryState>
              )}
            </QueryState>
          </Panel>
        </div>
        <div className="space-y-6 min-[1280px]:col-span-7">
          <Panel
            title="Clients in PCA space"
            description="First three principal components of the Stage 1 client matrix. Select a client for details."
            actions={
              <div className="flex flex-wrap items-center gap-1">
                {webgl && (
                  <>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        preset("reset");
                      }}
                    >
                      Reset
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        preset("top");
                      }}
                    >
                      Top
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        preset("side");
                      }}
                    >
                      Side
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-pressed={view2d}
                      onClick={() => {
                        setParam("view", view2d ? null : "2d");
                      }}
                    >
                      2D
                    </Button>
                  </>
                )}
                <Link to={{ pathname: "/clients", search }} className="px-2 text-sm">
                  View as table
                </Link>
              </div>
            }
          >
            <QueryState
              query={projection}
              empty={(d) => d.points.length === 0}
              emptyView={
                <EmptyState
                  icon={Orbit}
                  message="No projection: fewer than two clients reached Stage 1 in this round."
                />
              }
            >
              {(p) => (
                <div className="space-y-3">
                  {!webgl && (
                    <p className="text-sm text-ink-muted" role="note">
                      3D view unavailable on this device; showing PC1 by PC2.
                    </p>
                  )}
                  {view2d ? (
                    <ClusterScatter2D
                      projection={p}
                      selectedId={clientId}
                      onSelect={(id) => {
                        setClientId(id);
                      }}
                      attackers={attackers}
                      topScores={topScores}
                    />
                  ) : (
                    <Suspense fallback={<Skeleton className="h-[420px] w-full" />}>
                      <ClusterCanvas3D
                        ref={canvas}
                        projection={p}
                        colors={colors}
                        selectedId={clientId}
                        onSelect={(id) => {
                          setClientId(id);
                        }}
                        attackers={attackers}
                        topScores={topScores}
                      />
                    </Suspense>
                  )}
                  <p className="font-mono text-xs text-ink-muted">
                    {axisLabels(p).join(" · ")} ·{" "}
                    {formatRate(p.explained_variance_ratio.slice(0, 3).reduce((a, b) => a + b, 0))}{" "}
                    of variance · {p.points.length} clients
                    {p.excluded.length > 0
                      ? ` · ${String(p.excluded.length)} rejected at Stage 0 (not projected)`
                      : ""}{" "}
                    · input {formatHash(p.input_hash)}
                  </p>
                  <p className="text-xs text-ink-muted">
                    Source: <span className="font-mono">{prov.projection(exp, rid).endpoint}</span>
                  </p>
                </div>
              )}
            </QueryState>
          </Panel>
          <Panel title="Legend">
            <div className="space-y-3">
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
              ) : (
                <p className="text-xs text-ink-muted">
                  {simulated
                    ? "No ground truth recorded for this round."
                    : "Ground truth exists only for simulated runs."}
                </p>
              )}
            </div>
          </Panel>
        </div>
      </div>

      <Panel
        title="Verdict log"
        description="What the firewall decided in this round and why, excluded clients first."
        actions={
          <Link to={{ pathname: "/audit", search }} className="px-2 text-sm">
            Open audit log
          </Link>
        }
      >
        <QueryState
          query={clients}
          empty={(d) => d.items.length === 0}
          emptyView={<EmptyState icon={Users} message="No clients in this round." />}
        >
          {(c) => (
            <VerdictLog
              clients={c.items}
              onSelect={(id) => {
                setClientId(id);
              }}
            />
          )}
        </QueryState>
      </Panel>

      <ClientDrawer
        client={selected}
        open={clientId !== null}
        onClose={() => {
          setClientId(null);
        }}
        source={source.clients}
      >
        <ClientEvidence exp={sel.exp} clientId={clientId} round={sel.round} />
      </ClientDrawer>
    </>
  );
}
