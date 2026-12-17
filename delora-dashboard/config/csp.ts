/**
 * The console's Content-Security-Policy (I-33 task 4). No inline scripts (nor eval): the app is one module
 * bundle from its own origin. Connections go to the console's origin, the API (VITE_API_URL) and
 * the chain's JSON-RPC endpoint (VITE_CHAIN_RPC_URL, or Anvil's default when the API reports
 * Anvil). `vite preview` sends it as a header (with frame-ancestors, which a meta tag cannot
 * carry); the build also writes it into index.html, so any static server applies it. The reverse
 * proxy of the server deployment (I-35) sends the same header.
 */
const DEFAULT_API = "http://127.0.0.1:8000";
const ANVIL_RPC = "http://127.0.0.1:8545";

function origins(url: string | undefined): string[] {
  if (url === undefined || url.trim() === "" || url.trim() === "/") return [];
  const u = new URL(url.trim());
  const ws = u.protocol === "https:" ? "wss:" : "ws:";
  return [u.origin, `${ws}//${u.host}`];
}

export interface CspEnv {
  VITE_API_URL?: string | undefined;
  VITE_CHAIN_RPC_URL?: string | undefined;
}

export function consoleCsp(env: CspEnv, opts: { frameAncestors: boolean }): string {
  const api = env.VITE_API_URL ?? DEFAULT_API;
  const rpc =
    env.VITE_CHAIN_RPC_URL !== undefined && env.VITE_CHAIN_RPC_URL !== ""
      ? env.VITE_CHAIN_RPC_URL
      : ANVIL_RPC;
  const connect = ["'self'", ...new Set([...origins(api), ...origins(rpc)])];
  const directives = [
    "default-src 'self'",
    "script-src 'self'",
    // Inline styles are allowed (not scripts): Radix inserts a fixed <style> for its scroll lock
    // and positions popovers with style attributes. Accepted in THREAT_MODEL_CONSOLE.md.
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    `connect-src ${connect.join(" ")}`,
    "worker-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
  ];
  if (opts.frameAncestors) directives.push("frame-ancestors 'none'");
  return directives.join("; ");
}

/** Headers `vite preview` sends with every file (the API sends its own, I-33). */
export function consoleHeaders(env: CspEnv): Record<string, string> {
  return {
    "Content-Security-Policy": consoleCsp(env, { frameAncestors: true }),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
  };
}
