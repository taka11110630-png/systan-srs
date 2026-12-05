// ===== Gemini API 連携モジュール (GeminiService.js) =====
// GAS Script Properties:
//   GEMINI_API_KEY : Gemini API key (required for gemini_assist)
//   GEMINI_MODEL   : Optional model ID (default: gemini-2.5-flash-lite)

const GEMINI_DEFAULT_MODEL = 'gemini-2.5-flash-lite';
const GEMINI_MAX_WORDS = 10;
const GEMINI_ALLOWED_FAMILIES = [
  'transitive_trap',
  'intrans_prep',
  'svoo_vs_to',
  'svoc',
  'from_family',
  'with_family',
  'of_family',
  'as_family',
  'vocab_confusable',
  'inanimate_subject',
  'stage5_polysemy',
  'stage3_usage',
  'composition_trap'
];
const GEMINI_ALLOWED_LEVELS = ['common', 'march', 'national'];

function getGeminiConfig_() {
  const props = PropertiesService.getScriptProperties();
  const apiKey = String(props.getProperty('GEMINI_API_KEY') || '').trim();
  const model = String(props.getProperty('GEMINI_MODEL') || GEMINI_DEFAULT_MODEL).trim() || GEMINI_DEFAULT_MODEL;
  return { apiKey, model };
}

function trimStr_(val, maxLen) {
  return String(val || '').replace(/\s+/g, ' ').trim().slice(0, maxLen);
}

function sanitizeGeminiWords_(rawWords) {
  if (!Array.isArray(rawWords)) return [];
  const out = [];
  for (let i = 0; i < rawWords.length && out.length < GEMINI_MAX_WORDS; i++) {
    const item = rawWords[i];
    if (!item || typeof item !== 'object') continue;
    const wid = trimStr_(item.wid || item.id, 64);
    const word = trimStr_(item.word || item.w, 64);
    const meaning = trimStr_(item.meaning || item.m, 160);
    if (!wid || !word) continue;
    const patterns = Array.isArray(item.patterns)
      ? item.patterns.map((p) => trimStr_(p, 60)).filter(Boolean).slice(0, 3)
      : [];
    const errTags = Array.isArray(item.errTags)
      ? item.errTags.map((t) => trimStr_(t, 40)).filter(Boolean).slice(0, 5)
      : [];
    out.push({
      wid,
      word,
      pos: trimStr_(item.pos, 24),
      meaning,
      patterns,
      errTags,
      lapses: Math.max(0, Math.min(999, Number(item.lapses) || 0)),
      avgMs: Math.max(0, Math.min(60000, Math.round(Number(item.avgMs) || 0))),
      lastGrade: trimStr_(item.lastGrade, 12)
    });
  }
  return out;
}

function buildGeminiResponseSchema_() {
  return {
    type: 'OBJECT',
    required: ['summary', 'items'],
    properties: {
      summary: {
        type: 'STRING',
        description: '今回の弱点傾向の短い総評（日本語1〜2文）'
      },
      items: {
        type: 'ARRAY',
        items: {
          type: 'OBJECT',
          required: ['wid', 'word', 'memo', 'confusion_point', 'check_phrase'],
          properties: {
            wid: { type: 'STRING' },
            word: { type: 'STRING' },
            memo: {
              type: 'STRING',
              description: '短い復習メモ（日本語1〜2文、80字以内目安）'
            },
            confusion_point: {
              type: 'STRING',
              description: '混同注意ポイント（類義語・前置詞・自動詞/他動詞・無生物主語など、日本語1〜2文）'
            },
            check_phrase: {
              type: 'STRING',
              description: '暗唱・確認用の短い英語フレーズ＋日本語訳（1行）'
            },
            hook: {
              type: 'OBJECT',
              properties: {
                kn: { type: 'STRING' },
                et: { type: 'STRING' },
                mn: { type: 'STRING' },
                co: { type: 'STRING' }
              }
            },
            mini_quiz: {
              type: 'OBJECT',
              required: ['family', 'level', 'stem', 'ja', 'choices', 'answer', 'why', 'trap'],
              properties: {
                family: { type: 'STRING', enum: GEMINI_ALLOWED_FAMILIES },
                level: { type: 'STRING', enum: GEMINI_ALLOWED_LEVELS },
                stem: { type: 'STRING' },
                ja: { type: 'STRING' },
                choices: { type: 'ARRAY', items: { type: 'STRING' } },
                answer: { type: 'INTEGER' },
                why: { type: 'STRING' },
                trap: { type: 'STRING' },
                hints: { type: 'ARRAY', items: { type: 'STRING' } }
              }
            }
          }
        }
      }
    }
  };
}

