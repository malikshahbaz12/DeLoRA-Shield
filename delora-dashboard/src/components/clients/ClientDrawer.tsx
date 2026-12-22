/**
 * ClientDrawer: one client's verdict, flags, scores with explanations, reasons as plain
 * sentences, and evidence hashes; opened from any client table or the 3D view via ?client=.
 * I-20 adds the history chart and audit records.
 */
import type { ReactNode } from "react";

import type { ClientRow } from "../../api/client";
import { Drawer } from "../../design/primitives/Drawer";
import {
  CONFIDENCE_HELP,
  coordinationText,
  payloadInfo,
  type Attribution,
} from "../../lib/attribution";
import { formatNumber, formatRate, formatTime } from "../../lib/format";
import { reasonCode, reasonDetail, reasonSentence } from "../../lib/reasons";
import { orderedScoreKeys, scoreField } from "../../lib/scoreFields";
import { verdictInfo } from "../../lib/verdicts";
import { CopyableHash } from "../shared/CopyableHash";
import { ProvenanceTooltip, type Provenance } from "../shared/ProvenanceTooltip";
import { StageCapabilityFlag, StageFlag } from "../shared/StageFlag";
import { VerdictBadge } from "../shared/VerdictBadge";

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mb-5">
      <h3 className="mb-2 text-sm font-semibold text-ink-muted">{title}</h3>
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

export function ClientDetails({ client, source }: { client: ClientRow; source: Provenance }) {
  const scores = client.scores as Record<string, number>;
  return (
    <>
      <Section title="Verdict">
        <div className="flex flex-wrap items-center gap-3">
          <VerdictBadge verdict={client.verdict} />
          <span className="text-sm text-ink-muted">{verdictInfo(client.verdict)?.help}</span>
        </div>
        <div className="mt-2 flex flex-wrap gap-4">
          <StageFlag label="Stage 0" state={client.stage0.passed ? "off" : "on"} />
          <StageFlag label="Spectral" state={client.spectral_flag === true ? "on" : "off"} />
          <StageCapabilityFlag stage="stage2" label="Temporal" flagged={client.temporal_flag} />
        </div>
      </Section>
      {client.attribution && <SuspectedAttack attribution={client.attribution} />}
      <Section title="Scores">
        {Object.keys(scores).length === 0 ? (
          <p className="text-sm text-ink-muted">No scores: the update did not reach Stage 1.</p>
        ) : (
          <dl className="divide-y divide-border">
            {orderedScoreKeys(scores).map((k) => {
              const f = scoreField(k);
              return (
                <div key={k} className="flex items-start justify-between gap-4 py-1.5">
                  <dt className="min-w-0">
                    <span className="text-base">{f.label}</span>
                    <span className="block text-xs text-ink-muted">{f.help}</span>
                  </dt>
                  <dd className="shrink-0 font-mono text-sm tabular">
                    <ProvenanceTooltip source={source}>
                      {formatNumber(scores[k], f.decimals)}
                    </ProvenanceTooltip>
                  </dd>
                </div>
              );
            })}
          </dl>
        )}
      </Section>
      <Section title="Why">
        {client.reasons.length === 0 && client.stage0.rules.length === 0 ? (
          <p className="text-sm text-ink-muted">No rule fired for this client.</p>
        ) : (
          <ul className="space-y-2">
            {[...client.stage0.rules, ...client.reasons].map((r) => (
              <li key={r} className="text-base">
                {reasonSentence(r)}
                <span className="block font-mono text-xs text-ink-muted">
                  {reasonCode(r)} {reasonDetail(r)}
                </span>
              </li>
            ))}
          </ul>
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
            <dd className="font-mono" title={formatTime(client.timestamp).utc}>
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
  children?: ReactNode;
}

export function ClientDrawer({ client, open, onClose, source, children }: ClientDrawerProps) {
  return (
    <Drawer
      open={open}
      onOpenChange={(o) => {
        if (!o) onClose();
      }}
      title={<span className="font-mono">{client?.client_id ?? "Client"}</span>}
      description={
        client ? `Stage reached: ${client.stage}` : "This client is not in the selected round."
      }
    >
      {client ? (
        <>
          <ClientDetails client={client} source={source} />
          {children}
        </>
      ) : (
        <p className="text-base text-ink-muted">No client with this id in the selected round.</p>
      )}
    </Drawer>
  );
}
