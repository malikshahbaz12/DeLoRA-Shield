/**
 * RoundOnChain: one round as the contracts have it. What happened or what it waits for, in one
 * sentence; the strands of its clients; the evidence behind the report; and a step that the bridge
 * could not do, with the way to go on.
 *
 * The evidence is checked here and not taken on trust: the browser works out the hash of the
 * verdict table itself and holds it against the one in the report.
 */
import { CircleAlert, CircleCheck, Download } from "lucide-react";
import { useMemo, type ReactNode } from "react";
import { keccak256, toBytes } from "viem";

import { Button } from "../../design/primitives/Button";
import { cn } from "../../lib/cn";
import { downloadText } from "../../lib/csv";
import { formatCount } from "../../lib/format";
import { CopyableHash } from "../shared/CopyableHash";
import { CopyCommand } from "../shared/CopyCommand";
import { bridgeRuns, ledgerNow, type Bridge, type LedgerDetail } from "./ledger";
import { MarksKey } from "./marks";
import { StrandTable } from "./StrandTable";
import { useChainClock } from "./useChainClock";

/** Whether the table still is the one whose hash the chain holds, from the seal of the round, from
 *  the report or from both; null when it holds none. */
export function checkEvidence({
  table,
  table_hash,
  reported_hash,
  sealed_hash,
}: LedgerDetail["evidence"]) {
  const worked = keccak256(toBytes(table));
  const onChain = [sealed_hash, reported_hash].filter((h) => h !== null);
  return {
    worked,
    fits:
      onChain.length === 0
        ? null
        : [...onChain, table_hash].every((h) => h.toLowerCase() === worked),
  };
}

function Fact({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-ink-muted">{name}</dt>
      <dd className="min-w-0 text-sm break-words">{children}</dd>
    </div>
  );
}

function Evidence({ round }: { round: LedgerDetail }) {
  const { table, reported_hash: reported, sealed_hash: sealed } = round.evidence;
  const { worked, fits } = useMemo(() => checkEvidence(round.evidence), [round.evidence]);
  const gas = round.steps.reduce((sum, s) => sum + (s.gas_used ?? 0), 0);
  const sent = round.steps.filter((s) => s.tx_hash !== null).length;
  const onRecord = [sealed !== null && "sealed", reported !== null && "reported"]
    .filter((word) => word !== false)
    .join(" and ");
  return (
    <section aria-label="Evidence" className="space-y-3 bg-surface-sunken px-6 py-4">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
        <div className="min-w-0 flex-1 basis-72">
          <h3 className="text-base font-medium">Evidence</h3>
          <p className="max-w-[80ch] text-sm text-ink-muted">
            The verdicts of the round are kept as one table, and{" "}
            {sealed === null
              ? "a report carries the hash of it."
              : "the chain got the hash of it before anything else was done with them."}{" "}
            A table that was changed later no longer fits.
          </p>
        </div>
        <Button
          size="sm"
          onClick={() => {
            downloadText(
              `verdicts-${round.run_id}-${round.round_id}.json`,
              table,
              "application/json",
            );
          }}
        >
          <Download aria-hidden className="size-4" />
          Verdict table
        </Button>
      </div>
      <dl
        className={cn(
          "grid gap-x-6 gap-y-2 sm:grid-cols-2",
          sealed === null ? "lg:grid-cols-4" : "lg:grid-cols-3",
        )}
      >
        <Fact name="Hash of the table, worked out here">
          <CopyableHash value={worked} label="hash of the verdict table" />
        </Fact>
        {sealed !== null && (
          <Fact name="Hash sealed on the chain">
            <CopyableHash value={sealed} label="hash sealed on the chain" />
          </Fact>
        )}
        <Fact name="Hash in the report">
          {reported === null ? (
            <span className="text-ink-muted">No report</span>
          ) : (
            <CopyableHash value={reported} label="hash in the report" />
          )}
        </Fact>
        <Fact name="Transactions">
          <span className="tabular">{formatCount(sent)}</span>
        </Fact>
        <Fact name="Gas used">
          <span className="tabular">{formatCount(gas)}</span>
        </Fact>
      </dl>
      {fits === null ? (
        <p className="text-sm text-ink-muted">
          Nobody was reported in this round, so the chain does not hold the hash of its table.
        </p>
      ) : fits ? (
        <p className="flex items-center gap-1.5 text-sm">
          <CircleCheck aria-hidden className="size-4 shrink-0 text-allow" />
          The table is the one that was {onRecord}.
        </p>
      ) : (
        <p role="alert" className="flex items-center gap-1.5 text-sm font-medium text-block">
          <CircleAlert aria-hidden className="size-4 shrink-0" />
          The table is not the one that was {onRecord}. It was changed after the{" "}
          {sealed === null ? "report" : "seal"}.
        </p>
      )}
    </section>
  );
}

