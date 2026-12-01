import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const {
  GEMINI_MAX_WORDS,
  sanitizeGeminiWords_,
  buildGeminiRequest_,
  parseAndNormalizeGeminiPack_,
  callGeminiGenerate_,
  runGeminiAssist_,
} = require("../src/GeminiService.js");

test("sanitizeGeminiWords_ caps at GEMINI_MAX_WORDS and trims fields", () => {
  const raw = Array.from({ length: 15 }, (_, i) => ({
    wid: `w-${i + 1}`,
    word: `  word${i + 1}  `,
    meaning: `meaning ${i + 1}`,
    patterns: ["pat1", "pat2", "pat3", "pat4"],
    errTags: ["confusion", "slow"],
    lapses: 2,
    avgMs: 4200,
  }));
  const clean = sanitizeGeminiWords_(raw);
  assert.equal(clean.length, GEMINI_MAX_WORDS);
  assert.equal(clean[0].word, "word1");
  assert.equal(clean[0].patterns.length, 3);
});

test("buildGeminiRequest_ sets responseSchema and thinkingBudget=0 for gemini-2.5", () => {
  const words = sanitizeGeminiWords_([
    { wid: "s1-1", word: "discuss", pos: "v", meaning: "議論する", patterns: ["discuss A"] },
  ]);
  const req = buildGeminiRequest_(words, { model: "gemini-2.5-flash", level: "national" });
  assert.equal(req.generationConfig.responseMimeType, "application/json");
  assert.ok(req.generationConfig.responseSchema);
  assert.deepEqual(req.generationConfig.thinkingConfig, { thinkingBudget: 0 });
  assert.match(req.contents[0].parts[0].text, /discuss/);
});

test("parseAndNormalizeGeminiPack_ parses valid JSON and normalizes quiz/hook", () => {
  const words = sanitizeGeminiWords_([
    { wid: "s1-1", word: "discuss", pos: "v", meaning: "議論する" },
  ]);
  const rawJson = JSON.stringify({
    summary: "他動詞の罠に注意。",
    items: [
      {
        wid: "s1-1",
        word: "discuss",
        memo: "discuss は他動詞なので about を置かない。",
        confusion_point: "talk about / argue about と混同しやすい。",
        check_phrase: "discuss the problem (問題を議論する)",
        hook: { kn: "ディスカッション", et: "", mn: "直後に目的語", co: "直接ぶつける" },
        mini_quiz: {
          family: "transitive_trap",
          level: "national",
          stem: "We need to (    ) this issue immediately.",
          ja: "私たちはこの問題を直ちに議論する必要がある。",
          choices: ["discuss", "discuss about", "talk", "speak"],
          answer: 0,
          why: "discuss は他動詞で前置詞不要。",
          trap: "discuss about にしない",
        },
      },
    ],
  });
  const pack = parseAndNormalizeGeminiPack_(rawJson, words, { model: "gemini-2.5-flash" });
  assert.equal(pack.items.length, 1);
  assert.equal(pack.items[0].wid, "s1-1");
  assert.equal(pack.items[0].mini_quiz.answer, 0);
  assert.equal(pack.items[0].mini_quiz.trap.startsWith("⚠️ "), true);
  assert.equal(pack.items[0].hook.src, "gemini");
});

test("parseAndNormalizeGeminiPack_ keeps memo when mini_quiz is malformed (partial fallback)", () => {
  const words = sanitizeGeminiWords_([{ wid: "s1-2", word: "approach", meaning: "近づく" }]);
  const fenced = "```json\n" + JSON.stringify({
    summary: "テスト",
    items: [
      {
        wid: "s1-2",
        word: "approach",
        memo: "他動詞で to 不要。",
        confusion_point: "get close to と区別。",
        check_phrase: "approach the station",
        mini_quiz: {
          stem: "broken",
          choices: ["a", "a", "b", "c"], // duplicate choice -> invalid
          answer: 9,
        },
      },
    ],
  }) + "\n```";
  const pack = parseAndNormalizeGeminiPack_(fenced, words, {});
  assert.equal(pack.items.length, 1);
  assert.equal(pack.items[0].memo, "他動詞で to 不要。");
  assert.equal(pack.items[0].mini_quiz, null);
});

test("callGeminiGenerate_ throws GEMINI_NOT_CONFIGURED when apiKey is missing", () => {
  assert.throws(
    () => callGeminiGenerate_({}, { apiKey: "", model: "gemini-2.5-flash" }),
    /GEMINI_NOT_CONFIGURED/
  );
});

test("callGeminiGenerate_ retries once on 429 and succeeds", () => {
  let calls = 0;
  const fakeFetch = () => {
    calls++;
    if (calls === 1) {
      return { getResponseCode: () => 429, getContentText: () => "rate limit" };
    }
    return {
      getResponseCode: () => 200,
      getContentText: () => JSON.stringify({
        candidates: [{ content: { parts: [{ text: '{"summary":"ok","items":[]}' }] } }],
      }),
    };
  };
  const out = callGeminiGenerate_(
    { contents: [] },
    { apiKey: "dummy-key", model: "gemini-2.5-flash" },
    { fetchFn: fakeFetch, sleepFn: () => {} }
  );
  assert.equal(calls, 2);
  assert.match(out, /"summary":"ok"/);
});

test("runGeminiAssist_ end-to-end with mocked fetch", () => {
  const fakeFetch = () => ({
    getResponseCode: () => 200,
    getContentText: () => JSON.stringify({
      candidates: [{
        content: {
          parts: [{
            text: JSON.stringify({
              summary: "全体サマリー",
              items: [{
                wid: "w1",
                word: "prevent",
                memo: "prevent A from B",
                confusion_point: "stop/keep と同じ from 型",
                check_phrase: "prevent him from going"
              }]
            })
          }]
        }
      }]
    }),
  });
  const pack = runGeminiAssist_(
    { words: [{ wid: "w1", word: "prevent", meaning: "妨げる" }], level: "march" },
    { config: { apiKey: "dummy", model: "gemini-2.5-flash" }, fetchFn: fakeFetch, sleepFn: () => {} }
  );
  assert.equal(pack.items.length, 1);
  assert.equal(pack.items[0].wid, "w1");
});
