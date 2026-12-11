/**
 * Read-only ABI fragments mirrored from delora-contracts/src (M5 prototype). Only events and view
 * functions: the console never signs or sends transactions.
 */
import { parseAbi } from "viem";

export const roundCoordinatorAbi = parseAbi([
  "function currentRoundId() view returns (uint256)",
  "event RoundCreated(uint256 indexed roundId, string modelVersion, uint256 commitDeadline, uint256 revealDeadline)",
  "event CommitmentRecorded(uint256 indexed roundId, address indexed client, bytes32 commitmentHash)",
  "event UpdateRevealed(uint256 indexed roundId, address indexed client, bytes32 canonicalPayloadHash, string artifactURI)",
  "event MissingRevealMarked(uint256 indexed roundId, address indexed client, uint256 cooldownUntilRound)",
  "event RoundFinalized(uint256 indexed roundId, string aggregatedModelCID)",
]);

export const slashingEngineAbi = parseAbi([
  "event AnomalyReportProposed(uint256 indexed roundId, address indexed reporter, bytes32 reportMetricsHash, uint256 disputeDeadline, uint256 maliciousCount)",
  "event AnomalyReportAppealed(uint256 indexed roundId, address indexed appellant, string reason)",
  "event AppealResolved(uint256 indexed roundId, bool appealUpheld)",
  "event SlashingFinalized(uint256 indexed roundId, uint256 totalMaliciousSlashed, uint256 totalBurnedWei, uint256 totalRedistributedWei)",
]);

/** Contract names as configured in DELORA_API_CHAIN_CONTRACTS (case-insensitive match). */
export function findContract(
  contracts: Record<string, string>,
  name: string,
): `0x${string}` | null {
  const hit = Object.entries(contracts).find(([k]) => k.toLowerCase() === name.toLowerCase());
  const addr = hit?.[1];
  return addr !== undefined && /^0x[0-9a-fA-F]{40}$/.test(addr) ? (addr as `0x${string}`) : null;
}
