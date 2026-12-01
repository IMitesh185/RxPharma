import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen } from "@testing-library/react";
import { Shell } from "../src/shell/Shell";

test("navigation opens, navigates and closes without a decorative search control", () => {
  globalThis.fetch = mock.fn(async () => new Response(JSON.stringify({ data: [] })));
  const onNav = mock.fn();
  render(<Shell route="dashboard" onNav={onNav}><h1>Workspace</h1></Shell>);
  assert.equal(screen.queryByText(/Find a medicine, person, bill, batch/), null);
  assert.equal(screen.queryByRole("button", { name: "Open / Close" }), null);
  const toggle = screen.getByRole("button", { name: "Open navigation" });
  fireEvent.click(toggle);
  assert.equal(toggle.getAttribute("aria-expanded"), "true");
  fireEvent.click(screen.getByRole("button", { name: "Receiving", exact: true }));
  assert.equal(onNav.mock.calls[0].arguments[0], "receiving");
  assert.equal(toggle.getAttribute("aria-expanded"), "false");
});

test("Escape closes navigation and restores focus", () => {
  globalThis.fetch = mock.fn(async () => new Response(JSON.stringify({ data: [] })));
  render(<Shell route="dashboard" onNav={() => {}}><h1>Workspace</h1></Shell>);
  const toggle = screen.getByRole("button", { name: "Open navigation" });
  fireEvent.click(toggle);
  fireEvent.keyDown(window, { key: "Escape" });
  assert.equal(toggle.getAttribute("aria-expanded"), "false");
  assert.equal(document.activeElement, toggle);
});