/**
 * Read-only chain queries with viem (I-23). The RPC endpoint comes from VITE_CHAIN_RPC_URL, or the
 * local Anvil default when the API reports mode "anvil". Nothing here signs or sends.
 */
import { useQuery } from "@tanstack/react-query";
import { BaseError, HttpRequestError, TimeoutError } from "viem";

import { pollEvery } from "../../api/pause";
import { keys } from "../../api/queries";
import { readChain, type ChainStatus } from "./readChain";

export type { ChainEventRow } from "./readChain";

export const LOCAL_RPC = "http://127.0.0.1:8545";

export function rpcUrlFor(status: ChainStatus): string | null {
  const env = (import.meta.env.VITE_CHAIN_RPC_URL as string | undefined) ?? "";
  if (env !== "") return env;
  return status.mode === "anvil" ? LOCAL_RPC : null;
}

/** Contract reads have no event stream of their own, so the page asks for new blocks. */
const CHAIN_POLL_MS = 5_000;

export function useChainReads(status: ChainStatus | undefined) {
  const url = status ? rpcUrlFor(status) : null;
  const live =
    status !== undefined && (status.mode === "anvil" || status.mode === "sepolia") && url !== null;
  return {
    url,
    query: useQuery({
      queryKey: [...keys.chainReads(), url, status?.contracts],
      queryFn: () => {
        if (!status || url === null) throw new Error("chain not configured");
        return readChain(status, url);
      },
      enabled: live,
      refetchInterval: pollEvery(CHAIN_POLL_MS),
      retry: false,
    }),
  };
}

/**
 * Why the chain could not be read: nobody answered at the endpoint, or the node refused a call and
 * said why. viem's own message goes on to list the whole request.
 */
export function chainFault(error: unknown): { silent: boolean; reason: string } {
  if (!(error instanceof BaseError)) {
    return { silent: false, reason: error instanceof Error ? error.message : String(error) };
  }
  const silent = error.walk(
    (e) => e instanceof TimeoutError || (e instanceof HttpRequestError && e.status === undefined),
  );
  return { silent: silent !== null, reason: error.details || error.shortMessage };
}
