/** Times and lines are written one way, whatever language the browser speaks. */
import { afterEach, describe, expect, it, vi } from "vitest";

import { formatClock, formatDate, formatMoment, formatTime, lineNumber } from "./format";

const AT = new Date(2026, 11, 1, 9, 5, 7); // the reader's own zone
const ISO = AT.toISOString();

/** The browser's language decides what a format without a language gives. */
function browserSpeaks(language: string) {
  for (const name of ["toLocaleString", "toLocaleDateString", "toLocaleTimeString"] as const) {
    // eslint-disable-next-line @typescript-eslint/unbound-method -- called with its own date below
    const own = Date.prototype[name];
    vi.spyOn(Date.prototype, name).mockImplementation(function (this: Date, l?, o?) {
      return own.call(this, l ?? language, o);
    });
  }
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe.each(["en-US", "de-DE", "ur-PK", "ar-EG"])("in a browser that speaks %s", (language) => {
  it("a time reads the same", () => {
    browserSpeaks(language);
    expect(formatTime(ISO).local).toBe("Dec 01, 2026, 09:05:07");
    expect(formatMoment(ISO)).toBe("Dec 01, 2026, 09:05");
    expect(formatDate(ISO)).toBe("Dec 01, 2026");
    expect(formatClock(AT.getTime())).toBe("09:05:07");
  });
});

it("midnight is 00, not 24", () => {
  expect(formatMoment(new Date(2026, 0, 31, 0, 0, 0).toISOString())).toBe("Jan 31, 2026, 00:00");
});

it("the first line of a file is line 1", () => {
  expect(lineNumber(0)).toBe(1);
  expect(lineNumber(1582)).toBe(1583);
});
