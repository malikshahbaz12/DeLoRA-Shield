/** The aggregator comparison (P2-08) with an attack filter and one tab per measure. */
import { Gauge } from "lucide-react";
import { useState } from "react";

import { Panel } from "../../design/primitives/Panel";
import { Select } from "../../design/primitives/Select";
import { TabPanel, Tabs } from "../../design/primitives/Tabs";
import { attackLabel } from "../attacks/attackModel";
import { EmptyState } from "../shared/EmptyState";
import {
  ComparisonTable,
  countOf,
  type ComparisonCell,
  type ComparisonMetric,
} from "./ComparisonTable";
import { CONFIDENCE } from "./gates";

const METRICS: { value: ComparisonMetric; label: string; better: "Lower" | "Higher" }[] = [
  { value: "asr", label: "Attack success", better: "Lower" },
  { value: "recall", label: "Attackers left out", better: "Higher" },
  { value: "honest_fpr", label: "Honest clients left out", better: "Lower" },
  { value: "cta", label: "Clean accuracy", better: "Higher" },
];

export function ComparisonPanel({ cells }: { cells: readonly ComparisonCell[] }) {
  const attacks = [...new Set(cells.map((c) => c.attack))];
  const [attack, setAttack] = useState(attacks[0] ?? "");
  const [metric, setMetric] = useState<ComparisonMetric>("asr");
  const shown = cells.filter((c) => c.attack === attack);
  // Only a backdoor has a target answer, so only it has an attack success rate.
  const metrics = METRICS.filter((m) => shown.some((c) => c[m.value] !== null));
  const active = metrics.some((m) => m.value === metric) ? metric : metrics[0]?.value;
  return (
    <Panel
      title="Aggregation methods compared"
      description="Every method merges the same held-out rounds, so only the method differs."
      actions={
        attacks.length > 1 ? (
          <Select
            label="Attack"
            showLabel
            value={attack}
            onValueChange={setAttack}
            options={attacks.map((a) => ({ value: a, label: attackLabel(a) }))}
          />
        ) : undefined
      }
    >
      {active === undefined ? (
        <EmptyState
          icon={Gauge}
          message="Not measured yet; the comparison scores every method on the held-out rounds."
          command="make p2-08-compare"
        />
      ) : (
        <>
          <Tabs
            label="Measure"
            value={active}
            onValueChange={(v) => {
              setMetric(v as ComparisonMetric);
            }}
            items={metrics.map(({ value, label }) => ({ value, label }))}
          >
            {metrics.map((m) => (
              <TabPanel key={m.value} value={m.value}>
                <div className="pt-2">
                  <ComparisonTable
                    cells={shown}
                    metric={m.value}
                    caption={`${m.label} by method and attacker ratio, ${attackLabel(attack)}`}
                  />
                </div>
              </TabPanel>
            ))}
          </Tabs>
          <p className="mt-3 text-xs text-ink-muted">
            {metrics.find((m) => m.value === active)?.better} is better.{" "}
            {shown.some((c) => countOf(c, active) !== null)
              ? `The dot is the mean over the seeds, the thick line runs from the lowest to the highest seed, and the thin line is the ${CONFIDENCE} interval of the clients counted over all rounds.`
              : "The dot is the mean over the seeds and the line runs from the lowest to the highest seed."}{" "}
            One round per seed, so small differences are not evidence that one method is better.
          </p>
        </>
      )}
    </Panel>
  );
}
