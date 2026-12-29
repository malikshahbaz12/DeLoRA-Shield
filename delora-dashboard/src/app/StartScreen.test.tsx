import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";

import html from "../../index.html?raw";
import css from "../design/tokens.css?raw";
import { StartScreen } from "./StartScreen";

it("index.html draws the same picture before any code has arrived", () => {
  render(<StartScreen />);
  const page = new DOMParser().parseFromString(html, "text/html");
  const early = page.querySelector("#root > .start");
  const same = (el: Element | null) => el?.outerHTML.replace(/>\s+</g, "><");
  expect(same(early)).toBe(same(screen.getByTestId("start")));
});

it("its colours are those of the theme", () => {
  const used = [...html.matchAll(/#[0-9a-f]{6}/gi)].map(([colour]) => colour);
  const [canvas, ink, cut] = ["canvas", "ink", "quarantine-mark"].map(
    (name) => new RegExp(`--ds-${name}: (#[0-9a-f]{6})`).exec(css)?.[1],
  );
  expect(used).toEqual([canvas, ink, cut]);
});

it("a browser without JavaScript is told what is missing", () => {
  const page = new DOMParser().parseFromString(html, "text/html");
  expect(page.querySelector("noscript")?.textContent).toContain("needs JavaScript");
});
