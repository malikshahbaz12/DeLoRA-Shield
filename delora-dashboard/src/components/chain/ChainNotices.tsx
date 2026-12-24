/**
 * What is wrong between the console, the API's settings and the chain: another chain id, another
 * reporter, or a chain that does not answer. Nothing when all three agree.
 */
import type { UseQueryResult } from "@tanstack/react-query";

import { Panel } from "../../design/primitives/Panel";
import { formatClock, formatHash } from "../../lib/format";
import { Banner } from "../shared/Banner";
import { ErrorState } from "../shared/ErrorState";
import type { ChainSnapshot, ChainStatus } from "./readChain";
import { chainFault } from "./useChainReads";

export function ChainNotices({
  status: s,
  reads,
  url,
  bridged = false,
}: {
  status: ChainStatus;
  reads: UseQueryResult<ChainSnapshot>;
  url: string | null;
  /** The page has the bridge's record, and the bridge reads the chain. */
  bridged?: boolean;
}) {
  const read = reads.data;
  const fault = reads.isError ? chainFault(reads.error) : null;
  return (
    <>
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
      {fault?.silent === true && bridged && (
        // The endpoint of a server is often not open to its visitors: nothing is wrong then.
        <Banner tone="info" title="This browser does not reach the chain.">
          No answer from {url}. The bridge does, and the rounds and events below are its record.
        </Banner>
      )}
      {fault !== null && !(fault.silent && bridged) && (
        <Panel bodyClassName="px-4">
          <ErrorState
            title={fault.silent ? "The chain does not answer" : "The chain could not be read"}
            error={
              new Error(
                [
                  fault.silent ? `No answer from ${url ?? ""}.` : `${url ?? ""}: ${fault.reason}`,
                  fault.silent && s.mode === "anvil"
                    ? "Is the local chain running? The command make chain starts it."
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
    </>
  );
}
