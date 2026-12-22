/**
 * Slider: one whole number out of a small range, such as the round on view. The native control, so
 * the arrow keys, Home and End work and screen readers know it; only its drawing is ours.
 *
 *   <Slider label="Viewing round" value={3} min={0} max={5} onChange={setRound}
 *     valueText="round 3 of 5" />
 */
import { cn } from "../../lib/cn";

export function Slider({
  label,
  value,
  min,
  max,
  onChange,
  valueText,
  className,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  onChange: (value: number) => void;
  /** The value in words, e.g. "round 3 of 5". */
  valueText?: string;
  className?: string;
}) {
  return (
    <input
      type="range"
      min={min}
      max={max}
      step={1}
      value={value}
      aria-label={label}
      aria-valuetext={valueText}
      onChange={(e) => {
        onChange(Number(e.target.value));
      }}
      className={cn(
        "h-4 cursor-pointer appearance-none rounded-sm bg-transparent",
        "[&::-webkit-slider-runnable-track]:h-0.5 [&::-webkit-slider-runnable-track]:bg-ink-subtle",
        "[&::-webkit-slider-thumb]:-mt-[7px] [&::-webkit-slider-thumb]:size-4 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:border-2 [&::-webkit-slider-thumb]:border-surface [&::-webkit-slider-thumb]:bg-accent",
        "[&::-moz-range-track]:h-0.5 [&::-moz-range-track]:bg-ink-subtle",
        "[&::-moz-range-thumb]:size-3 [&::-moz-range-thumb]:rounded-full [&::-moz-range-thumb]:border-2 [&::-moz-range-thumb]:border-surface [&::-moz-range-thumb]:bg-accent",
        className,
      )}
    />
  );
}
