/**
 * A chain for the tests: answers that a real local Anvil gave to the page's own questions, found by
 * method and parameters (npm run record-fixtures -- --only-chain http://127.0.0.1:8545). On it stand
 * a clean round, a round whose report was cancelled after an appeal, a round with a slash, and an
 * open round with one client reported.
 */
import { http, HttpResponse } from "msw/http";

import recorded from "../chain-rpc.json";

interface Question {
  id: number;
  method: string;
  params?: unknown[];
}

/** Addresses are written in small letters or with a checksum; they mean the same. */
const key = (method: string, params: unknown[]) =>
  `${method} ${JSON.stringify(params)}`.toLowerCase();

const answers = new Map<string, unknown>(
  recorded.calls.map((c) => [key(c.method, c.params), c.result]),
);

/** The first recorded answer to a method, for a test that changes one thing in it. */
export function answerTo(method: string): unknown {
  const call = recorded.calls.find((c) => c.method === method);
  if (call === undefined) throw new Error(`not recorded: ${method}`);
  return call.result;
}

/** `instead` replaces the answer to one method; an Error is what a node answers to a refused call. */
export function chainHandler(instead: Record<string, unknown> = {}) {
  return http.post(recorded.rpc, async ({ request }) => {
    const { id, method, params = [] } = (await request.json()) as Question;
    const result = instead[method] ?? answers.get(key(method, params));
    const refused =
      result instanceof Error
        ? result.message
        : result === undefined
          ? `not recorded: ${method} ${JSON.stringify(params)}`
          : undefined;
    return HttpResponse.json(
      refused === undefined
        ? { jsonrpc: "2.0", id, result }
        : { jsonrpc: "2.0", id, error: { code: -32000, message: refused } },
    );
  });
}
