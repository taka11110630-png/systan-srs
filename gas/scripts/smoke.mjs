#!/usr/bin/env node
/**
 * Smoke test the deployed GAS Web App using the same API calls as index.html.
 * Usage:
 *   GAS_URL=https://script.google.com/macros/s/.../exec GAS_KEY=*** npm run smoke
 * Or set GAS_URL / GAS_KEY in gas/.env
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const envPath = path.resolve(__dirname, "..", ".env");

function loadEnvFile(filePath) {
  if (!fs.existsSync(filePath)) return {};
  const out = {};
  for (const rawLine of fs.readFileSync(filePath, "utf8").split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    const eq = line.indexOf("=");
    if (eq <= 0) continue;
    let val = line.slice(eq + 1).trim();
    if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
      val = val.slice(1, -1);
    }
    out[line.slice(0, eq).trim()] = val;
  }
  return out;
}

const fileEnv = loadEnvFile(envPath);
const url = (process.env.GAS_URL || fileEnv.GAS_URL || "").trim();
const key = (process.env.GAS_KEY || fileEnv.GAS_KEY || "").trim();

if (!url || !key || url.includes("YOUR_") || key.includes("YOUR_")) {
  console.error("Error: GAS_URL and GAS_KEY are required (env vars or gas/.env).");
  process.exit(1);
}

let failed = 0;

async function getJson(query) {
  const res = await fetch(`${url}?${query}`, { redirect: "follow" });
  const text = await res.text();
  try {
    return JSON.parse(text);
  } catch {
    throw new Error(`Non-JSON response (HTTP ${res.status}): ${text.slice(0, 160).replace(/\s+/g, " ")}`);
  }
}

async function check(name, fn) {
  try {
    const msg = await fn();
    console.log(`[${name}] ok ${msg || ""}`);
  } catch (err) {
    failed++;
    console.error(`[${name}] FAILED: ${err.message}`);
  }
}

const k = encodeURIComponent(key);

await check("auth-reject", async () => {
  const d = await getJson(`action=ping&key=${encodeURIComponent(key + "_wrong")}`);
  if (d.ok !== false) throw new Error("wrong key was accepted");
  return "(wrong key rejected)";
});

await check("ping", async () => {
  const d = await getJson(`action=ping&key=${k}`);
  if (!d.ok) throw new Error(d.error || "not ok");
  const gStat = d.geminiConfigured ? `gemini=ON(${d.geminiModel || "default"})` : "gemini=OFF";
  return `(version ${d.version}, ${gStat})`;
});

await check("state", async () => {
  const d = await getJson(`action=state&key=${k}`);
  if (!d.ok) throw new Error(d.error || "not ok");
  return d.state ? `(state: あり updatedAt=${d.state.updatedAt})` : "(state: なし — まだアプリから未同期)";
});

await check("init", async () => {
  const d = await getJson(`action=init&key=${k}`);
  if (!d.ok) throw new Error(d.error || "not ok");
  const n = d.data && Array.isArray(d.data.words) ? d.data.words.length : 0;
  if (!n) throw new Error("data.words is empty");
  return `(words: ${n})`;
});

if (process.argv.includes("--gemini")) {
  await check("gemini_assist", async () => {
    const res = await fetch(url, {
      method: "POST",
      redirect: "follow",
      headers: { "Content-Type": "text/plain;charset=utf-8" },
      body: JSON.stringify({
        key,
        action: "gemini_assist",
        payload: {
          level: "national",
          includeQuiz: true,
          targetLabel: "smoke-test",
          words: [{ wid: "smoke-1", word: "discuss", pos: "v", meaning: "議論する", patterns: ["discuss A"] }]
        }
      })
    });
    const d = await res.json();
    if (!d.ok || !d.pack || !Array.isArray(d.pack.items) || !d.pack.items.length) {
      throw new Error((d && d.error) || "gemini_assist failed");
    }
    return `(model=${d.model}, items=${d.pack.items.length})`;
  });
}

if (failed) {
  console.error(`\n${failed} check(s) failed.`);
  process.exit(1);
}
console.log("\nAll checks passed. アプリの「☁️ 自動同期」にこの URL と合言葉を入力してください。");
