/**
 * ClientDrawer: one client's verdict and why, its scores on rulers beside every other client of
 * the round, and its evidence hashes; opened from any client table or the 3D view via ?client=.
 * The page adds the history and the audit records below (ClientEvidence).
 */
import type { ReactNode } from "react";
import { useSearchParams } from "react-router";

import type { ClientRow, Schemas } from "../../api/client";
import { useLineage } from "../../api/queries";
import { Drawer } from "../../design/primitives/Drawer";
import {
  CONFIDENCE_HELP,
  coordinationText,
  payloadInfo,
  type Attribution,
} from "../../lib/attribution";
import { cn } from "../../lib/cn";
import { formatNumber, formatRate, formatTime } from "../../lib/format";
import { reasonCode, reasonDetail, reasonSentence } from "../../lib/reasons";
import { orderedScoreKeys, scoreField } from "../../lib/scoreFields";
import { decidedBy } from "../../lib/stages";
import { verdictInfo } from "../../lib/verdicts";
import { standing } from "../charts/RoundTrace";
import { rankText, ScoreScale } from "../charts/ScoreScale";
import { clientThreshold, statisticFor } from "../charts/statistic";
import { CopyableHash } from "../shared/CopyableHash";
import { ProvenanceTooltip, type Provenance } from "../shared/ProvenanceTooltip";
import { SpectralFlag, StageCapabilityFlag, StageFlag } from "../shared/StageFlag";
import { VerdictBadge } from "../shared/VerdictBadge";

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t border-border py-4 first:border-t-0 first:pt-0 [.verdict-head+&]:border-t-0 [.verdict-head+&]:pt-0">
      <h3 className="mb-2 text-base font-semibold">{title}</h3>
      {children}
    </section>
  );
}

