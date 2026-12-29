/**
 * Copying with an answer: a toast says that it worked, and `copied` is true for 1.5 s. If the
 * browser lets nothing be copied, the toast says that, and the text in `ref` is selected, so that
 * the keyboard can do it.
 *
 *   const { copied, failed, copy, ref } = useCopy<HTMLElement>();
 *   <code ref={ref}>{text}</code>
 *   <button onClick={() => { copy(text, "Command copied."); }}>…</button>
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { copyText } from "../../lib/copyText";
import { toast } from "../../lib/toast";

const COPIED_MS = 1500;

export function useCopy<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  const [tries, setTries] = useState(0);

  useEffect(() => {
    if (state === "copied") {
      const timer = window.setTimeout(() => {
        setState("idle");
      }, COPIED_MS);
      return () => {
        window.clearTimeout(timer);
      };
    }
    // After the render: a text that was shortened stands there in full by now.
    if (state === "failed" && ref.current) window.getSelection()?.selectAllChildren(ref.current);
    return undefined;
  }, [state, tries]);

  const copy = useCallback((text: string, done: string) => {
    void copyText(text).then((ok) => {
      setState(ok ? "copied" : "failed");
      setTries((n) => n + 1);
      if (ok) toast(done, { tone: "success" });
      else
        toast(
          ref.current
            ? "Not copied. The text is selected: copy it with the keyboard."
            : "Not copied. This browser does not let the page copy.",
          { tone: "error" },
        );
    });
  }, []);

  return { copied: state === "copied", failed: state === "failed", copy, ref };
}
