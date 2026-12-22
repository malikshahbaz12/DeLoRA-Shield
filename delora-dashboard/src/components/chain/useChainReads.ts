/**
 * Read-only chain queries with viem (I-23). The RPC endpoint comes from VITE_CHAIN_RPC_URL, or the
 * local Anvil default when the API reports mode "anvil". Nothing here signs or sends.
 */
import { useQuery } from "@tanstack/react-query";
import { createPublicClient, http, type PublicClient } from "viem";

import type { Schemas } from "../../api/client";
import { pollEvery } from "../../api/pause";
import { findContract, roundCoordinatorAbi, slashingEngineAbi } from "./abi";

export type ChainStatus = Schemas["ChainStatus"];
const ANVIL_RPC = "http://127.0.0.1:8545";
const LOOKBACK_BLOCKS = 5000n;

export function rpcUrlFor(status: ChainStatus): string | null {
  const env = (import.meta.env.VITE_CHAIN_RPC_URL as string | undefined) ?? "";
  if (env !== "") return env;
  return status.mode === "anvil" ? ANVIL_RPC : null;
}

function client(url: string): PublicClient {
  return createPublicClient({ transport: http(url, { retryCount: 0, timeout: 5000 }) });
}

export interface ChainEventRow {
  key: string;
  contract: string;
  event: string;
  roundId: string | null;
  block: string;
  tx: string;
  detail: string;
}

export interface ChainSnapshot {
  rpcChainId: number;
  blockNumber: bigint;
  code: Record<string, boolean>;
  currentRoundId: bigint | null;
  events: ChainEventRow[];
  fromBlock: bigint;
}

function describe(args: Record<string, unknown>): string {
  return Object.entries(args)
    .filter(([k]) => k !== "roundId")
    .map(
      ([k, v]) =>
        `${k}=${typeof v === "bigint" ? v.toString() : typeof v === "string" ? v : JSON.stringify(v)}`,
    )
    .join(", ");
}

export async function readChain(status: ChainStatus, url: string): Promise<ChainSnapshot> {
  const c = client(url);
  const [rpcChainId, blockNumber] = await Promise.all([c.getChainId(), c.getBlockNumber()]);
  const code: Record<string, boolean> = {};
  for (const [name, address] of Object.entries(status.contracts)) {
    const bytes = /^0x[0-9a-fA-F]{40}$/.test(address)
      ? await c.getCode({ address: address as `0x${string}` })
      : undefined;
    code[name] = bytes !== undefined && bytes !== "0x";
  }
  const coordinator = findContract(status.contracts, "RoundCoordinator");
  const slasher = findContract(status.contracts, "SlashingEngine");
  const fromBlock = blockNumber > LOOKBACK_BLOCKS ? blockNumber - LOOKBACK_BLOCKS : 0n;
  const currentRoundId =
    coordinator && code.RoundCoordinator !== false
      ? await c
          .readContract({
            address: coordinator,
            abi: roundCoordinatorAbi,
            functionName: "currentRoundId",
          })
          .catch(() => null)
      : null;
  const logs = [
    ...(coordinator
      ? (
          await c.getContractEvents({ address: coordinator, abi: roundCoordinatorAbi, fromBlock })
        ).map((l) => ({ l, contract: "RoundCoordinator" }))
      : []),
    ...(slasher
      ? (await c.getContractEvents({ address: slasher, abi: slashingEngineAbi, fromBlock })).map(
          (l) => ({ l, contract: "SlashingEngine" }),
        )
      : []),
  ];
  const events = logs
    .map(({ l, contract }) => {
      const args = l.args as Record<string, unknown>;
      const roundId = args.roundId;
      return {
        key: `${l.transactionHash}:${String(l.logIndex)}`,
        contract,
        event: l.eventName,
        roundId: typeof roundId === "bigint" ? roundId.toString() : null,
        block: l.blockNumber.toString(),
        tx: l.transactionHash,
        detail: describe(args),
      };
    })
    .sort((a, b) => Number(BigInt(b.block) - BigInt(a.block)));
  return { rpcChainId, blockNumber, code, currentRoundId, events, fromBlock };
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
      queryKey: ["chain-reads", url, status?.contracts],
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