function SuspectedAttack({ attribution: a }: { attribution: Attribution }) {
  const rows: [string, string][] = [
    ["Coordination", coordinationText(a)],
    ...(a.ring_id !== null ? [["Ring", a.ring_id] as [string, string]] : []),
    ["First flagged", a.first_flagged_round],
    ["Confidence", formatNumber(a.confidence, 3)],
  ];
  return (
    <Section title="Suspected attack">
      <p className="text-base font-medium">{payloadInfo(a).label}</p>
      <p className="text-sm text-ink-muted">{payloadInfo(a).help}</p>
      <dl className="mt-2 space-y-1 text-sm">
        {rows.map(([k, v]) => (
          <div key={k} className="flex justify-between gap-4">
            <dt className="text-ink-muted">{k}</dt>
            <dd className="font-mono">{v}</dd>
          </div>
        ))}
      </dl>
      {a.layers.length > 0 && (
        <>
          <h4 className="mt-3 mb-1 text-xs font-medium text-ink-muted">
            Layers that drive the anomaly
          </h4>
          <ul className="space-y-1 font-mono text-xs">
            {a.layers.map((l) => (
              <li key={l.layer} className="flex justify-between gap-4">
                <span className="break-all">{l.layer}</span>
                <span>{formatRate(l.share)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      <p className="mt-2 text-xs text-ink-muted">
        An inference from the update, not proof. It does not affect the verdict. {CONFIDENCE_HELP}
      </p>
    </Section>
  );
}

/** The round the client belongs to; with it every score is shown against the other clients. */
export interface DrawerRound {
  result: Schemas["RoundResult"];
  clients: readonly ClientRow[];
}

export function Score({
  name,
  client,
  round,
  source,
  lead = false,
}: {
  name: string;
  client: ClientRow;
  round: DrawerRound | undefined;
  source: Provenance;
  /** The score the verdict rests on: larger, and with the threshold. */
  lead?: boolean;
}) {
  const f = scoreField(name);
  const read = (c: ClientRow) => (c.scores as Record<string, number | undefined>)[name];
  const value = read(client);
  if (value === undefined) return null;
  const threshold = round && lead ? clientThreshold(round.result, round.clients) : null;
  const all = round?.clients.flatMap((c) => read(c) ?? []) ?? [];
  const place = standing(value, threshold) ?? (all.length > 0 ? rankText(value, all) : null);
  return (
    <div>
      <div className="flex items-baseline justify-between gap-4">
        <span className={lead ? "text-base font-medium" : "text-base"}>{f.label}</span>
        <span
          className={cn(
            "tabular",
            lead ? "text-2xl font-medium tracking-heading" : "font-mono text-sm",
          )}
        >
          <ProvenanceTooltip source={source} plain>
            {formatNumber(value, f.decimals)}
          </ProvenanceTooltip>
        </span>
      </div>
      {round && (
        <ScoreScale
          label={f.label}
          value={value}
          others={all}
          threshold={threshold}
          verdict={client.verdict}
        />
      )}
      <p className="mt-1 text-xs text-ink-muted">
        {place !== null && <span className="text-ink">{place}. </span>}
        {f.help}
      </p>
    </div>
  );
}

/** What the verdict meant for the model. Many runs only judge updates and merge none of them. */
function VerdictMeaning({ client }: { client: ClientRow }) {
  const [params] = useSearchParams();
  const lineage = useLineage(params.get("exp"), params.get("round"));
  const merged = lineage.data?.nodes.find((n) => n.client_id === client.client_id)?.merged;
  if (client.verdict === "ALLOW" && merged === null)
    return "Passed every check this round. This round merged no update into a model.";
  if (client.verdict === "ALLOW" && merged === false)
    return "Passed every check this round, but is not in the new model.";
  return verdictInfo(client.verdict)?.help;
}

export function ClientDetails({
  client,
  source,
  round,
}: {
  client: ClientRow;
  source: Provenance;
  round?: DrawerRound | undefined;
}) {
  const lead = round && statisticFor(round.result, round.clients);
  const leadKey = lead?.perClient === true ? lead.key : null;
  const names = orderedScoreKeys(client.scores).filter((k) => k !== leadKey);
  const fired = [...client.stage0.rules, ...client.reasons];
  return (
    <>
      <section
        aria-label="Verdict"
        className="verdict-head -mx-4 -mt-4 mb-5 border-b border-border bg-surface-sunken px-4 pt-4 pb-5"
      >
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <VerdictBadge verdict={client.verdict} />
          <StageFlag label="Stage 0" state={client.stage0.passed ? "off" : "on"} />
          <SpectralFlag flagged={client.spectral_flag} />
          <StageCapabilityFlag stage="stage2" label="Temporal" flagged={client.temporal_flag} />
        </div>
        {leadKey !== null && leadKey in client.scores && (
          <div className="mt-4">
            <Score name={leadKey} client={client} round={round} source={source} lead />
          </div>
        )}
        <p className="mt-3 text-sm text-ink-muted">
          <VerdictMeaning client={client} />
        </p>
      </section>
      <Section title="Why">
        {fired.length === 0 ? (
          <p className="text-base">No rule fired for this client.</p>
        ) : (
          <ul className="space-y-2">
            {fired.map((r) => (
              <li key={r} className="text-base">
                {reasonSentence(r)}
                <span className="mt-0.5 block font-mono text-xs text-ink-muted">
                  {reasonCode(r)} {reasonDetail(r)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Section>
      {client.attribution && <SuspectedAttack attribution={client.attribution} />}
      <Section title={leadKey === null ? "Scores" : "Other scores"}>
        {Object.keys(client.scores).length === 0 ? (
          <p className="text-base">No scores: the update did not reach Stage 1.</p>
        ) : (
          <div className="space-y-4">
            {names.map((k) => (
              <Score key={k} name={k} client={client} round={round} source={source} />
            ))}
          </div>
        )}
      </Section>
      <Section title="Evidence">
        <dl className="space-y-1 text-sm">
          <div className="flex justify-between gap-4">
            <dt className="text-ink-muted">Evidence hash</dt>
            <dd>
              <CopyableHash value={client.evidence_hash} label="evidence hash" />
            </dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-ink-muted">Policy</dt>
            <dd className="flex items-center gap-2">
              <span className="font-mono">{client.policy_version}</span>
              <CopyableHash value={client.policy_hash} label="policy hash" />
            </dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-ink-muted">Decided</dt>
            <dd className="tabular" title={formatTime(client.timestamp).utc}>
              {formatTime(client.timestamp).local}
            </dd>
          </div>
        </dl>
      </Section>
    </>
  );
}

export interface ClientDrawerProps {
  client: ClientRow | undefined;
  open: boolean;
  onClose: () => void;
  source: Provenance;
  round?: DrawerRound | undefined;
  children?: ReactNode;
}

export function ClientDrawer({
  client,
  open,
  onClose,
  source,
  round,
  children,
}: ClientDrawerProps) {
  return (
    <Drawer
      open={open}
      onOpenChange={(o) => {
        if (!o) onClose();
      }}
      title={<span className="font-mono">{client?.client_id ?? "Client"}</span>}
      description={client ? decidedBy(client.stage) : "This client is not in the selected round."}
    >
      {client ? (
        <>
          <ClientDetails client={client} source={source} round={round} />
          {children}
        </>
      ) : (
        <p className="text-base text-ink-muted">No client with this id in the selected round.</p>
      )}
    </Drawer>
  );
}
