/**
 * The strip on top of the Chain page. Without a bridge it says what the chain itself says: the
 * round that is open now and its phase. With one it adds up the ledger: what is settled, what was
 * slashed, and whether the bridge works.
 */
import type { ReactNode } from "react";

import type { Schemas } from "../../api/client";
import { prov } from "../../app/provenance";
import {
  formatCount,
  formatMoment,
  formatSpanS,
  formatToken,
  isoFromSeconds,
  plural,
  tokenUnits,
} from "../../lib/format";
import { CopyableHash } from "../shared/CopyableHash";
import type { Provenance } from "../shared/ProvenanceTooltip";
import { StatStrip, StatTile, type StatStatus } from "../shared/StatTile";
import { roundNow } from "./chainRound";
import type { ChainSnapshot, ChainStatus } from "./readChain";
import { Watermark } from "./Watermark";

const MODE_LABEL = {
  not_deployed: "Not deployed",
  anvil: "Anvil (local)",
  sepolia: "Arbitrum Sepolia",
  simulated: "Simulated",
} as const;

interface ReadingsProps {
  status: ChainStatus;
  read: ChainSnapshot | undefined;
  loading: boolean;
  url: string | null;
}

const rpc = (url: string | null, method: string, contract?: string): Provenance => ({
  endpoint: `${method} at ${url ?? ""}`,
  artifact: contract ?? "the chain's last block",
});

/** One line of the strip's foot: where the readings come from. */
function Foot({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-x-2">
      <dt className="text-ink-muted">{name}</dt>
      <dd className="min-w-0 break-all">{children}</dd>
    </div>
  );
}

function Feet({ status: s, read, url }: ReadingsProps) {
  const reporter = read?.reporter ?? s.reporter;
  return (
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
  );
}

function Network({ status: s }: { status: ChainStatus }) {
  return (
    <StatTile
      label="Network"
      value={MODE_LABEL[s.mode]}
      source={prov.chain()}
      footnote={s.chain_id === null ? undefined : `Chain id ${String(s.chain_id)}`}
    />
  );
}

export function Readings(props: ReadingsProps) {
  const { status: s, read, loading, url } = props;
  const { round = null, currentRoundId = null } = read ?? {};
  const now = round === null || read === undefined ? null : roundNow(round, read.now);
  return (
    <div className="relative">
      <StatStrip label="Chain" footer={<Feet {...props} />}>
        <Network status={s} />
        <StatTile
          label="Latest block"
          value={read === undefined ? "—" : read.blockNumber.toString()}
          source={rpc(url, "eth_getBlockByNumber")}
          footnote={read === undefined ? undefined : formatMoment(isoFromSeconds(read.blockTime))}
          loading={loading}
        />
        <StatTile
          label="Current round"
          value={currentRoundId === null || currentRoundId === 0n ? "—" : currentRoundId.toString()}
          source={rpc(url, "currentRoundId()", "RoundCoordinator")}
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
          source={rpc(url, "rounds(uint256)", "RoundCoordinator")}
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

/** Below this the two clocks differ by themselves. */
const MOVED_S = 60;

const BRIDGE_WORD = {
  starting: "Starting",
  running: "Running",
  chain_down: "Waiting",
  stopped: "Stopped",
} as const;

/** What the bridge does, or since when it does nothing. */
function bridgeNote(b: ChainStatus["bridge"]): { status?: StatStatus; footnote?: string } {
  if (b == null) return { footnote: "No bridge has worked here" };
  if (b.state === "chain_down")
    return { status: { kind: "warning", text: b.message ?? "The chain does not answer" } };
  if (b.state === "stopped")
    return {
      status: { kind: "warning", text: `Last heard from ${formatMoment(b.heartbeat_utc)}` },
    };
  const takes =
    b.auto_attach === "off" ? "settles the attached runs" : "settles every new run by itself";
  return { footnote: b.message ?? takes };
}

/** When the last block was made, and how far the chain's clock was moved, if it was. */
function blockTime(read: ChainSnapshot | undefined, b: ChainStatus["bridge"]): ReactNode {
  if (read === undefined) return "as the bridge read it";
  const ahead = b?.fast_forward === true ? (b.clock_offset_s ?? 0) : 0;
  return (
    <>
      {formatMoment(isoFromSeconds(read.blockTime))}
      {ahead >= MOVED_S && <span className="block">clock moved {formatSpanS(ahead)} ahead</span>}
    </>
  );
}

const amount = (dlora: string) => formatToken(tokenUnits(dlora), "").text;

export function LedgerReadings({
  rounds,
  slashes,
  ...props
}: ReadingsProps & {
  rounds: Schemas["ChainRoundPage"] | undefined;
  slashes: Schemas["ChainSlashes"] | undefined;
}) {
  const { status: s, read, loading, url } = props;
  const toGo = rounds === undefined ? 0 : rounds.total - rounds.settled;
  const block = read?.blockNumber.toString() ?? s.bridge?.block_number?.toString();
  return (
    <StatStrip label="Chain" footer={<Feet {...props} />}>
      <Network status={s} />
      <StatTile
        label="Latest block"
        value={block ?? "—"}
        source={read === undefined ? prov.chain() : rpc(url, "eth_getBlockByNumber")}
        footnote={blockTime(read, s.bridge)}
        loading={loading && block === undefined}
      />
      <StatTile
        label="Rounds settled"
        value={formatCount(rounds?.settled)}
        source={prov.chainRounds()}
        footnote={
          rounds === undefined || rounds.total === 0
            ? undefined
            : `of ${plural(rounds.total, "round")}${toGo > 0 ? `, ${formatCount(toGo)} to go` : ""}`
        }
        loading={rounds === undefined}
      />
      <StatTile
        label="Slashed stake"
        value={slashes === undefined ? "—" : amount(slashes.confiscated)}
        unit="DLORA"
        source={prov.chainSlashes()}
        footnote={
          slashes === undefined || slashes.items.length === 0
            ? "nobody has lost any stake"
            : `${amount(slashes.burned)} burned, ${amount(slashes.redistributed)} shared out`
        }
        loading={slashes === undefined}
      />
      <StatTile
        label="Bridge"
        value={s.bridge == null ? "—" : BRIDGE_WORD[s.bridge.state]}
        source={prov.chain()}
        {...bridgeNote(s.bridge)}
      />
    </StatStrip>
  );
}
