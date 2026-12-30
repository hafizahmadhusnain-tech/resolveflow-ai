import test from "node:test";
import assert from "node:assert/strict";
import { amount, pages, query, relativeTitle, label } from "../src/domain.ts";
test("role navigation", () => {
  assert.equal(pages("admin").length, 6);
  assert.ok(!pages("support").includes("invoice"));
  assert.ok(!pages("finance").includes("knowledge"));
  assert.ok(!pages("finance").includes("support"));
});
test("display exact monetary strings", () => {
  assert.equal(amount("999999999999.90", "USD"), "USD 999,999,999,999.90");
  assert.equal(amount(null), "—");
});
test("escape filter delimiters and format source references", () => {
  assert.equal(
    query("support", "x&y", 2),
    "/dashboard/records/support?status=x%26y&page=2",
  );
  assert.equal(
    relativeTitle({
      id: "a",
      created: null,
      status: "pending",
      kind: "invoice",
      source_id: 14,
    }),
    "Invoice #14",
  );
  assert.equal(label("order_match"), "Order match");
});
