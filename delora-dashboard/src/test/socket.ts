/** Stands in for the browser's WebSocket: the test opens it, speaks for the API and drops it. */
import { act } from "@testing-library/react";
import { vi } from "vitest";

import type { DeloraEvent } from "../api/events";

export class FakeWebSocket {
  static all: FakeWebSocket[] = [];
  onopen: (() => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onmessage: ((m: { data: string }) => void) | null = null;

  constructor() {
    FakeWebSocket.all.push(this);
  }

  close() {
    this.onclose?.();
  }
}

/** Use it for every socket the console opens from here on; undone by vi.unstubAllGlobals(). */
export function stubWebSocket(): void {
  FakeWebSocket.all = [];
  vi.stubGlobal("WebSocket", FakeWebSocket);
}

export function socket(): FakeWebSocket {
  const last = FakeWebSocket.all.at(-1);
  if (last === undefined) throw new Error("nothing has opened a socket");
  return last;
}

export function open(): void {
  act(() => socket().onopen?.());
}

export function say(event: DeloraEvent | undefined): void {
  act(() => socket().onmessage?.({ data: JSON.stringify(event) }));
}

export function drop(): void {
  act(() => {
    socket().close();
  });
}
