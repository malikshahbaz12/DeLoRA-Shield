/**
 * The project's mark: five bars of a spectrum whose ends form a shield. The fourth bar is cut
 * where the threshold line crosses it: the update the firewall took out. Drawn in code and in the
 * text colour (the accent is reserved for selection, focus, links and the primary button), on a
 * 19 x 20 px grid; use heights of 20, 40 or 60 px so that the bars stay sharp.
 *
 *   <Mark />                  -> 20 px, decorative
 *   <Wordmark size="lg" />    -> the mark and the name, 40 px
 */
import { cn } from "../../lib/cn";

export const MARK_WIDTH = 19;
export const MARK_HEIGHT = 20;
/** The piece over the line: what the firewall took out. */
export const MARK_CUT = "M12 0H15V5H12Z";
export const MARK_REST =
  "M0 0H3V15.1L0 11.4Z M4 0H7V18.4L4 16.1Z M8 0H11V19.1L9.5 20L8 19.1Z " +
  "M12 7H15V16.1L12 18.4Z M16 0H19V11.4L16 15.1Z";
export const MARK_PATH = `${MARK_REST} ${MARK_CUT}`;

export function Mark({ height = MARK_HEIGHT, className }: { height?: number; className?: string }) {
  return (
    <svg
      aria-hidden
      viewBox={`0 0 ${String(MARK_WIDTH)} ${String(MARK_HEIGHT)}`}
      width={(height * MARK_WIDTH) / MARK_HEIGHT}
      height={height}
      className={cn("shrink-0", className)}
    >
      <path d={MARK_REST} fill="currentColor" />
      <path d={MARK_CUT} className="fill-quarantine" />
    </svg>
  );
}

/** The mark with the name beside it. Read as one word by a screen reader. */
export function Wordmark({ size = "sm" }: { size?: "sm" | "lg" }) {
  return (
    <span
      className={cn(
        "inline-flex items-center text-ink",
        size === "sm" ? "gap-2 text-md" : "gap-3 text-xl",
      )}
    >
      <Mark height={size === "sm" ? MARK_HEIGHT : MARK_HEIGHT * 2} />
      <span className="tracking-heading whitespace-nowrap">
        <span className="font-semibold">DeLoRA</span>
        <span>-Shield</span>
      </span>
    </span>
  );
}
