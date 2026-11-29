import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const L = createRequire(import.meta.url)("../../app/static/logic.js");

const meta = { seed_cutoff: "2026-09-30T23:00:00", trust_horizon_hours: 48 };

test("trust note: forecast when T+1 is at or before the seed cutoff", () => {
  const n = L.trustNote("2026-09-30T22:00:00", meta);
  assert.equal(n.kind, "forecast"); assert.equal(n.warn, false);
});
test("trust note: no forecast when the seed has none for T+1 (first week)", () => {
  const n = L.trustNote("2026-04-04T13:00:00", meta, false);
  assert.equal(n.kind, "none"); assert.equal(n.warn, false);
  assert.match(n.text, /no forecast/i);
});
test("trust note: projection within horizon", () => {
  const n = L.trustNote("2026-10-02T22:00:00", meta); // T+1 = cutoff + 48h
  assert.equal(n.kind, "within"); assert.equal(n.warn, false);
});
test("trust note: projection beyond horizon warns", () => {
  const n = L.trustNote("2026-10-02T23:00:00", meta);
  assert.equal(n.kind, "beyond"); assert.equal(n.warn, true);
});
test("window keeps ~60% history before the selected hour, clamped", () => {
  assert.deepEqual(L.windowAround(500, 100, 1000), [440, 540]);
  assert.deepEqual(L.windowAround(10, 100, 1000), [0, 100]);
  assert.deepEqual(L.windowAround(995, 100, 1000), [900, 1000]);
  assert.deepEqual(L.windowAround(5, 0, 50), [0, 50]); // "all"
});
test("index of an hour string, and plus-hours formatting", () => {
  assert.equal(L.indexOfHour(["2026-04-01T00:00:00", "2026-04-01T01:00:00"], "2026-04-01T01:00:00"), 1);
  assert.equal(L.plusHours("2026-09-30T23:00:00", 1), "2026-10-01T00:00:00");
});
test("refetch only when projection_end changes", () => {
  assert.equal(L.needsRefetch(null, { projection_end: "a" }), true);
  assert.equal(L.needsRefetch({ projection_end: "a" }, { projection_end: "a" }), false);
  assert.equal(L.needsRefetch({ projection_end: "a" }, { projection_end: "b" }), true);
});
