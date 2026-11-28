"use strict";
const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {assertWritableState} = require("./state-health.cjs");

function fixture(run) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "filiauto-state-"));
  try { run(root); }
  finally {
    const snapshot = path.join(root, "snapshot");
    if (fs.existsSync(snapshot)) fs.chmodSync(snapshot, 0o700);
    fs.rmSync(root, {recursive: true});
  }
}

test("fresh writable volume is accepted", () => fixture(root => assertWritableState(root)));
test("incomplete imports are rejected", () => fixture(root => {
  fs.mkdirSync(path.join(root, "snapshot"));
  fs.writeFileSync(path.join(root, "snapshot/firebase-export-metadata.json"), JSON.stringify({auth: {}}));
  assert.throws(() => assertWritableState(root));
}));
test("read-only imported snapshot fails before serving accounts", () => fixture(root => {
  fs.mkdirSync(path.join(root, "snapshot"));
  fs.writeFileSync(path.join(root, "snapshot/firebase-export-metadata.json"), JSON.stringify({auth: {}, firestore: {}}));
  assertWritableState(root);
  fs.chmodSync(path.join(root, "snapshot"), 0o500);
  assert.throws(() => assertWritableState(root));
}));