function buildGeminiRequest_(words, options) {
  const opts = options && typeof options === 'object' ? options : {};
  const levelHint = GEMINI_ALLOWED_LEVELS.indexOf(opts.level) >= 0 ? opts.level : 'national';
  const includeQuiz = opts.includeQuiz !== false;
  const wordLines = words.map((w) => {
    const parts = [
      `wid="${w.wid}"`,
      `word="${w.word}"`,
      w.pos ? `pos="${w.pos}"` : '',
      w.meaning ? `meaning="${w.meaning}"` : '',
      w.patterns.length ? `patterns=[${w.patterns.join(' / ')}]` : '',
      w.errTags.length ? `errTags=[${w.errTags.join(', ')}]` : '',
      w.lapses ? `lapses=${w.lapses}` : '',
      w.avgMs ? `avgRecall=${(w.avgMs / 1000).toFixed(1)}s` : '',
      w.lastGrade ? `lastGrade=${w.lastGrade}` : ''
    ].filter(Boolean);
    return `- ${parts.join(' | ')}`;
  }).join('\n');

  const systemInstruction = [
    'あなたは旧帝国大学（東大・京大・阪大など）および難関大入試向けの英語学習コーチです。',
    'システム英単語・スタディサプリ英語の標準的な語法・文法の根拠を優先してください。',
    '不確かな語源は捏造せず、不明な場合は hook.et を空文字 "" にしてください。',
    'mini_quiz の choices は必ず異なる4つの選択肢にし、answer は正解の0始まり整数(0〜3)にしてください。',
    'mini_quiz.hints には、正解語句を直接書かずに段階的に導く短い日本語ヒントを3つ含めてください。',
    '出力は指定された JSON スキーマに厳密に従ってください。'
  ].join('\n');

  const userPrompt = [
    `以下の弱点・直近復習単語（${words.length}語）について、復習支援データをJSONで生成してください。`,
    `目標レベル目安: ${levelHint}（common=共通テスト / march=難関私大 / national=旧帝大二次）`,
    includeQuiz
      ? '各語に「memo（短い復習メモ）」「confusion_point（混同注意ポイント）」「check_phrase（確認フレーズ）」「hook（任意）」「mini_quiz（空欄 (    ) を1つ含む4択問題）」を含めてください。'
      : '各語に「memo（短い復習メモ）」「confusion_point（混同注意ポイント）」「check_phrase（確認フレーズ）」「hook（任意）」を含めてください（mini_quiz は省略可）。',
    '',
    '### 対象単語',
    wordLines
  ].join('\n');

  const generationConfig = {
    temperature: 0.3,
    responseMimeType: 'application/json',
    responseSchema: buildGeminiResponseSchema_()
  };

  const modelName = String(opts.model || GEMINI_DEFAULT_MODEL);
  if (modelName.indexOf('gemini-2.5-flash') === 0) {
    generationConfig.thinkingConfig = { thinkingBudget: 0 };
  }

  return {
    systemInstruction: {
      parts: [{ text: systemInstruction }]
    },
    contents: [
      {
        role: 'user',
        parts: [{ text: userPrompt }]
      }
    ],
    generationConfig
  };
}

function extractGeminiJsonText_(rawText) {
  const src = String(rawText || '').trim();
  if (!src) return '';
  try {
    JSON.parse(src);
    return src;
  } catch (_) {}

  const fenceMatch = src.match(/`{3}(?:json)?\s*([\s\S]*?)`{3}/i);
  if (fenceMatch && fenceMatch[1]) {
    const inner = fenceMatch[1].trim();
    try {
      JSON.parse(inner);
      return inner;
    } catch (_) {}
  }

  const first = src.indexOf('{');
  const last = src.lastIndexOf('}');
  if (first >= 0 && last > first) {
    const sliced = src.slice(first, last + 1).trim();
    try {
      JSON.parse(sliced);
      return sliced;
    } catch (_) {}
  }
  return '';
}

