import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterAll, afterEach, beforeAll } from "vitest";

import { clearToasts } from "../lib/toast";
import { server } from "./msw/server";

// Lazy route chunks (three) take longer than the 1 s default to transform on a cold run.
configure({ asyncUtilTimeout: 5000 });

beforeAll(() => {
  server.listen({ onUnhandledFrame: "error" });
});
afterEach(() => {
  cleanup();
  server.resetHandlers();
  clearToasts();
  window.localStorage.clear();
  window.sessionStorage.clear();
});
afterAll(() => {
  server.close();
});

// jsdom has no WebGL: report "no context" quietly so pages take their 2D fallback.
HTMLCanvasElement.prototype.getContext = (() =>
  null) as typeof HTMLCanvasElement.prototype.getContext;

// jsdom has no layout: scrolling an option into view is a no-op.
Element.prototype.scrollIntoView = function scrollIntoView() {
  /* no layout in jsdom */
};
