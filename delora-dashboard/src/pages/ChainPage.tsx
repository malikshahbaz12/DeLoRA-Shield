/**
 * Chain and ledger (I-23, T3.8): what a round leaves on the chain. The API reports the
 * configuration (GET /chain/status, no RPC); when contracts are configured on Anvil or Arbitrum
 * Sepolia, the console reads the chain directly with viem: the block, the code of each contract,
 * the current round and the events of rounds and slashes. It never signs or sends a transaction.
 *
 * The page has the same parts whether or not the contracts are deployed: where things stand, the
 * life of a round, the contracts, and the events or the way to a local chain. Every figure on it
 * was read from a chain; without one there is none. A simulated chain (DELORA_CHAIN_SIMULATED=1)
 * is watermarked wherever its settings show.
 */
import { Activity } from "lucide-react";
import { useRef, type ReactNode } from "react";

import { useChainStatus } from "../api/queries";
import { prov } from "../app/provenance";
import { ContractList } from "../components/chain/ContractList";
import { EventTable } from "../components/chain/EventTable";
import { LocalChainSteps } from "../components/chain/LocalChainSteps";
import type { ChainSnapshot, ChainStatus } from "../components/chain/readChain";
import { RoundLife, type OnChain } from "../components/chain/RoundLife";
import { roundNow } from "../components/chain/chainRound";
import { chainFault, useChainReads } from "../components/chain/useChainReads";
import { PageHeader } from "../components/shell/PageHeader";
import { Banner } from "../components/shared/Banner";
import { CopyableHash } from "../components/shared/CopyableHash";
import { EmptyState } from "../components/shared/EmptyState";
import { ErrorState } from "../components/shared/ErrorState";
import { NotYetAvailable } from "../components/shared/NotYetAvailable";
import type { Provenance } from "../components/shared/ProvenanceTooltip";
import { QueryState } from "../components/shared/QueryState";
import { SourceLine } from "../components/shared/SourceLine";
import { StatStrip, StatTile } from "../components/shared/StatTile";
import { Button } from "../design/primitives/Button";
import type { TableHandle } from "../design/primitives/DataTable";
import { Panel } from "../design/primitives/Panel";
import { cn } from "../lib/cn";
import { downloadText, toCsv } from "../lib/csv";
import { formatClock, formatHash, formatMoment, isoFromSeconds, plural } from "../lib/format";

const MODE_LABEL = {
  not_deployed: "Not deployed",
  anvil: "Anvil (local)",
  sepolia: "Arbitrum Sepolia",
  simulated: "Simulated",
} as const;

function Watermark() {
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute inset-0 flex items-center justify-center overflow-hidden"
    >
      <span className="-rotate-12 text-xl font-semibold text-ink opacity-10 select-none">
        SIMULATED CHAIN
      </span>
    </div>
  );
}

function LifePanel({ on }: { on?: OnChain | undefined }) {
  return (
    <Panel
      title="The life of a round and of its stake"
      description="Six clients as an example. The chain keeps hashes and stake; the updates themselves never go there."
      bodyClassName="pt-2"
    >
      <RoundLife on={on} />
    </Panel>
  );
}

function NotDeployed() {
  return (
    <div className="space-y-6">
      <Panel title="On-chain tier">
        <p className="max-w-[80ch] text-base">
          Nobody can lose a stake yet: the firewall&apos;s verdicts only decide whose update is
          merged.
        </p>
        <div className="mt-2 grid gap-x-8 lg:grid-cols-2">
          <NotYetAvailable
            feature="contracts"
            detail="No RPC endpoint and contract addresses are configured in the API."
          />
          <NotYetAvailable
            feature="bridge"
            detail="It will report the Blocked clients of a round to the contracts."
          />
        </div>
        <SourceLine source={prov.chain()} />
      </Panel>
      <LifePanel />
      <Panel title="Contracts">
        <ContractList />
      </Panel>
      <Panel
        title="Run the contracts on this computer"
        description="For a look at the live page. This needs Foundry and jq, and no account, no key and no money."
      >
        <LocalChainSteps />
        <p className="mt-3 max-w-[80ch] text-sm text-ink-muted">
          The page then reads the chain every few seconds. It never signs or sends a transaction.
        </p>
      </Panel>
    </div>
  );
}

/** One line of the strip's foot: where the readings come from. */
function Foot({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-x-2">
      <dt className="text-ink-muted">{name}</dt>
      <dd className="min-w-0 break-all">{children}</dd>
    </div>
  );
}

