#!/usr/bin/env node
/**
 * Create a NEW standalone Apps Script project and link it to gas/.clasp.json
 * without overwriting the version-controlled files in gas/src/.
 * Usage:
 *   npm run create -- [TITLE]
 */
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const gasDir = path.resolve(__dirname, "..");
const claspJsonPath = path.join(gasDir, ".clasp.json");
const title = process.argv[2] || "SystanAutoSync";

if (fs.existsSync(claspJsonPath)) {
  console.error("Error: gas/.clasp.json already exists. Delete it first if you really want a new project.");
  process.exit(1);
}

const localBin = path.join(gasDir, "node_modules", ".bin", process.platform === "win32" ? "clasp.cmd" : "clasp");
const claspBin = fs.existsSync(localBin) ? localBin : "clasp";

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "clasp-create-"));
try {
  const res = spawnSync(claspBin, ["create", "--type", "standalone", "--title", title], {
    cwd: tmp,
    stdio: "inherit",
  });
  if (res.status !== 0) process.exit(res.status ?? 1);

  const created = JSON.parse(fs.readFileSync(path.join(tmp, ".clasp.json"), "utf8"));
  if (!created.scriptId) throw new Error("scriptId not found in created .clasp.json");

  fs.writeFileSync(claspJsonPath, JSON.stringify({ scriptId: created.scriptId, rootDir: "./src" }, null, 2) + "\n", "utf8");
  console.log(`Linked new project "${title}" (scriptId: ${created.scriptId}) -> gas/.clasp.json`);
  console.log("Next: npm run push");
} finally {
  fs.rmSync(tmp, { recursive: true, force: true });
}
