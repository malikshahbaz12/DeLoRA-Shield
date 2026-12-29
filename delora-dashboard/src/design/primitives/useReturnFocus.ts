/**
 * What had the focus when a box opened gets it back when the box closes. Radix does this only for a
 * box with a trigger of its own; those of the console are opened by a row, a key or an address.
 */
import { useState } from "react";

export function useReturnFocus(open: boolean): (event: Event) => void {
  const [was, setWas] = useState(false);
  const [opener, setOpener] = useState<Element | null>(null);
  // While rendering: a box that focuses its own field has done so before any effect runs.
  if (open !== was) {
    setWas(open);
    if (open) setOpener(document.activeElement);
  }
  return (event) => {
    event.preventDefault();
    if (opener instanceof HTMLElement && opener.isConnected) opener.focus({ preventScroll: true });
  };
}
