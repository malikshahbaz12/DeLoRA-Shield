/**
 * What stands on screen until the console knows who reads it: the mark in the middle of the page.
 * index.html draws the same picture with the same rule (.start) before any code has arrived, so
 * the one takes the place of the other without a flicker. StartScreen.test.tsx compares them.
 */
import { MARK_CUT, MARK_HEIGHT, MARK_REST, MARK_WIDTH } from "../design/brand/Mark";

export function StartScreen() {
  return (
    <div className="start" data-testid="start" role="status" aria-label="Loading">
      <svg aria-hidden="true" viewBox={`0 0 ${String(MARK_WIDTH)} ${String(MARK_HEIGHT)}`}>
        <path d={MARK_REST} />
        <path className="cut" d={MARK_CUT} />
      </svg>
    </div>
  );
}
