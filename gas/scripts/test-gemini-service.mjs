import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const {
  GEMINI_DEFAULT_MODEL,
  GEMINI_MAX_WORDS,
  sanitizeGeminiWords_,
  buildGeminiRequest_,
  normalizeGeminiMiniQuiz_,
  parseAndNormalizeGeminiPack_,
  callGeminiGenerate_,
  runGeminiAssist_,
} = require("../src/GeminiService.js");

test("GEMINI_DEFAULT_MODEL defaults to gemini-2.5-flash-lite", () => {
  assert.equal(GEMINI_DEFAULT_MODEL, "gemini-2.5-flash-lite");
});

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

test("buildGeminiRequest_ sets responseSchema, hints property, and thinkingBudget=0 for gemini-2.5-flash-lite", () => {
  const words = sanitizeGeminiWords_([
    { wid: "s1-1", word: "discuss", pos: "v", meaning: "議論する", patterns: ["discuss A"] },
  ]);
  const reqDefault = buildGeminiRequest_(words, { level: "national" });
  assert.equal(reqDefault.generationConfig.responseMimeType, "application/json");
  assert.ok(reqDefault.generationConfig.responseSchema);
  assert.deepEqual(reqDefault.generationConfig.thinkingConfig, { thinkingBudget: 0 });
  assert.match(reqDefault.contents[0].parts[0].text, /discuss/);
  assert.match(reqDefault.systemInstruction.parts[0].text, /mini_quiz\.hints/);

  const miniQuizSchema =
    reqDefault.generationConfig.responseSchema.properties.items.items.properties.mini_quiz;
  assert.deepEqual(miniQuizSchema.properties.hints, { type: "ARRAY", items: { type: "STRING" } });
  assert.equal(miniQuizSchema.required.includes("hints"), false);

  const reqExplicit = buildGeminiRequest_(words, {
    model: "gemini-2.5-flash-lite",
    level: "national",
  });
  assert.deepEqual(reqExplicit.generationConfig.thinkingConfig, { thinkingBudget: 0 });
});

test("parseAndNormalizeGeminiPack_ parses valid JSON, defaults model to gemini-2.5-flash-lite, and sanitizes hints", () => {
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
          hints: [
            "  前置詞を置かずに目的語を直結できる動詞を探す  ",
            123,
            null,
            "",
            "   ",
            { text: "bad" },
            "「〜について話し合う」は1語で言える",
            "d______（7文字の他動詞）",
            "4つ目のヒント",
            "5つ目は切り捨てられる",
          ],
        },
      },
    ],
  });
  const pack = parseAndNormalizeGeminiPack_(rawJson, words, {});
  assert.equal(pack.model, "gemini-2.5-flash-lite");
  assert.equal(pack.items.length, 1);
  assert.equal(pack.items[0].wid, "s1-1");
  assert.equal(pack.items[0].mini_quiz.answer, 0);
  assert.equal(pack.items[0].mini_quiz.trap.startsWith("⚠️ "), true);
  assert.deepEqual(pack.items[0].mini_quiz.hints, [
    "前置詞を置かずに目的語を直結できる動詞を探す",
    "「〜について話し合う」は1語で言える",
    "d______（7文字の他動詞）",
    "4つ目のヒント",
  ]);
  assert.equal(pack.items[0].hook.src, "gemini");
});

test("normalizeGeminiMiniQuiz_ defaults missing or non-array hints to empty array", () => {
  const quiz = normalizeGeminiMiniQuiz_(
    {
      family: "transitive_trap",
      level: "national",
      stem: "She (    ) the station at noon.",
      ja: "彼女は正午に駅に近づいた。",
      choices: ["approached", "approached to", "arrived", "reached to"],
      answer: 0,
      why: "approach は他動詞。",
      trap: "approach to にしない",
      hints: "not-an-array",
    },
    "s1-2",
    "national"
  );
  assert.deepEqual(quiz.hints, []);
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
    () => callGeminiGenerate_({}, { apiKey: "", model: "gemini-2.5-flash-lite" }),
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
    { apiKey: "dummy-key", model: "gemini-2.5-flash-lite" },
    { fetchFn: fakeFetch, sleepFn: () => {} }
  );
  assert.equal(calls, 2);
  assert.match(out, /"summary":"ok"/);
});

test("runGeminiAssist_ end-to-end with mocked fetch", () => {
  let capturedUrl = "";
  const fakeFetch = (url) => {
    capturedUrl = url;
    return {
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
    };
  };
  const pack = runGeminiAssist_(
    { words: [{ wid: "w1", word: "prevent", meaning: "妨げる" }], level: "march" },
    { config: { apiKey: "dummy", model: GEMINI_DEFAULT_MODEL }, fetchFn: fakeFetch, sleepFn: () => {} }
  );
  assert.match(capturedUrl, /models\/gemini-2\.5-flash-lite:generateContent/);
  assert.equal(pack.model, "gemini-2.5-flash-lite");
  assert.equal(pack.items.length, 1);
  assert.equal(pack.items[0].wid, "w1");
});
