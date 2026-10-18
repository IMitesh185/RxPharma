import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { Buying } from "../src/screens/Buying";

const row = {
  productId: "dytor", name: "Dytor 10", packSize: 15, onHand: 0, onOrder: 0, soldRecent: 0, soldWeek: 0, reasons: ["low"], tier: 3,
  distributor: "Kamal Medico", purchaseRate: 8877, mrp: 11651, schemeText: "", customerNames: [], customerOrderIds: [], customerQty: 0,
  neededBy: "", lowShelfLife: false, suggestedQty: 15, strength: "10mg", form: "tablet", molecule: "torsemide",
};
const option = (over: Record<string, unknown>) => ({
  distributor: "Kamal Medico", perStripCost: 8877, mrp: 11651, effectiveCost: 2200, schemeBuyQty: 0, schemeFreeQty: 0, schemeText: "",
  lastDate: "2026-10-12", billNetPerStrip: 2200, billFreePacks: 0, billDiscountBps: 7521, billedOn: "2026-10-12", billCount: 1, ...over,
});

function server(suppliers: unknown[]) {
  globalThis.fetch = mock.fn(async (_url: string | URL, init?: RequestInit) => {
    const body = JSON.parse(String(init?.body));
    const data = body.name === "order.getSuggestions" ? { rows: [row], customerCount: 0, fastCount: 0, restockCount: 1, sentCount: 0, catchCount: 0 }
      : body.name === "order.getSuppliers" ? { medId: "dytor", name: "Dytor 10", packSize: 15, rows: suppliers }
      : body.name === "order.getPlaced" ? []
      : body.name === "custorder.getArrived" ? []
      : [];
    return new Response(JSON.stringify({ data }));
  }) as typeof fetch;
}

test("the compare shows what each distributor's bills say a strip really cost, next to the list rate", async () => {
  server([option({ distributor: "Mahavir Agencies", perStripCost: 8877, effectiveCost: 1467, billNetPerStrip: 1467, billFreePacks: 1, billedOn: "2026-10-12" }),
    option({ billCount: 3 }), option({ distributor: "No Bills Ltd", billNetPerStrip: 0, billFreePacks: 0, billedOn: "", billCount: 0, effectiveCost: 8877 })]);
  render(<Buying />);
  fireEvent.click((await screen.findAllByRole("button", { name: /Kamal Medico/ }))[0]);
  const table = (await screen.findByText("Cost on their bills")).closest("table") as HTMLElement;
  const cells = within(table);
  const rowOf = (name: string) => within(cells.getByText(name).closest("tr") as HTMLElement);
  const mahavir = rowOf("Mahavir Agencies");
  mahavir.getByText("\u20b988.77");                                           // the list rate stays visible
  mahavir.getByText(/1 free · bill of 2026-10-12/);
  assert.equal(mahavir.getAllByText("\u20b914.67").length, 2);                // cost on their bills, and the total for 1 strip
  const kamal = rowOf("Kamal Medico");
  kamal.getByText(/bill of 2026-10-12 \(3 bills\)/);
  const none = rowOf("No Bills Ltd");
  assert.equal(none.queryByText(/bill of/), null);                            // no bill with a value: nothing invented
});
