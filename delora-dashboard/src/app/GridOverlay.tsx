/**
 * Development-only 4 px grid overlay (I-25 polish checklist). Shift+G toggles it; it is never
 * rendered in a production build (Layout mounts it only when import.meta.env.DEV). Fine lines every
 * 4 px, stronger every 16 px, drawn with an SVG pattern in the accent colour.
 */
import { useEffect, useState } from "react";

function typing(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

export function GridOverlay() {
  const [on, setOn] = useState(false);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (
        e.shiftKey &&
        e.key === "G" &&
        !e.ctrlKey &&
        !e.metaKey &&
        !e.altKey &&
        !typing(e.target)
      ) {
        setOn((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
    };
  }, []);
  if (!on) return null;
  return (
    <svg
      aria-hidden
      data-testid="grid-overlay"
      className="pointer-events-none fixed inset-0 z-[100] size-full"
    >
      <defs>
        <pattern id="grid-4" width="4" height="4" patternUnits="userSpaceOnUse">
          <path
            d="M 4 0 L 0 0 0 4"
            fill="none"
            stroke="var(--ds-accent)"
            strokeOpacity="0.12"
            strokeWidth="0.5"
          />
        </pattern>
        <pattern id="grid-16" width="16" height="16" patternUnits="userSpaceOnUse">
          <rect width="16" height="16" fill="url(#grid-4)" />
          <path
            d="M 16 0 L 0 0 0 16"
            fill="none"
            stroke="var(--ds-accent)"
            strokeOpacity="0.3"
            strokeWidth="0.5"
          />
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill="url(#grid-16)" />
    </svg>
  );
}
