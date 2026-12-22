/**
 * Chain and ledger (I-23): read-only view of the on-chain tier (M5). The API reports the
 * configuration (GET /chain/status, no RPC); when contracts are configured on Anvil or Arbitrum
 * Sepolia, the console reads the chain directly with viem: block height, contract code, current
 * round and recent round/slashing events. It never signs or sends a transaction.
 * A simulated chain (DELORA_CHAIN_SIMULATED=1) is watermarked on every view.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { Activity, CircleCheck, CircleX, FileCode } from "lucide-react";

import { useChainStatus } from "../api/queries";
import { prov } from "../app/provenance";
import { ChainRoundTrack } from "../components/chain/ChainRoundTrack";
import { useChainReads, type ChainEventRow } from "../components/chain/useChainReads";
import { PageHeader } from "../components/shell/PageHeader";
import { Banner } from "../components/shared/Banner";
import { CopyableHash } from "../components/shared/CopyableHash";
import { CopyCommand } from "../components/shared/CopyCommand";
import { EmptyState } from "../components/shared/EmptyState";
import { ErrorState } from "../components/shared/ErrorState";
import { NotYetAvailable } from "../components/shared/NotYetAvailable";
import { ProvenanceTooltip } from "../components/shared/ProvenanceTooltip";
import { QueryState } from "../components/shared/QueryState";
import { SourceLine } from "../components/shared/SourceLine";
import { DataTable } from "../design/primitives/DataTable";
import { Panel } from "../design/primitives/Panel";
import { Skeleton } from "../design/primitives/Skeleton";
import { formatCount, formatHash } from "../lib/format";

const MODE_LABEL = {
  not_deployed: "Not deployed",
  anvil: "Anvil (local)",
  sepolia: "Arbitrum Sepolia",
  simulated: "Simulated",
} as const;

const col = createColumnHelper<ChainEventRow>();
const eventColumns = [
  col.accessor("block", { header: "Block", meta: { numeric: true } }),
  col.accessor("contract", { header: "Contract" }),
  col.accessor("event", { header: "Event", meta: { mono: true } }),
  col.accessor("roundId", {
    header: "Round",
    meta: { numeric: true },
    cell: (c) => c.getValue() ?? "—",
  }),
  col.accessor("detail", {
    header: "Fields",
    meta: { mono: true },
    enableSorting: false,
    cell: (c) => <span className="text-xs">{c.getValue() || "—"}</span>,
  }),
  col.accessor("tx", {
    header: "Transaction",
    meta: { mono: true },
    enableSorting: false,
    cell: (c) => formatHash(c.getValue()),
  }),
];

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

export default function ChainPage() {
  const status = useChainStatus();
  const { url, query: reads } = useChainReads(status.data);
  return (
    <>
      <PageHeader
        title="Chain and ledger"
        description="On-chain round coordination, commitments and slashing (M5). Read-only."
      />
      <QueryState query={status}>
        {(s) => {
          if (s.mode === "not_deployed") {
            return (
              <Panel title="On-chain tier">
                <NotYetAvailable
                  feature="contracts"
                  detail="No RPC endpoint and contract addresses are configured in the API."
                />
                <div className="border-y border-border py-5">
                  <ChainRoundTrack />
                </div>
                <div className="mt-4 max-w-3xl space-y-3 text-sm">
                  <p>
                    When the M5 contracts are deployed, this page shows the chain's block height,
                    the RoundCoordinator's current round, commitments, reveals, finalised rounds and
                    slashing reports, read directly from the chain.
                  </p>
                  <p className="text-ink-muted">
                    To point the console at a local Anvil deployment, start the API with:
                  </p>
                  <CopyCommand
                    command={
                      'DELORA_API_CHAIN_RPC_URL=http://127.0.0.1:8545 DELORA_API_CHAIN_ID=31337 DELORA_API_CHAIN_CONTRACTS=\'{"RoundCoordinator":"0x…","SlashingEngine":"0x…"}\' make api'
                    }
                  />
                  <SourceLine source={prov.chain()} />
                </div>
              </Panel>
            );
          }
          const sim = s.simulated;
          return (
            <div className="space-y-6">
              {sim && (
                <Banner tone="simulated" title="Chain simulation mode">
                  Contract addresses and events are not from a real network. Nothing here is on any
                  chain.
                </Banner>
              )}
              <Panel title="Network">
                <div className="relative">
                  {sim && <Watermark />}
                  <dl className="grid grid-cols-1 gap-x-6 gap-y-3 text-sm sm:grid-cols-2 xl:grid-cols-4">
                    <div>
                      <dt className="text-ink-muted">Mode</dt>
                      <dd className="font-medium">{MODE_LABEL[s.mode]}</dd>
                    </div>
                    <div>
                      <dt className="text-ink-muted">Configured chain id</dt>
                      <dd className="font-mono">{s.chain_id ?? "—"}</dd>
                    </div>
                    <div>
                      <dt className="text-ink-muted">Latest block</dt>
                      <dd className="font-mono">
                        {reads.data ? (
                          <ProvenanceTooltip
                            source={{
                              endpoint: `eth_blockNumber at ${url ?? ""}`,
                              artifact: "chain",
                            }}
                          >
                            {reads.data.blockNumber.toString()}
                          </ProvenanceTooltip>
                        ) : reads.isPending && !sim ? (
                          <Skeleton className="h-5 w-16" />
                        ) : (
                          "—"
                        )}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-ink-muted">Current round (RoundCoordinator)</dt>
                      <dd className="font-mono">
                        {reads.data?.currentRoundId != null
                          ? reads.data.currentRoundId.toString()
                          : "—"}
                      </dd>
                    </div>
                    <div className="sm:col-span-2">
                      <dt className="text-ink-muted">RPC endpoint</dt>
                      <dd className="font-mono break-all">
                        {url ?? "None: set VITE_CHAIN_RPC_URL"}
                      </dd>
                    </div>
                    <div className="sm:col-span-2">
                      <dt className="text-ink-muted">Authorised reporter</dt>
                      <dd>
                        {s.reporter !== null ? (
                          <CopyableHash value={s.reporter} label="reporter address" />
                        ) : (
                          "—"
                        )}
                      </dd>
                    </div>
                  </dl>
                  {reads.data && s.chain_id !== null && reads.data.rpcChainId !== s.chain_id && (
                    <div className="mt-3">
                      <Banner tone="warning" title="Chain id mismatch">
                        The RPC reports chain {reads.data.rpcChainId}; the API is configured for{" "}
                        {s.chain_id}.
                      </Banner>
                    </div>
                  )}
                  {reads.isError && (
                    <div className="mt-3">
                      <ErrorState error={reads.error} onRetry={() => void reads.refetch()} />
                    </div>
                  )}
                </div>
              </Panel>
              <Panel title="Contracts">
                <div className="relative">
                  {sim && <Watermark />}
                  {Object.keys(s.contracts).length === 0 ? (
                    <EmptyState icon={FileCode} message="No contract addresses are configured." />
                  ) : (
                    <ul className="divide-y divide-border text-sm">
                      {Object.entries(s.contracts).map(([name, address]) => {
                        const has = reads.data?.code[name];
                        return (
                          <li
                            key={name}
                            className="flex flex-wrap items-center justify-between gap-3 py-2"
                          >
                            <span className="font-medium">{name}</span>
                            <span className="flex items-center gap-4">
                              <CopyableHash value={address} label={`${name} address`} />
                              {has === undefined ? (
                                <span className="text-ink-muted">
                                  {sim ? "Not on any chain" : "Not checked"}
                                </span>
                              ) : has ? (
                                <span className="inline-flex items-center gap-1 text-allow">
                                  <CircleCheck aria-hidden className="size-4" />
                                  Code deployed
                                </span>
                              ) : (
                                <span className="inline-flex items-center gap-1 text-block">
                                  <CircleX aria-hidden className="size-4" />
                                  No code at this address
                                </span>
                              )}
                              {s.explorer_url !== null && (
                                <a
                                  href={`${s.explorer_url}/address/${address}`}
                                  target="_blank"
                                  rel="noreferrer"
                                >
                                  Explorer
                                </a>
                              )}
                            </span>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
              </Panel>
              <Panel
                title="Recent events"
                description={
                  reads.data
                    ? `From block ${reads.data.fromBlock.toString()} to ${reads.data.blockNumber.toString()}.`
                    : undefined
                }
                bodyClassName="p-0"
              >
                <div className="relative p-4 pt-2">
                  {sim && <Watermark />}
                  {reads.data ? (
                    reads.data.events.length === 0 ? (
                      <EmptyState
                        icon={Activity}
                        message="No round or slashing events in this block range yet; they start in M5."
                      />
                    ) : (
                      <>
                        <DataTable
                          className="-mx-4"
                          label="Chain events"
                          data={reads.data.events}
                          columns={eventColumns}
                          getRowId={(e) => e.key}
                          density="compact"
                        />
                        <p className="mt-2 text-xs text-ink-muted">
                          {formatCount(reads.data.events.length)}{" "}
                          {reads.data.events.length === 1 ? "event" : "events"}, read with
                          eth_getLogs from {url}
                        </p>
                      </>
                    )
                  ) : (
                    <p className="py-4 text-sm text-ink-muted">
                      {sim
                        ? "A simulated chain has no events to read."
                        : reads.isPending
                          ? "Reading the chain…"
                          : "Chain not readable."}
                    </p>
                  )}
                </div>
              </Panel>
            </div>
          );
        }}
      </QueryState>
    </>
  );
}
