"use strict";
const fs = require("node:fs");
const path = require("node:path");

function assertWritableState(root = "/state") {
  const rwx = fs.constants.R_OK | fs.constants.W_OK | fs.constants.X_OK;
  fs.accessSync(root, rwx);
  const snapshot = path.join(root, "snapshot");
  if (fs.existsSync(snapshot)) {
    fs.accessSync(snapshot, rwx);
    const metadata = JSON.parse(fs.readFileSync(path.join(snapshot, "firebase-export-metadata.json"), "utf8"));
    if (!metadata.auth || !metadata.firestore) throw new Error("Snapshot incompleto.");
  }
}

module.exports = {assertWritableState};
