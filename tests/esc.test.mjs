// Regression tests for the dashboard XSS fix in static/index.html.
// Run: node --test tests/esc.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const html = readFileSync(
  join(dirname(fileURLToPath(import.meta.url)), "..", "static", "index.html"),
  "utf8",
);

// Pull the esc() helper out of the page and evaluate it, so the test
// exercises the exact function the dashboard ships — not a copy.
const match = html.match(/function esc\(s\) \{[\s\S]*?\n\}/);
assert.ok(match, "esc() helper not found in static/index.html");
const esc = new Function(`${match[0]}; return esc;`)();

test("esc neutralises a script payload", () => {
  assert.equal(
    esc("<script>alert(1)</script>"),
    "&lt;script&gt;alert(1)&lt;/script&gt;",
  );
});

test("esc neutralises attribute-breakout and event-handler payloads", () => {
  assert.equal(
    esc('"><img src=x onerror=alert(1)>'),
    "&quot;&gt;&lt;img src=x onerror=alert(1)&gt;",
  );
  assert.equal(esc("a & b's"), "a &amp; b&#39;s");
  assert.equal(esc(null), "");
  assert.equal(esc(undefined), "");
});

test("dashboard rendering has no raw CSV-field interpolations left", () => {
  for (const raw of [
    "${s.service}",
    "${m.month}",
    "${f.title}",
    "${f.detail}",
    "${f.resource_id}",
    "${f.confidence}",
    "<li>${s}</li>",
  ]) {
    assert.ok(!html.includes(raw), `raw interpolation still present: ${raw}`);
  }
  // Confidence must come from an allow-list before use as a class name.
  assert.ok(
    html.includes('["high", "medium", "low"].includes(f.confidence)'),
    "confidence allow-list missing",
  );
});