/** Who judged the round again before it could be reported (ADR-026). */
function Votes({ votes }: { votes: NonNullable<LedgerDetail["votes"]> }) {
  const signed = votes.items.filter((v) => v.agrees).length;
  return (
    <section aria-label="Validators" className="space-y-2 border-t border-border px-6 py-4 text-sm">
      <h3 className="text-base font-medium">Validators</h3>
      <p className="max-w-[80ch] text-ink-muted">
        Each judged the round again on a computer of its own. A report needs{" "}
        <span className="tabular">{formatCount(votes.needed)}</span> signatures and has{" "}
        <span className="tabular">{formatCount(signed)}</span>
        {votes.open ? "; it waits for the others." : "."}
      </p>
      <ul className="space-y-1">
        {votes.items.map((v) => (
          <li key={v.address} className="flex flex-wrap items-center gap-x-2">
            {v.agrees ? (
              <CircleCheck aria-hidden className="size-4 shrink-0 text-allow" />
            ) : (
              <CircleAlert aria-hidden className="size-4 shrink-0 text-block" />
            )}
            <span className="font-medium">{v.validator}</span>
            <span>{v.agrees ? "signed" : `refused: ${v.note}`}</span>
            <CopyableHash value={v.address} label={`address of ${v.validator}`} />
          </li>
        ))}
      </ul>
    </section>
  );
}

/** The steps that the bridge gave up, and the command that lets it try again. A round that is over
 *  ended without them: nothing is left to do. */
function Stopped({ round }: { round: LedgerDetail }) {
  const failed = round.steps.filter((s) => s.status === "failed");
  if (round.status !== "failed" && failed.length === 0) return null;
  return (
    <section
      aria-label="What went wrong"
      className="space-y-2 border-t border-border bg-quarantine-bg px-4 py-3 text-sm"
    >
      <h3 className="flex items-center gap-1.5 font-medium">
        <CircleAlert aria-hidden className="size-4 text-quarantine" />
        {round.status === "failed" ? "The bridge stopped here" : "The bridge gave up these steps"}
      </h3>
      <ul className="space-y-1">
        {failed.map((s) => (
          <li key={s.id}>
            <span className="font-mono">{s.step}</span>
            {s.client_id !== null && <span className="font-mono"> {s.client_id}</span>}:{" "}
            {s.error ?? "no reason given"}
          </li>
        ))}
        {failed.length === 0 && round.error !== null && <li>{round.error}</li>}
      </ul>
      {round.status === "settled" ? (
        <p>The round ended without them.</p>
      ) : (
        <>
          <p>Once the cause is gone, let it try again:</p>
          <CopyCommand command={`delora-bridge retry --run ${round.run_id}`} />
        </>
      )}
    </section>
  );
}

export function RoundOnChain({
  round,
  bridge,
  explorer,
  clientHref,
}: {
  round: LedgerDetail;
  bridge: Bridge | null | undefined;
  explorer: string | null;
  clientHref: (client: string) => string;
}) {
  const now = useChainClock(bridge, round.status === "open");
  const { text, left } = ledgerNow(round, now);
  return (
    <div>
      <p className="px-6 pt-1 pb-4 text-base">
        {text}
        {left !== null && (
          <>
            {" "}
            <span role="timer" className="font-medium tabular">
              {left}
            </span>
            .
            {bridge?.fast_forward === true && bridgeRuns(bridge) && (
              <span className="text-ink-muted">
                {" "}
                This is a local chain: the bridge moves its clock forward instead of waiting.
              </span>
            )}
          </>
        )}
      </p>
      <StrandTable round={round} now={now} explorer={explorer} clientHref={clientHref} />
      <MarksKey framed={false} />
      <p className="px-6 pb-3 text-xs text-ink-muted">
        {round.own_wallets
          ? "Every node signs with its own wallet. The bridge opens and closes the rounds."
          : "The bridge signs for every client, because this lab keeps all wallets in one place."}
      </p>
      {round.votes !== null && <Votes votes={round.votes} />}
      <Stopped round={round} />
      <div className="border-t border-border">
        <Evidence round={round} />
      </div>
    </div>
  );
}
