/**
 * The readings above the attack monitor. With the ground truth of a simulated run: what was
 * attempted and how much of it was caught, each rate with its count. Without it, as with real
 * nodes, nobody can say who attacked: then the readings are what the firewall itself saw.
 */
import {
  formatCount,
  formatOf,
  formatRate,
  formatScore,
  formatToken,
  plural,
  tokenUnits,
} from "../../lib/format";
import { standing } from "../charts/RoundTrace";
import type { Provenance } from "../shared/ProvenanceTooltip";
import { StatStrip, StatTile } from "../shared/StatTile";
import {
  attackLabel,
  detectionWords,
  firstFlagged,
  flaggedIn,
  highestScore,
  scoreThreshold,
  type AttackRound,
  type RunAttacks,
} from "./attackModel";

interface ReadingsProps {
  data: RunAttacks;
  shown: AttackRound;
  /** Clients of the shown round; known also when no firewall judged it. */
  clients: number | null;
  source: Provenance;
  onSelectRound: (id: string) => void;
  /** Opens the rounds of the run on the chain. */
  onOpenChain: () => void;
}

/** Whether any round of the run has verdicts. */
export const wasJudged = (data: RunAttacks) => data.rounds.some((r) => r.clients.length > 0);

/** Why a round has no verdicts. */
const unjudged = (data: RunAttacks) =>
  wasJudged(data) ? "No verdicts in this round yet" : "No firewall judged this round";

/** A tile that names a round opens it, unless it is the one on screen. */
const opens = (id: string | null | undefined, { shown, onSelectRound }: ReadingsProps) =>
  id == null || id === shown.round_id
    ? {}
    : {
        onClick: () => {
          onSelectRound(id);
        },
      };

/** Only for a run whose rounds are settled on the contracts. */
function StakeTile({ data, source, onOpenChain }: ReadingsProps) {
  const { stake } = data;
  if (stake == null) return null;
  const from = Object.keys(stake.lost).length;
  return (
    <StatTile
      label="Slashed stake"
      value={formatToken(tokenUnits(stake.confiscated), "").text}
      unit="DLORA"
      source={source}
      footnote={
        from > 0
          ? `from ${plural(from, "client")}`
          : `in ${plural(stake.settled_rounds, "settled round")}`
      }
      onClick={onOpenChain}
    />
  );
}

function TruthReadings(props: ReadingsProps) {
  const { data, shown, clients, source } = props;
  const names = data.attacks.map((a) => attackLabel(a.name));
  const asleep = shown.clients.filter((c) => c.actual !== "honest" && c.attacking === false).length;
  const missing = (none: string) => (shown.clients.length === 0 ? unjudged(data) : none);
  return (
    <StatStrip label="Attackers and detection" onDisplay>
      <StatTile
        label="Attack"
        value={names.length === 0 ? "None" : names.length === 1 ? names.join("") : "Mixed"}
        source={source}
        footnote={names.length > 1 ? names.join(", ") : undefined}
      />
      <StatTile
        label="Attackers this round"
        value={formatCount(shown.attackers)}
        source={source}
        footnote={
          clients === null
            ? undefined
            : `of ${plural(clients, "client")}${asleep > 0 ? `, ${formatCount(asleep)} not attacking yet` : ""}`
        }
      />
      <StatTile
        label="Attackers caught this round"
        value={formatRate(shown.recall)}
        source={source}
        footnote={
          shown.recall_count === null
            ? missing("No attacker in this round")
            : formatOf(shown.recall_count, "attacker")
        }
      />
      <StatTile
        label="Honest clients flagged"
        value={formatRate(shown.honest_fpr)}
        source={source}
        footnote={
          shown.honest_fpr_count === null
            ? missing("No honest client in this round")
            : formatOf(shown.honest_fpr_count, "honest client")
        }
      />
      <StatTile
        label="First detection"
        value={data.first_detection_round ?? "None"}
        source={source}
        footnote={
          detectionWords(data.rounds_to_detection) ??
          (!wasJudged(data)
            ? "No firewall judged this run"
            : names.length === 0
              ? "No client attacks in this run"
              : "No attacker was caught in this run")
        }
        {...opens(data.first_detection_round, props)}
      />
      <StakeTile {...props} />
    </StatStrip>
  );
}

function FirewallReadings(props: ReadingsProps) {
  const { data, shown, clients, source } = props;
  const judged = shown.clients.length > 0;
  const flagged = flaggedIn(shown).length;
  const rejected = shown.clients.filter((c) => c.verdict === "REJECT").length;
  const top = highestScore(shown);
  const first = firstFlagged(data.rounds);
  return (
    <StatStrip label="What the firewall saw" onDisplay>
      <StatTile
        label="Clients this round"
        value={formatCount(clients)}
        source={source}
        footnote={rejected > 0 ? `${formatCount(rejected)} rejected at Stage 0` : undefined}
      />
      <StatTile
        label="Flagged this round"
        value={judged ? formatCount(flagged) : "—"}
        source={source}
        footnote={judged && clients !== null ? `of ${plural(clients, "client")}` : unjudged(data)}
      />
      <StatTile
        label="Highest score"
        value={formatScore(top?.score)}
        source={source}
        footnote={
          top === undefined
            ? judged
              ? "Stage 1 did not run in this round"
              : unjudged(data)
            : [top.client_id, standing(top.score, scoreThreshold(shown))]
                .filter((x) => x !== null)
                .join(", ")
        }
      />
      <StatTile
        label="First flagged round"
        value={first?.round_id ?? "None"}
        source={source}
        footnote={
          first === undefined
            ? wasJudged(data)
              ? "No client was flagged in this run"
              : "No firewall judged this run"
            : plural(flaggedIn(first).length, "client")
        }
        {...opens(first?.round_id, props)}
      />
      <StakeTile {...props} />
    </StatStrip>
  );
}

export function AttackReadings({ showTruth, ...props }: ReadingsProps & { showTruth: boolean }) {
  return showTruth ? <TruthReadings {...props} /> : <FirewallReadings {...props} />;
}
