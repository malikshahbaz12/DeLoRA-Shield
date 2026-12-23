/**
 * Two files the console's container image needs (deploy/docker/web.Dockerfile, ADR-024):
 *
 *   tsx scripts/image-files.ts OUT_DIR
 *
 * - OUT_DIR/headers.caddy: the headers of config/csp.ts as a Caddy directive, so the policy is
 *   written in one place only;
 * - dist/licences.txt: the licence texts of the libraries inside the built files. Their licences ask
 *   for the text to travel with every copy, and a bundle drops it.
 */
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { consoleHeaders } from "../config/csp.ts";

interface LockedPackage {
  version?: string;
  license?: string;
  dev?: boolean;
}

function caddyHeaders(): string {
  const lines = Object.entries(consoleHeaders(process.env)).map(([k, v]) => {
    if (/["\n{}]/.test(v)) throw new Error(`${k}: a value Caddy cannot take as it is`);
    return `\t${k} "${v}"`;
  });
  return ["header {", ...lines, "\t-Server", "}", ""].join("\n");
}

function licenceTexts(): string {
  const lock = JSON.parse(readFileSync("package-lock.json", "utf8")) as {
    packages: Record<string, LockedPackage>;
  };
  const parts = ["Licences of the libraries in the DeLoRA-Shield console.\n"];
  for (const [folder, p] of Object.entries(lock.packages).sort(([a], [b]) => a.localeCompare(b))) {
    if (folder === "" || p.dev === true || !existsSync(folder)) continue;
    const name = folder.slice(folder.lastIndexOf("node_modules/") + "node_modules/".length);
    parts.push(`${"=".repeat(78)}\n${name} ${p.version ?? ""} (${p.license ?? "see text"})\n`);
    for (const file of readdirSync(folder)) {
      if (/^(licen[cs]e|copying|notice)/i.test(file)) {
        parts.push(readFileSync(join(folder, file), "utf8").trim(), "");
      }
    }
  }
  return `${parts.join("\n")}\n`;
}

const out = process.argv[2];
if (out === undefined) throw new Error("usage: tsx scripts/image-files.ts OUT_DIR");
mkdirSync(out, { recursive: true });
writeFileSync(join(out, "headers.caddy"), caddyHeaders());
writeFileSync("dist/licences.txt", licenceTexts());