function normalizeGeminiMiniQuiz_(rawQuiz, wid, defaultLevel) {
  if (!rawQuiz || typeof rawQuiz !== 'object') return null;
  const stem = trimStr_(rawQuiz.stem, 320);
  const rawChoices = Array.isArray(rawQuiz.choices) ? rawQuiz.choices : null;
  if (!stem || !rawChoices || rawChoices.length !== 4) return null;

  const choices = rawChoices.map((c) => trimStr_(c, 120));
  const unique = {};
  for (let i = 0; i < choices.length; i++) {
    if (!choices[i] || unique[choices[i]]) return null;
    unique[choices[i]] = true;
  }

  const ans = Number(rawQuiz.answer);
  if (!Number.isInteger(ans) || ans < 0 || ans > 3) return null;

  const family = GEMINI_ALLOWED_FAMILIES.indexOf(rawQuiz.family) >= 0
    ? rawQuiz.family
    : 'vocab_confusable';
  const level = GEMINI_ALLOWED_LEVELS.indexOf(rawQuiz.level) >= 0
    ? rawQuiz.level
    : (GEMINI_ALLOWED_LEVELS.indexOf(defaultLevel) >= 0 ? defaultLevel : 'national');

  const trapRaw = trimStr_(rawQuiz.trap, 200);
  const trap = trapRaw
    ? (trapRaw.indexOf('⚠️') === 0 ? trapRaw : `⚠️ ${trapRaw}`)
    : '⚠️ 文脈と語法の型を確認して選びましょう';

  const hints = Array.isArray(rawQuiz.hints)
    ? rawQuiz.hints
        .filter((h) => typeof h === 'string')
        .map((h) => trimStr_(h, 200))
        .filter(Boolean)
        .slice(0, 4)
    : [];

  return {
    id: `gem-${wid}-${Date.now().toString(36)}`,
    wid,
    family,
    level,
    stem,
    ja: trimStr_(rawQuiz.ja, 240),
    choices,
    answer: ans,
    why: trimStr_(rawQuiz.why, 280),
    trap,
    confusable_wids: [],
    hints
  };
}

function parseAndNormalizeGeminiPack_(rawText, inputWords, meta) {
  const jsonText = extractGeminiJsonText_(rawText);
  if (!jsonText) {
    throw new Error('GEMINI_INVALID_JSON: Gemini から有効な JSON を取得できませんでした');
  }

  let parsed;
  try {
    parsed = JSON.parse(jsonText);
  } catch (err) {
    throw new Error(`GEMINI_INVALID_JSON: ${err.message}`);
  }

  if (!parsed || typeof parsed !== 'object' || !Array.isArray(parsed.items)) {
    throw new Error('GEMINI_INVALID_SCHEMA: items 配列が含まれていません');
  }

  const inputByWid = {};
  const inputByWord = {};
  for (let i = 0; i < inputWords.length; i++) {
    const w = inputWords[i];
    inputByWid[w.wid] = w;
    inputByWord[w.word.toLowerCase()] = w;
  }

  const defaultLevel = (meta && meta.level) || 'national';
  const items = [];
  const seenWids = {};

  for (let i = 0; i < parsed.items.length; i++) {
    const raw = parsed.items[i];
    if (!raw || typeof raw !== 'object') continue;
    const rawWid = trimStr_(raw.wid, 64);
    const rawWord = trimStr_(raw.word, 64);
    const matched = inputByWid[rawWid] || inputByWord[rawWord.toLowerCase()];
    if (!matched || seenWids[matched.wid]) continue;
    seenWids[matched.wid] = true;

    const memo = trimStr_(raw.memo, 240);
    const confusionPoint = trimStr_(raw.confusion_point, 260);
    const checkPhrase = trimStr_(raw.check_phrase, 220);
    if (!memo && !confusionPoint && !checkPhrase) continue;

    let hook = null;
    if (raw.hook && typeof raw.hook === 'object') {
      const kn = trimStr_(raw.hook.kn, 140);
      const et = trimStr_(raw.hook.et, 180);
      const mn = trimStr_(raw.hook.mn, 160);
      const co = trimStr_(raw.hook.co, 60);
      if (kn || et || mn || co) {
        hook = { kn, et, mn, co, src: 'gemini' };
      }
    }

    const miniQuiz = normalizeGeminiMiniQuiz_(raw.mini_quiz, matched.wid, defaultLevel);

    items.push({
      wid: matched.wid,
      word: matched.word,
      meaning: matched.meaning,
      memo: memo || `${matched.word} の意味・語法を再確認しましょう。`,
      confusion_point: confusionPoint || '類似語・前置詞との組み合わせに注意。',
      check_phrase: checkPhrase,
      hook,
      mini_quiz: miniQuiz
    });
  }

  if (!items.length) {
    throw new Error('GEMINI_EMPTY_RESULT: 有効な復習アイテムを生成できませんでした');
  }

  return {
    version: '1.0',
    generatedAt: (meta && meta.generatedAt) || new Date().toISOString(),
    model: (meta && meta.model) || GEMINI_DEFAULT_MODEL,
    summary: trimStr_(parsed.summary, 280) || `${items.length}語の弱点復習メモを生成しました。`,
    items
  };
}

