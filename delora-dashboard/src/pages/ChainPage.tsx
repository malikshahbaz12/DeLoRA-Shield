/**
 * Chain and ledger (I-23, T3.8, P5-09): what a round leaves on the chain. There are two readings of
 * it, and they check each other. The bridge writes down what it sent and what the contracts said,
 * and the API hands that out (GET /chain/rounds): the ledger, round by round. The console also
 * reads the chain directly with viem: the block, the code of each contract, the current round and
 * the events of rounds and slashes. It never signs or sends a transaction.
 *
 * The page has three faces. Nothing deployed: what is missing, and how to run it here. Contracts
 * that no bridge has seen: what the chain itself says. Contracts with a bridge: the ledger. Every
 * figure was read from a chain; without one there is none. A simulated chain
 * (DELORA_CHAIN_SIMULATED=1) is watermarked wherever its settings show.
 */
import { Unplug } from "lucide-react";

import { useChainRound, useChainRounds, useChainSlashes, useChainStatus } from "../api/queries";
import { prov } from "../app/provenance";
import { useRunSelection } from "../app/useRunSelection";
import { ChainNotices } from "../components/chain/ChainNotices";
import { LedgerReadings, Readings } from "../components/chain/ChainReadings";
import { ContractList } from "../components/chain/ContractList";
import { EventsPanel } from "../components/chain/EventsPanel";
import { bridgeRuns, shownRound } from "../components/chain/ledger";
import {
  LedgerPanels,
  NoRoundsOnChain,
  NotOnChain,
  useRunWords,
} from "../components/chain/LedgerPanels";
import { LocalChainSteps } from "../components/chain/LocalChainSteps";
import type { ChainStatus } from "../components/chain/readChain";
import { RoundLife, type OnChain } from "../components/chain/RoundLife";
import { RulesOfTheContracts } from "../components/chain/RulesOfTheContracts";
import { useChainReads } from "../components/chain/useChainReads";
import { Watermark } from "../components/chain/Watermark";
import { RunBanners } from "../components/round/RunBanners";
import { Banner } from "../components/shared/Banner";
import { CopyCommand } from "../components/shared/CopyCommand";
import { EmptyState } from "../components/shared/EmptyState";
import { NotYetAvailable } from "../components/shared/NotYetAvailable";
import { QueryState } from "../components/shared/QueryState";
import { SourceLine } from "../components/shared/SourceLine";
import { PageHeader } from "../components/shell/PageHeader";
import { Display } from "../design/primitives/Display";
import { Panel } from "../design/primitives/Panel";

const EXAMPLE =
  "Six clients as an example. The chain keeps hashes and stake; the updates themselves never go there.";

function LifePanel({ on }: { on?: OnChain | undefined }) {
  return (
    <Panel title="The life of a round and of its stake" description={EXAMPLE} bodyClassName="pt-2">
      <RoundLife on={on} />
    </Panel>
  );
}

function NotDeployed() {
  return (
    <div className="space-y-5">
      <Display title="Nothing is on a chain yet" lede={EXAMPLE}>
        <div className="mt-4 border-t border-border">
          <RoundLife />
        </div>
      </Display>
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
            detail="It sends every round to the contracts and reports the Blocked clients."
          />
        </div>
        <SourceLine source={prov.chain()} />
      </Panel>
      <Panel title="Contracts">
        <ContractList />
      </Panel>
      <Panel
        title="Run the contracts on this computer"
        description="This needs Foundry, and no account, no key and no money."
      >
        <LocalChainSteps />
        <p className="mt-3 max-w-[80ch] text-sm text-ink-muted">
          This page then follows every step by itself. It never signs or sends a transaction.
        </p>
      </Panel>
    </div>
  );
}

