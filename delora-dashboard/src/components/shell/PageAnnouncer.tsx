/**
 * Tells a screen reader the name of the page that a link opened. The browser says it by itself only
 * for a page that it loads, and here it loads one. The focus stays on the link, so whoever goes
 * through the navigation can go on from there.
 */
import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router";

import { usePageName } from "../../app/usePageTitle";

/** Until the page knows its own name: "Session" becomes the name of the session. */
const SETTLED_MS = 400;

export function PageAnnouncer() {
  const { pathname } = useLocation();
  const page = usePageName();
  const said = useRef<string | null>(null);
  const [name, setName] = useState("");
  useEffect(() => {
    if (page.path !== pathname || said.current === pathname) return;
    if (said.current === null) {
      said.current = pathname; // the first page: the browser has said it
      return;
    }
    setName(""); // two pages may have the same name
    const timer = window.setTimeout(() => {
      said.current = pathname;
      setName(page.name);
    }, SETTLED_MS);
    return () => {
      window.clearTimeout(timer);
    };
  }, [pathname, page]);
  return (
    <p aria-live="polite" data-testid="page-announcer" className="sr-only">
      {name}
    </p>
  );
}
