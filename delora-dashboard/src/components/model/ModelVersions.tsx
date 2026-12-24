/**
 * ModelVersions: the model from round to round. The line begins at the open-source model with the
 * adapter the run started from; every round adds one state. A solid mark made a new model, a
 * crossed one only judged. A click shows that round.
 */
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";
import { formatHash, formatRate } from "../../lib/format";
import { Station } from "../shared/Station";
import { mergedText, type Lineage } from "./lineageText";

function Measured({ cta, asr }: { cta: number | null; asr: number | null }) {
  if (cta === null && asr === null) return null;
  return (
    <>
      {cta !== null && <span className="block">accuracy {formatRate(cta)}</span>}
      {asr !== null && <span className="block">attack success {formatRate(asr)}</span>}
    </>
  );
}

function State({
  mark,
  first,
  children,
}: {
  mark: ReactNode;
  first: boolean;
  children: ReactNode;
}) {
  return (
    <>
      <span aria-hidden className="relative flex h-4 items-center">
        <span
          className={cn(
            "absolute top-1/2 right-0 border-t border-border-strong",
            first ? "left-4" : "left-4",
          )}
        />
        {!first && <span className="absolute top-1/2 -left-3 w-3 border-t border-border-strong" />}
        {mark}
      </span>
      {children}
    </>
  );
}

const CELL = "block w-40 shrink-0 px-3 py-3 text-left text-sm";

export function ModelVersions({
  lineage: l,
  onSelect,
}: {
  lineage: Lineage;
  onSelect: (round: string) => void;
}) {
  const start = l.steps[0]?.started_from ?? null;
  return (
    <ol aria-label="Model versions" className="flex overflow-x-auto pb-1" tabIndex={-1}>
      <li className={CELL}>
        <State first mark={<Station state="done" />}>
          <span className="mt-2 block font-medium">Start</span>
          <span className="block font-mono text-xs text-ink-muted" title={start?.content_sha256}>
            {start === null ? "not recorded" : formatHash(start.content_sha256)}
          </span>
          <span className="mt-1 block text-xs text-ink-muted">
            <span className="block">{l.model?.name ?? "generated updates"}</span>
            <Measured cta={l.start_cta} asr={l.start_asr} />
          </span>
        </State>
      </li>
      {l.steps.map((s) => {
        const here = s.round_id === l.round_id;
        return (
          <li key={s.round_id} className="shrink-0">
            <button
              type="button"
              aria-pressed={here}
              onClick={() => {
                onSelect(s.round_id);
              }}
              className={cn(
                CELL,
                "h-full rounded-sm focus-visible:outline-offset-[-2px]",
                here ? "bg-accent-weak" : "hover:bg-surface-sunken",
              )}
            >
              <State
                first={false}
                mark={<Station state={s.merge === "none" ? "skipped" : "done"} />}
              >
                <span className="mt-2 block font-mono font-medium">{s.round_id}</span>
                <span
                  className="block font-mono text-xs text-ink-muted"
                  title={s.made?.content_sha256}
                >
                  {s.made === null
                    ? s.merge === "none"
                      ? "no new model"
                      : "not saved"
                    : formatHash(s.made.content_sha256)}
                </span>
                <span className="mt-1 block text-xs text-ink-muted">
                  <span className="block">{mergedText(s)}</span>
                  <Measured cta={s.cta} asr={s.asr} />
                </span>
              </State>
            </button>
          </li>
        );
      })}
    </ol>
  );
}
