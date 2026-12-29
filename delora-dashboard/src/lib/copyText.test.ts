import { afterEach, describe, expect, it, vi } from "vitest";

import { copyText } from "./copyText";

/** jsdom has neither a clipboard nor execCommand; a page on plain http has only the second. */
function browser({
  clipboard,
  command,
}: {
  clipboard?: () => Promise<void>;
  command?: () => boolean;
}) {
  const writeText = vi.fn(clipboard);
  Object.defineProperty(navigator, "clipboard", {
    value: clipboard ? { writeText } : undefined,
    configurable: true,
  });
  let selected: string | null = null;
  const execCommand = vi.fn(() => {
    const field = document.activeElement;
    selected =
      field instanceof HTMLTextAreaElement
        ? field.value.slice(field.selectionStart, field.selectionEnd)
        : null;
    return command ? command() : false;
  });
  Object.defineProperty(document, "execCommand", { value: execCommand, configurable: true });
  return { writeText, execCommand, copied: () => selected };
}

afterEach(() => {
  document.body.replaceChildren();
});

describe("copyText", () => {
  it("uses the clipboard of the browser where there is one", async () => {
    const b = browser({ clipboard: () => Promise.resolve() });
    expect(await copyText("dsn_key")).toBe(true);
    expect(b.writeText).toHaveBeenCalledWith("dsn_key");
    expect(b.execCommand).not.toHaveBeenCalled();
  });

  it.each([
    ["without a clipboard (http in a local network)", undefined],
    ["when the browser refuses", () => Promise.reject(new Error("NotAllowedError"))],
  ])("%s it copies the old way and leaves nothing behind", async (_, clipboard) => {
    const b = browser({ ...(clipboard ? { clipboard } : {}), command: () => true });
    const button = document.body.appendChild(document.createElement("button"));
    button.focus();
    expect(await copyText("two\nlines")).toBe(true);
    expect(b.copied()).toBe("two\nlines");
    expect(document.querySelector("textarea")).toBeNull();
    expect(document.activeElement).toBe(button);
  });

  it("puts its field into the open dialog, which would take the focus back", async () => {
    let parent: Element | null = null;
    browser({
      command: () => {
        parent = document.querySelector("textarea")?.parentElement ?? null;
        return true;
      },
    });
    const dialog = document.body.appendChild(document.createElement("div"));
    dialog.setAttribute("role", "dialog");
    dialog.appendChild(document.createElement("button")).focus();
    expect(await copyText("key")).toBe(true);
    expect(parent).toBe(dialog);
  });

  it.each([
    ["says no", () => false],
    [
      "raises an error",
      () => {
        throw new Error("not supported");
      },
    ],
  ])("tells when the old way %s too", async (_, command) => {
    browser({ command });
    expect(await copyText("key")).toBe(false);
    expect(document.querySelector("textarea")).toBeNull();
  });
});
