import assert from "node:assert/strict";
import { test } from "node:test";
import type { ModelMessage } from "ai";
import { isYes, mayPlace, statedAllergens, statedMaxPrice } from "../lib/guard";

const user = (content: string): ModelMessage => ({ role: "user", content });
const preview: ModelMessage = { role: "tool", content: [{ type: "tool-result", toolCallId: "1",
  toolName: "preview_order", output: { type: "json", value: { confirmation_id: "abc123" } } }] };

test("finds allergies the user typed", () => {
  assert.deepEqual(statedAllergens([user("no peanuts please")]), ["peanut"]);
  assert.deepEqual(statedAllergens([user("I am allergic to soy and dairy")]).sort(), ["dairy", "soy"]);
  assert.deepEqual(statedAllergens([user("gluten-free jain food")]), ["gluten"]);
  assert.deepEqual(statedAllergens([user("egg fried rice please")]), []);
});

test("reads a price limit but not a time limit", () => {
  assert.equal(statedMaxPrice([user("spicy under ₹300 within 30 minutes")]), 300);
});

test("only a plain yes counts", () => {
  assert.ok(isYes("Yes, place it!"));
  for (const no of ["yes but make it two", "no", "not yet", "please"]) assert.ok(!isYes(no), no);
});

test("placing needs a yes AFTER the preview", () => {
  assert.ok(!mayPlace([user("order dosa, yes"), preview], "abc123"));
  assert.ok(mayPlace([user("order dosa"), preview, user("yes")], "abc123"));
  assert.ok(!mayPlace([user("order dosa"), preview, user("yes")], "other"));
  assert.ok(!mayPlace([user("order dosa"), preview, user("what is the ETA?"), user("yes")], "abc123"));
});
