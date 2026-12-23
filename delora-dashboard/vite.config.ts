import { readFileSync } from "node:fs";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { loadEnv, type Plugin } from "vite";
import { defineConfig } from "vitest/config";

import { consoleCsp, consoleHeaders } from "./config/csp.ts";

/** The console's own version, shown in Settings beside the API's. */
const { version } = JSON.parse(
  readFileSync(new URL("./package.json", import.meta.url), "utf8"),
) as { version: string };

/** Writes the Content-Security-Policy into the built index.html (I-33). */
function cspMeta(env: Record<string, string>): Plugin {
  return {
    name: "delora-csp-meta",
    apply: "build",
    transformIndexHtml: () => [
      {
        tag: "meta",
        attrs: {
          "http-equiv": "Content-Security-Policy",
          content: consoleCsp(env, { frameAncestors: false }),
        },
        injectTo: "head-prepend",
      },
    ],
  };
}

// Dev server on 5173 and preview on 4173: both are in the API's default CORS list (delora_api.settings).
// DELORA_PROXY_API=http://127.0.0.1:8013 makes `vite preview` forward /api (and its WebSocket) to
// that API, so a server-mode API is on the console's own origin, as behind the reverse proxy
// (build with VITE_API_URL=/).
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "VITE_");
  const proxyTarget = process.env.DELORA_PROXY_API;
  return {
    plugins: [react(), tailwindcss(), cspMeta(env)],
    define: { __CONSOLE_VERSION__: JSON.stringify(version) },
    server: {
      host: "127.0.0.1",
      port: 5173,
      strictPort: true,
      // lib.test.ts reads the engine's source to compare reason codes, abi.test.ts the contracts'.
      // Without this, Vitest's cache refuses a file ("Denied ID") from the moment it is changed.
      ...(mode === "test"
        ? { fs: { allow: [".", "../delora-engine/src", "../delora-contracts/src"] } }
        : {}),
    },
    preview: {
      host: "127.0.0.1",
      port: 4173,
      strictPort: true,
      headers: consoleHeaders(env),
      ...(proxyTarget
        ? { proxy: { "/api": { target: proxyTarget, ws: true, changeOrigin: false } } }
        : {}),
    },
    build: { target: "es2022", sourcemap: true },
    test: {
      environment: "jsdom",
      globals: false,
      setupFiles: ["./src/test/setup.ts"],
      include: ["src/**/*.test.{ts,tsx}", "scripts/**/*.test.ts", "config/**/*.test.ts"],
      restoreMocks: true,
      // Tests that render the whole console need half a second, and ten times that on a busy
      // laptop. The limit is there to catch a hang, not to measure speed.
      testTimeout: 20_000,
      // Process CSS so tokens.test.ts can read tokens.css?raw (the contrast test).
      css: { include: [/tokens\.css/] },
    },
  };
});
