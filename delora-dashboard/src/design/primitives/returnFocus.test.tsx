/** Who closes a dialog, a drawer or the palette goes on where they were (WCAG 2.4.3). */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, it } from "vitest";

import { RUN } from "../../test/run";
import { renderRoute } from "../../test/render";
import { Dialog } from "./Dialog";
import { Drawer } from "./Drawer";

function Page({ kind, opensItself }: { kind: "dialog" | "drawer"; opensItself?: boolean }) {
  const [open, setOpen] = useState(opensItself === true);
  const Box = kind === "dialog" ? Dialog : Drawer;
  return (
    <>
      <button type="button">Before</button>
      <button
        type="button"
        onClick={() => {
          setOpen(true);
        }}
      >
        Open
      </button>
      <Box open={open} onOpenChange={setOpen} title="A box">
        <button type="button">Inside</button>
      </Box>
    </>
  );
}

it.each(["dialog", "drawer"] as const)(
  "a %s gives the focus back to what opened it",
  async (kind) => {
    const user = userEvent.setup();
    render(<Page kind={kind} />);
    const open = screen.getByRole("button", { name: "Open" });
    await user.click(open);
    expect(await screen.findByRole("dialog", { name: "A box" })).toContainElement(
      document.activeElement as HTMLElement,
    );
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(open).toHaveFocus();
  },
);

it("a drawer that was open from the start moves nothing when it closes", async () => {
  const user = userEvent.setup();
  render(<Page kind="drawer" opensItself />);
  await screen.findByRole("dialog", { name: "A box" });
  await user.keyboard("{Escape}");
  expect(document.body).toHaveFocus();
});

it("the command palette gives the focus back too", async () => {
  const user = userEvent.setup();
  renderRoute("/settings" + RUN);
  const list = await screen.findByRole("button", { name: "List of shortcuts" });
  list.focus();
  await user.keyboard("{Control>}k{/Control}");
  await screen.findByRole("dialog");
  await user.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(list).toHaveFocus();
});