function Readings({
  status: s,
  read,
  loading,
  url,
}: {
  status: ChainStatus;
  read: ChainSnapshot | undefined;
  loading: boolean;
  url: string | null;
}) {
  const call = (method: string, contract?: string): Provenance => ({
    endpoint: `${method} at ${url ?? ""}`,
    artifact: contract ?? "the chain's last block",
  });
  const { round = null, currentRoundId = null } = read ?? {};
  const now = round === null || read === undefined ? null : roundNow(round, read.now);
  const reporter = read?.reporter ?? s.reporter;
  return (
    <div className="relative">
      <StatStrip
        label="Chain"
        footer={
          <dl className="flex flex-wrap items-center gap-x-8 gap-y-1 px-4 py-1 text-sm">
            <Foot name="RPC endpoint">
              <span className="font-mono">
                {url ?? (s.simulated ? "None" : "None: set VITE_CHAIN_RPC_URL")}
              </span>
            </Foot>
            <Foot name="Authorised reporter">
              {reporter === null ? "—" : <CopyableHash value={reporter} label="reporter address" />}
            </Foot>
          </dl>
        }
      >
        <StatTile
          label="Network"
          value={MODE_LABEL[s.mode]}
          source={prov.chain()}
          footnote={s.chain_id === null ? undefined : `Chain id ${String(s.chain_id)}`}
        />
        <StatTile
          label="Latest block"
          value={read === undefined ? "—" : read.blockNumber.toString()}
          source={call("eth_getBlockByNumber")}
          footnote={read === undefined ? undefined : formatMoment(isoFromSeconds(read.blockTime))}
          loading={loading}
        />
        <StatTile
          label="Current round"
          value={currentRoundId === null || currentRoundId === 0n ? "—" : currentRoundId.toString()}
          source={call("currentRoundId()", "RoundCoordinator")}
          footnote={
            read === undefined
              ? undefined
              : currentRoundId === null
                ? "RoundCoordinator did not answer"
                : currentRoundId === 0n
                  ? "No round has been opened yet"
                  : (round?.modelVersion ?? "RoundCoordinator did not answer")
          }
          loading={loading}
        />
        <StatTile
          label="Phase"
          value={round?.phase ?? "—"}
          source={call("rounds(uint256)", "RoundCoordinator")}
          footnote={
            now?.until == null ? undefined : `until ${formatMoment(isoFromSeconds(now.until))}`
          }
          loading={loading}
        />
      </StatStrip>
      {s.simulated && <Watermark />}
    </div>
  );
}

function OnAChain({ status: s }: { status: ChainStatus }) {
  const { url, query: reads } = useChainReads(s);
  const table = useRef<TableHandle>(null);
  const read = reads.data;
  const sim = s.simulated;
  const fault = reads.isError ? chainFault(reads.error) : null;
  const exportCsv = () => {
    const shown = table.current?.read();
    if (shown === undefined) return;
    const chain = String(read?.rpcChainId ?? s.chain_id);
    downloadText(`chain-${chain}-events.csv`, toCsv(shown.header, shown.rows));
  };
  return (
    <div className="space-y-6">
      {sim && (
        <Banner tone="simulated" title="Chain simulation mode">
          Contract addresses and events are not from a real network. Nothing here is on any chain.
        </Banner>
      )}
      {read !== undefined && s.chain_id !== null && read.rpcChainId !== s.chain_id && (
        <Banner tone="warning" title="Chain id mismatch">
          The RPC reports chain {read.rpcChainId}; the API is configured for {s.chain_id}.
        </Banner>
      )}
      {read?.reporter != null &&
        s.reporter !== null &&
        read.reporter.toLowerCase() !== s.reporter.toLowerCase() && (
          <Banner tone="warning" title="Another reporter">
            The SlashingEngine accepts reports from {formatHash(read.reporter)}; the API&apos;s
            settings name {formatHash(s.reporter)}.
          </Banner>
        )}
      {fault !== null && (
        <Panel bodyClassName="px-4">
          <ErrorState
            title={fault.silent ? "The chain does not answer" : "The chain could not be read"}
            error={
              new Error(
                [
                  fault.silent ? `No answer from ${url ?? ""}.` : `${url ?? ""}: ${fault.reason}`,
                  fault.silent && s.mode === "anvil"
                    ? "Is anvil running? When it stops it forgets everything, and the contracts have to be deployed again."
                    : "",
                  read === undefined
                    ? ""
                    : `The values below were read at ${formatClock(reads.dataUpdatedAt)}.`,
                ]
                  .filter((part) => part !== "")
                  .join(" "),
              )
            }
            onRetry={() => void reads.refetch()}
          />
        </Panel>
      )}
      <Readings status={s} read={read} loading={reads.isLoading} url={url} />
      <LifePanel on={sim ? undefined : { round: read?.round ?? null, now: read?.now ?? 0n }} />
      <Panel title="Contracts">
        <div className="relative">
          <ContractList status={s} code={read?.code} />
          {sim && <Watermark />}
        </div>
      </Panel>
      <Panel
        title="Recent events"
        description={
          read === undefined
            ? undefined
            : `From block ${read.fromBlock.toString()} to ${read.blockNumber.toString()}, newest first.`
        }
        actions={
          <Button size="sm" onClick={exportCsv} disabled={(read?.events.length ?? 0) === 0}>
            Export CSV
          </Button>
        }
      >
        <div className={cn("relative", sim && "min-h-20")}>
          {read === undefined ? (
            <p className="py-4 text-base text-ink-muted">
              {sim
                ? "A simulated chain has no events to read."
                : url === null
                  ? "No RPC endpoint is set, so nothing can be read from the chain."
                  : reads.isLoading
                    ? "Reading the chain…"
                    : "Chain not readable."}
            </p>
          ) : read.events.length === 0 ? (
            <EmptyState
              icon={Activity}
              message="No round or slashing events in these blocks yet."
            />
          ) : (
            <>
              <EventTable events={read.events} handle={table} />
              <p className="mt-2 text-xs text-ink-muted">
                {plural(read.events.length, "event")}, read with eth_getLogs from {url}
              </p>
            </>
          )}
          {sim && <Watermark />}
        </div>
      </Panel>
    </div>
  );
}

export default function ChainPage() {
  const status = useChainStatus();
  return (
    <>
      <PageHeader
        title="Chain and ledger"
        description="What a round leaves on the chain: hashes, reports and slashed stake. Read-only."
      />
      <QueryState query={status}>
        {(s) => (s.mode === "not_deployed" ? <NotDeployed /> : <OnAChain status={s} />)}
      </QueryState>
    </>
  );
}