function callGeminiGenerate_(reqBody, config, deps) {
  const cfg = config || getGeminiConfig_();
  if (!cfg.apiKey) {
    const err = new Error('GEMINI_NOT_CONFIGURED: GAS スクリプトプロパティに GEMINI_API_KEY が設定されていません');
    err.code = 'GEMINI_NOT_CONFIGURED';
    throw err;
  }

  const fetchFn = (deps && deps.fetchFn) || UrlFetchApp.fetch;
  const sleepFn = (deps && deps.sleepFn) || Utilities.sleep;
  const endpoint = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(cfg.model)}:generateContent`;

  const fetchOptions = {
    method: 'post',
    contentType: 'application/json',
    headers: {
      'x-goog-api-key': cfg.apiKey
    },
    payload: JSON.stringify(reqBody),
    muteHttpExceptions: true
  };

  let res = null;
  let code = 0;
  let bodyText = '';

  for (let attempt = 0; attempt < 2; attempt++) {
    res = fetchFn(endpoint, fetchOptions);
    code = res.getResponseCode();
    bodyText = res.getContentText('UTF-8') || '';
    if (code >= 200 && code < 300) break;
    if ((code === 429 || code === 503) && attempt === 0) {
      sleepFn(1200);
      continue;
    }
    break;
  }

  if (code === 401 || code === 403) {
    const err = new Error('GEMINI_AUTH_ERROR: Gemini API キーが無効または権限がありません');
    err.code = 'GEMINI_AUTH_ERROR';
    throw err;
  }
  if (code === 429) {
    const err = new Error('GEMINI_RATE_LIMIT: Gemini API の利用上限に達しました。少し待って再試行してください');
    err.code = 'GEMINI_RATE_LIMIT';
    throw err;
  }
  if (code < 200 || code >= 300) {
    const err = new Error(`GEMINI_HTTP_ERROR (${code}): ${trimStr_(bodyText, 180)}`);
    err.code = 'GEMINI_HTTP_ERROR';
    throw err;
  }

  let envelope;
  try {
    envelope = JSON.parse(bodyText);
  } catch (err) {
    throw new Error(`GEMINI_INVALID_ENVELOPE: ${err.message}`);
  }

  const cand = envelope && Array.isArray(envelope.candidates) && envelope.candidates[0];
  const parts = cand && cand.content && Array.isArray(cand.content.parts) ? cand.content.parts : [];
  const text = parts.map((p) => (p && p.text) || '').join('\n').trim();
  if (!text) {
    const reason = (cand && cand.finishReason) || 'NO_TEXT';
    throw new Error(`GEMINI_EMPTY_RESPONSE: 応答テキストが空でした (${reason})`);
  }
  return text;
}

function runGeminiAssist_(rawPayload, deps) {
  const payload = rawPayload && typeof rawPayload === 'object' ? rawPayload : {};
  const words = sanitizeGeminiWords_(payload.words);
  if (!words.length) {
    throw new Error('GEMINI_BAD_REQUEST: 対象単語が指定されていません');
  }
  const config = (deps && deps.config) || getGeminiConfig_();
  const reqBody = buildGeminiRequest_(words, {
    level: payload.level,
    includeQuiz: payload.includeQuiz !== false,
    model: config.model
  });
  const rawText = callGeminiGenerate_(reqBody, config, deps);
  return parseAndNormalizeGeminiPack_(rawText, words, {
    model: config.model,
    level: payload.level,
    generatedAt: new Date().toISOString()
  });
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    GEMINI_DEFAULT_MODEL,
    GEMINI_MAX_WORDS,
    sanitizeGeminiWords_,
    buildGeminiRequest_,
    extractGeminiJsonText_,
    normalizeGeminiMiniQuiz_,
    parseAndNormalizeGeminiPack_,
    callGeminiGenerate_,
    runGeminiAssist_
  };
}