/** Contracts, and no bridge that has seen them: only what the chain itself says. */
function OnAChain({ status: s }: { status: ChainStatus }) {
  const { url, query: reads } = useChainReads(s);
  const read = reads.data;
  return (
    <div className="space-y-6">
      {s.simulated && (
        <Banner tone="simulated" title="Chain simulation mode">
          Contract addresses and events are not from a real network. Nothing here is on any chain.
        </Banner>
      )}
      <ChainNotices status={s} reads={reads} url={url} />
      <Readings status={s} read={read} loading={reads.isLoading} url={url} />
      {!s.simulated && (
        <Panel title="Rounds">
          <EmptyState
            icon={Unplug}
            message="No bridge has seen these contracts yet, so the firewall's verdicts do not reach them."
            command="make bridge"
          />
        </Panel>
      )}
      <LifePanel
        on={s.simulated ? undefined : { round: read?.round ?? null, now: read?.now ?? 0n }}
      />
      <Panel title="Contracts">
        <div className="relative">
          <ContractList status={s} code={read?.code} />
          {s.simulated && <Watermark />}
        </div>
      </Panel>
      <EventsPanel status={s} reads={reads} url={url} />
    </div>
  );
}

const EVENTS_PX = 440;

/** Contracts with a bridge: every round of the runs that are settled on them. */
function Ledger({ status: s }: { status: ChainStatus }) {
  const sel = useRunSelection();
  const rounds = useChainRounds(null);
  const slashes = useChainSlashes();
  const { url, query: reads } = useChainReads(s);
  const items = rounds.data?.items ?? [];
  const experiments = sel.experiments.data?.items ?? [];
  const wordsOf = useRunWords(experiments, items);
  const shown = shownRound(items, sel.exp, sel.round);
  const detail = useChainRound(shown?.run_id, shown?.round_id);
  const read = reads.data;
  const waiting = items.some((r) => r.status === "open" || r.status === "queued");
  const other =
    shown !== undefined && sel.exp !== null && shown.run_id !== sel.exp ? sel.exp : null;
  return (
    <div className="space-y-6">
      <RunBanners experiment={experiments.find((e) => e.id === shown?.run_id)} />
      <ChainNotices status={s} reads={reads} url={url} bridged={s.bridge?.state === "running"} />
      {waiting && !bridgeRuns(s.bridge) && (
        <Banner
          tone="info"
          title="The bridge is not running, so the open rounds stand still."
          actions={<CopyCommand command="make bridge" />}
        />
      )}
      {other !== null && (
        <NotOnChain
          run={other}
          words={wordsOf(other)}
          attached={rounds.data?.runs.find((r) => r.run_id === other)}
          bridge={s.bridge}
        />
      )}
      {shown !== undefined ? (
        <LedgerPanels
          rounds={items}
          shown={shown}
          detail={detail}
          onSelect={(r) => {
            sel.open(r.run_id, r.round_id);
          }}
          wordsOf={wordsOf}
          bridge={s.bridge}
          explorer={s.explorer_url}
        />
      ) : (
        <Panel title="Rounds">
          <QueryState query={rounds}>
            {(d) => <NoRoundsOnChain runs={d.runs} bridge={s.bridge} />}
          </QueryState>
        </Panel>
      )}
      <LedgerReadings
        status={s}
        read={read}
        loading={reads.isLoading}
        url={url}
        rounds={rounds.data}
        slashes={slashes.data}
      />
      <Panel title="Contracts">
        <ContractList status={s} code={read?.code} />
        {s.rules != null && <RulesOfTheContracts rules={s.rules} />}
      </Panel>
      <EventsPanel status={s} reads={reads} url={url} round={detail.data} maxHeight={EVENTS_PX} />
      <LifePanel on={{ round: null, now: 0n }} />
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
        {(s) =>
          s.mode === "not_deployed" ? (
            <NotDeployed />
          ) : s.rules == null ? (
            <OnAChain status={s} />
          ) : (
            <Ledger status={s} />
          )
        }
      </QueryState>
    </>
  );
}
