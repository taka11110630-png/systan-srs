# systan-srs 学習効率最適化ロードマップ（Phase 1–3 / 全14項目）

> **Machine-Readable Spec**: [`docs/learning_efficiency_roadmap.json`](./learning_efficiency_roadmap.json)
> **BYO Hygiene Policy**: 本ロードマップは厳格な BYO（Bring Your Own Data）方針に基づき、著作権保護対象の語彙・例文・私的単語データを一切含みません。すべての設計・仕様はアプリ内のコードシンボル、FSRS-5 数理モデル、UI 導線、および査読済み認知科学・記憶研究のみを参照します。

---

## 全体サマリー

`systan-srs`（単一ファイル PWA: `index.html` + `sw.js`）における記憶定着効率・想起速度・試験前負荷分散・産出検索・長期転移を最大化するため、全14項目の改善を **Phase 1 → Phase 2 → Phase 3** の順で段階実装します。

| ID | Phase | 優先度 | カテゴリ | タイトル | ステータス |
| :---: | :---: | :---: | :--- | :--- | :--- |
| **#1** | Phase 1 | `high` | SRS数理 | FSRS-5 同日復習（短期安定性式 `w[17]`, `w[18]`）実装＆セッション内重複 `reps` 抑制 | `completed` |
| **#2** | Phase 1 | `high` | 検索努力 | 自動ヒントのデフォルトを OFF（手動要求のみ）へ変更＋12秒オプション追加 | `completed` |
| **#3** | Phase 1 | `high` | 想起速度 | 形式別 `targetTimeSec` 最適化（`en2jp`: 2.5s / `cloze`・`pat_cloze`: 5.0s / `mcq`・`free_recall`: 8.0s）＆速度バー連動 | `completed` |
| **#6** | Phase 1 | `medium` | 試験対策 | 試験日キャップを試験2〜5日前ウィンドウへ負荷分散＆試験当日の `iv=0` 無限ループ解消 | `completed` |
| **#9** | Phase 1 | `enhancement` | 負荷分散 | FSRS 復習間隔への ±5% ファジング導入（確定保存時のみ適用、ボタン表示は安定維持） | `completed` |
| **#4** | Phase 2 | `high` | 産出検索 | 白紙記述（`free_recall` / `pat_cloze`）の任意タイピング入力・自動照合追加、`reps >= 2` からの早期産出移行、`en2jp` の `FSRS_MODE_ALPHA` 分離引下げ | `completed` |
| **#5** | Phase 2 | `medium` | 渋滞耐性 | バックログ時（`totalDueCount > 80`）の出題順を Descending Retrievability（想起確率降順）へ自動切替 | `completed` |
| **#7** | Phase 2 | `medium` | 4択設計 | 4択問題の日本語訳を回答前非表示（ヒント／回答後表示）化＋周回MCQ誤答時のセッション内再テストキュー追加 | `completed` |
| **#8** | Phase 2 | `medium` | 干渉・難語 | `tab-study`（`auto`/`patterns`/`weak`）への `interleaveStudyQueue` 適用、類義語比較の既習後弁別フェーズ推奨化、Leech 閾値統一（`LEECH_THRESHOLD = 3`）＋自動退避＆フック工房誘導 | `completed` |
| **#10** | Phase 3 | `enhancement` | 転移・多義語 | 文脈バリエーション（復習ごとに例文・コロケーション・AI4択文脈を切替） | `completed` |
| **#11** | Phase 3 | `enhancement` | 誤答修正 | 高確信ミス（即答かつ不正解）の自動検出・Hypercorrection 強調フィードバック | `completed` |
| **#12** | Phase 3 | `enhancement` | 精緻化 | Leech語フック工房（Round 2）での1行自作連想・例文入力促進（生成効果） | `completed` |
| **#13** | Phase 3 | `enhancement` | 多重符号化 | 単語＋動詞の型の音読・シャドーイング促進プロンプト（産出効果） | `completed` |
| **#14** | Phase 3 | `enhancement` | 生活リズム | 「夜の新規導入 → 睡眠 → 翌朝の再テスト」2分割セッション運用ガイド・時間帯統計 | `completed` |

---

## フェーズ実行順序と運用ルール

1. **Phase 1（基盤数理・検索努力・速度基準）— 完了・E2E検証済み**
   - `previewNext`・`getStudyTargetTimeSec`・`distributeBeforeExam`・`applyFsrsFuzz`・`autoHint` 初期値を実装し、`sw.js` を `systan-srs-shell-v10` へ更新済み。
   - E2E 検証（`python3 tests/run_e2e.py --tier all`）: **89 passed, 1 skipped**（外部任意ファイル不在の `test_T4_08_real_private_pack_integration_readonly` のみスキップ）、**0 failed**（コンソール/ページエラー 0 件）。
   - 主要追加・更新テスト: `tests/test_tier1_features.py` の `test_T1_52_phase1_learning_efficiency_improvements`、および `tests/test_tier2_boundaries.py` の `test_T2_19_progressive_auto_hints_across_study_and_pquiz`。
   - Phase 2 以降の `FSRS_MODE_ALPHA` 分離や周回 MCQ 再テストの重複 `reps` 防止（`sameSessionRepeat`）は Phase 1 の変更を前提とする。
2. **Phase 2（産出検索・バックログ耐性・4択干渉対策・Leech運用）— 完了・E2E検証済み**
   - `FSRS_MODE_ALPHA.recognition`（`0.65`）・任意タイピング照合・`reps >= 2` 早期移行・`computeCardRetrievability` 降順バックログ救済・4択日本語訳の回答前非表示＆周回MCQ誤答再テスト・`interleaveStudyQueue`＆`LEECH_THRESHOLD = 3` 統一退避・フック工房救済を実装し、`sw.js` を `systan-srs-shell-v11` へ更新済み。
   - E2E 検証（`python3 tests/run_e2e.py --tier all`）: **90 passed, 1 skipped**（外部任意ファイル不在の `test_T4_08_real_private_pack_integration_readonly` のみスキップ）、**0 failed**（コンソール/ページエラー 0 件）。
   - 主要追加・更新テスト: `tests/test_tier1_features.py` の `test_T1_53_phase2_learning_efficiency_improvements`・`test_T1_22`・`test_T1_25`、および `tests/test_tier3_interactions.py` の `test_T3_01`・`test_T3_02`・`test_T3_07`・`test_T3_08`・`test_T3_10`（周回 MCQ 誤答再テストキュー導入対応）。
3. **Phase 3（転移・誤答修正・精緻化・音声産出・睡眠生活リズム）— 完了・E2E検証済み（全14項目完了）**
   - `getContextVariantsForWord` / `getContextVariantForWord` による文脈切替・`isHypercorrectionError` による高確信ミス強調と再テスト導線・Leech 工房1行自作連想プロンプト・`vocalPrompt` / `speakSequence` / `renderVocalPromptHtml` による回答後音読シャドーイング・`recordDailyAnswer` `byPeriod` 時間帯集計と `getSleepConsolidationStats` 睡眠2分割ガイドを実装し、`sw.js` を `systan-srs-shell-v12` へ更新済み。
   - E2E 検証（`python3 tests/run_e2e.py --tier all`）: **91 passed, 1 skipped**（`T4-08` 外部任意ファイル不在のためスキップ）、**0 failed**（全92件、コンソール/ページエラー 0 件）。Phase 1〜3 全14項目完了。
   - 主要追加テスト: `tests/test_tier1_features.py` の `test_T1_54_phase3_learning_efficiency_improvements`。
4. **各 Phase 完了時の必須チェック**
   - `index.html` の `<script>` ブロックに対する構文検査（`node --check`）。
   - `sw.js` の `CACHE_NAME` バンプ（例: `systan-srs-shell-v10` → `v11` → `v12`）および `node --check sw.js`。
   - `python3 tests/run_e2e.py` 全 Tier テストパス＆新規受入基準に対応するテスト追加。
   - 完了項目は本書チェックボックス（`- [x]`）および `docs/learning_efficiency_roadmap.json` の `status` を更新する。

---

## Phase 1: FSRS数理・検索努力・想起速度・試験前負荷分散の基盤修正

- [x] **#1 [completed] FSRS-5 同日復習（短期安定性式 `w[17]`, `w[18]`）実装＆セッション内重複 `reps` 抑制**
  - **優先度**: `high` ｜ **カテゴリ**: SRS数理
  - **課題 (`index.html`)**: `FSRS_W` に定義済みの `FSRS_W[17]` / `FSRS_W[18]` が `previewNext` で未使用。同日再テストや周回4ステップ評価で `elapsedDays ≈ 0` となると長期公式で `retrievability ≈ 1` → `inc ≈ 0` となり、短期安定性更新が行われないまま `reps` の二重加算と `fsrsD` の同日ドリフトが発生する。
  - **対象ファイル**: `index.html`, `sw.js`
  - **対象シンボル**: `FSRS_W`, `previewNext`, `renderLoopFlashCard`, `renderLoopMcqCard`
  - **実装仕様**:
    - `previewNext` で `const isSameDay = !wasNew && sBefore > 0 && Boolean(c.lastReviewTs) && elapsedDays < 1;` を判定する。
    - `isSameDay` が真のとき、難易度は `dNext = dBefore` に固定し、短期安定性式 $S' = S \cdot \exp(w_{17} \cdot (G - 3 + w_{18}))$ を適用する（`grade === "x"` 時は $G=1$ で `Math.min(sBefore, ...)` かつ下限 `0.1`、長期忘却時も経過 `retrievability` を用いて `sBefore` 以下に制限）。
    - `opts.sameSessionRepeat` を追加し、真の場合は `reps` を `(c.reps || 0)` のまま維持する。`renderLoopFlashCard`（ボタンプレビュー・`submitFlashGrade`）および `renderLoopMcqCard`（`handleChoice`）から `sameSessionRepeat: loopState.sessionLogs.some(l => l.wid === w.id)` を渡す。
  - **受入基準**:
    - 既習カードかつ `lastReviewTs` から 1 日未満の再評価で `FSRS_W[17]`, `FSRS_W[18]` による短期安定性更新が適用され、`fsrsD === dBefore` が保たれること。
    - `grade === "x"` 時の `fsrsS` が常に `<= sBefore` かつ `>= 0.1` であること。
    - 同一周回セッション内で同一 `wid` を Round 3 / Round 4 等で再評価しても `reps` が二重加算されないこと。
  - **根拠文献**:
    - Open Spaced Repetition (2024). [The Algorithm (FSRS-5)](https://github.com/open-spaced-repetition/fsrs4anki/wiki/The-Algorithm). *GitHub Wiki*.

- [x] **#2 [completed] 自動ヒントのデフォルトを OFF（手動要求のみ）へ変更＋12秒オプション追加**
  - **優先度**: `high` ｜ **カテゴリ**: 検索努力
  - **課題 (`index.html`)**: `normalizeStateObj`, `getAutoHintCfg`, `bindAutoHintControl`, `renderAutoHintControlHtml` のデフォルトが `{ enabled: true, intervalSec: 3 }`（`buildInitialState` には `autoHint` 未定義）となっており、3秒経過で段階ヒントが自動開示される。これにより検索努力が弱まり、`masteredFreeRecall`（`hintsUsed === 0`）達成や周回即答判定（ヒント使用で強制 `tri` 降格）が阻害される。
  - **対象ファイル**: `index.html`, `sw.js`
  - **対象シンボル**: `buildInitialState`, `normalizeStateObj`, `getAutoHintCfg`, `bindAutoHintControl`, `renderAutoHintControlHtml`
  - **実装仕様**:
    - `buildInitialState` に `autoHint: { enabled: false, intervalSec: 5 }` を追加し、`normalizeStateObj`, `getAutoHintCfg`, `bindAutoHintControl` のフォールバックを `{ enabled: false, intervalSec: 5 }`（秒数既定 `5`）へ統一する。
    - `renderAutoHintControlHtml` で `<option value="off">OFF（手動のみ・推奨）</option>` を先頭にし、`3`（3秒ごと）、`5`（5秒ごと）、`8`（8秒ごと）、`12`（12秒ごと）を提供する。
  - **受入基準**:
    - 新規初期化・空状態正規化後の `state.autoHint` が `{ enabled: false, intervalSec: 5 }` であること。
    - 待機画面の自動ヒントセレクタで `OFF（手動のみ・推奨）` が先頭・初期選択され、`3` / `5` / `8` / `12` 秒が選べること。
    - 初期状態では時間経過でヒントが自動展開されず、手動クリックまたは `H` / `E` キーでのみ開示されること。
  - **根拠文献**:
    - Pyc, M. A., & Rawson, K. A. (2009). [Testing the retrieval effort hypothesis: Does greater difficulty correctly recalling information lead to higher levels of memory?](https://eric.ed.gov/?id=EJ834321). *Journal of Memory and Language*, 60(4), 437–447.

- [x] **#3 [completed] 形式別 `targetTimeSec` 最適化（`en2jp`: 2.5s / `cloze`・`pat_cloze`: 5.0s / `mcq`・`free_recall`: 8.0s）＆速度バー連動**
  - **優先度**: `high` ｜ **カテゴリ**: 想起速度
  - **課題 (`index.html`)**: `recommendFsrsRating` や Study 系の呼び出しが `targetTimeSec = 15` を固定値としており、`en2jp` で 12.0秒かかっても Easy（「即答！」）と推奨され 1.2s / 2.0s の自動化目標と乖離している。また `startLatency` が 4000ms 固定スケールで、`renderLoopFlashCard` の `loopStudyMode` も `loopState.round === 3` 依存で単発 `ja2en` が `free_recall` 扱いにならない。
  - **対象ファイル**: `index.html`, `sw.js`
  - **対象シンボル**: `getStudyTargetTimeSec`, `recommendFsrsRating`, `startLatency`, `renderStudy`, `revealCard`, `submitGrade`, `renderPatternQuiz`, `renderLoopFlashCard`, `renderLoopMcqCard`
  - **実装仕様**:
    - `getStudyTargetTimeSec(cardMode)` を新設する（`en2jp`/`en2ja`: `latThresholds.en2ja.fast / 1000 / 0.8` で既定 `2.5s`、`pat_cloze`/`cloze`/`fill_in_blank`: `5.0s`、`mcq`/`multiple_choice`: `latThresholds.mcq.pass / 1000` で既定 `8.0s`、`free_recall`/`ja2en`: `8.0s`）。
    - `recommendFsrsRating` の既定 `targetTimeSec` を `2.5` に変更し、`startLatency` の進捗バー幅と緑/黄/赤しきい値を `targetSec * 0.8 * 1000`・`targetSec * 1.5 * 1000` で動的スケールする。
    - `renderStudy` / `revealCard` / `submitGrade` / `renderPatternQuiz`（`pat_cloze`）/ `renderLoopFlashCard`（`fmt === "ja2en"` で `free_recall` 判定）/ `renderLoopMcqCard`（`mcq`）すべてに `getStudyTargetTimeSec(...)` を連動させる。
  - **受入基準**:
    - `getStudyTargetTimeSec` が既定閾値で `en2jp`=`2.5`、`cloze`/`pat_cloze`=`5.0`、`mcq`/`free_recall`/`ja2en`=`8.0` を返すこと。
    - `en2jp` で 1.8s は `easy`、3.0s は `ok`、4.0s は `tri` が推奨され、12.0s で `easy` 推奨にならないこと。
    - `startLatency` バーが形式ごとの `targetSec * 1.5` 秒スケールで色・幅を更新すること。
    - 単発フォーカス `ja2en` が `mode: "free_recall"` かつ `targetTimeSec: 8.0` で処理され `masteredFreeRecall` を達成できること。
  - **根拠文献**:
    - Mettler, E., Massey, C. M., & Kellman, P. J. (2016). [A comparison of adaptive and fixed schedules of practice](https://pmc.ncbi.nlm.nih.gov/articles/PMC6028005/). *Journal of Experimental Psychology: General*, 145(7), 897–917.

- [x] **#6 [completed] 試験日キャップを試験2〜5日前ウィンドウへ負荷分散＆試験当日の `iv=0` 無限ループ解消**
  - **優先度**: `medium` ｜ **カテゴリ**: 試験対策
  - **課題 (`index.html`)**: `previewNext` の旧試験日キャップは `ivDays > daysToExam` を一律 `daysToExam` へ丸めていたため、試験当日に全成熟語が集中し、`daysToExam === 0` の日には `iv = 0`（`due = todayStr(0)`）となり同日無限ループを引き起こしていた。また旧 `getDaysUntilExam()` は `"T23:59:59"` と `Math.ceil` により時刻次第で暦日と 1 日ズレる問題があった。
  - **対象ファイル**: `index.html`, `sw.js`
  - **対象シンボル**: `distributeBeforeExam`, `previewNext`, `getDaysUntilExam`, `dateDiffDays`
  - **実装仕様**:
    - `getDaysUntilExam()` を `new Date(fs.examDate + "T00:00:00")` 検証＋暦日ベースの `dateDiffDays(fs.examDate, todayStr(0))` へ修正し、時刻に依存せず `todayStr(0)` で `0`、`todayStr(20)` で `20` を厳密返却する。
    - `distributeBeforeExam(ivDays, daysToExam, cardId = "")` を追加する。
    - `daysToExam <= 0` では `Math.max(1, ivDays)` を返して `iv = 0` ループを解消。`ivDays < daysToExam` はそのまま返し、`daysToExam <= 2` は `1` を返す。
    - `daysToExam >= 3` かつ `ivDays >= daysToExam` では `[max(1, daysToExam - 5) .. max(winStart, daysToExam - 2)]` の各日の `state.cards` 既定件数（自身を除外）を集計し、最小負荷日（同数は `cardId` ハッシュで決定的タイブレーク）を選ぶ。
  - **受入基準**:
    - `getDaysUntilExam()` が試験当日に `0`、N 日後に `N` を厳密に返すこと。
    - `daysToExam <= 0` でも `iv >= 1` となり当日無限ループしないこと。
    - `daysToExam === 10` で `ivDays >= 10` のカードが試験 2〜5 日前（`5〜8` 日後）の最小負荷日に分散されること。
    - `daysToExam` が `1` または `2` で `ivDays >= daysToExam` の場合は `1` が返ること。
  - **根拠文献**:
    - Cepeda, N. J., Vul, E., Rohrer, D., Wixted, J. T., & Pashler, H. (2008). [Spacing effects in learning: A temporal ridgeline of optimal retention](https://pubmed.ncbi.nlm.nih.gov/19076480/). *Psychological Science*, 19(11), 1095–1102.

- [x] **#9 [completed] FSRS 復習間隔への ±5% ファジング導入（確定保存時のみ適用、ボタン表示は安定維持）**
  - **優先度**: `enhancement` ｜ **カテゴリ**: 負荷分散
  - **課題 (`index.html`)**: `fsrsIntervalFromStability` が完全に決定論的な整数を返すため、同日に導入された単語群が将来の同一日に集中して復習スパイクや出題順の手がかり固定化を招いている。
  - **対象ファイル**: `index.html`, `sw.js`
  - **対象シンボル**: `applyFsrsFuzz`, `fsrsIntervalFromStability`, `previewNext`
  - **実装仕様**:
    - `applyFsrsFuzz(ivDays)` を追加する（`<= 2` 日はファズなし、`3` 日は `±1` 日、`>= 4` 日は `±max(1, round(base * 0.05))` で下限 `2` 日）。
    - `previewNext` 内では `opts.applyFuzz` が真のときのみ `distributeBeforeExam` の前に適用し、ボタンプレビュー表示では安定値を保ち、確定保存箇所（`submitGrade`, `doGrade`, `submitFlashGrade`, `handleChoice`）でのみ `applyFuzz: true, cardId` を渡す。
  - **受入基準**:
    - `applyFsrsFuzz` が 1〜2 日は固定、3 日は `[2, 4]`、40 日は `[38, 42]` の範囲を返すこと。
    - `opts.applyFuzz` なしの `previewNext` は常に決定的でボタンラベルが揺れないこと。
    - 評価確定時には `applyFuzz: true` が適用され、大量バッチの復習日が近傍日に分散されること。
  - **根拠文献**:
    - Anki Manual. [Studying - Fuzz Factor](https://docs.ankiweb.net/manual/studying). *Anki Documentation*.

---

## Phase 2: 産出検索強化・渋滞耐性・4択設計・干渉＆難語運用

- [x] **#4 [completed] 白紙記述（`free_recall` / `pat_cloze`）の任意タイピング入力・自動照合追加、`reps >= 2` からの早期産出移行、`en2jp` の `FSRS_MODE_ALPHA` 分離引下げ**
  - **優先度**: `high` ｜ **カテゴリ**: 産出検索
  - **課題 (`index.html`)**: `free_recall`・`pat_cloze`・周回 `ja2en` にタイピング入力欄がなく心内想起のみで採点するため綴りや前置詞・型の取りこぼしを検知できない。また `selectAdaptiveCardMode` は `reps >= 4 && s >= 14` まで `free_recall` に進まず、`en2jp` も `FSRS_MODE_ALPHA.fill_in_blank` (`0.85`) を共有して受動再認だけで安定性 `S` が過大上昇する。
  - **対象ファイル**: `index.html`, `sw.js`
  - **対象シンボル**: `FSRS_MODE_ALPHA`, `getStudyTargetTimeSec`, `selectAdaptiveCardMode`, `previewNext`, `normalizeRecallText`, `levenshteinDist`, `evaluateTypedRecall`, `renderTypedRecallFeedbackHtml`, `renderStudy`, `revealCard`, `submitGrade`, `renderLoopFlashCard`, `extractVerbSkeletons`, `getPrimaryVerbPattern`, `isTypingOrModalOpen`
  - **実装仕様**:
    - `FSRS_MODE_ALPHA` に受動再認用の低係数（例: `recognition: 0.65`）を新設し、`en2jp` は `recognition`、`cloze`/`pat_cloze` は `fill_in_blank` (`0.85`)、`free_recall`/`ja2en` は `free_recall` (`1.2`)、`mcq` は `multiple_choice` (`0.6`) へ分離する。
    - `selectAdaptiveCardMode` を調整し、`reps >= 2` の段階から早期に `pat_cloze` / `cloze` / `free_recall` へ移行できるようにする。
    - `free_recall`・`pat_cloze`・周回 `ja2en` に任意テキスト入力欄を追加し、正規化比較ヘルパーで語本体・動詞型骨格（`extractVerbSkeletons`）との一致判定と差分フィードバックを行う（空欄のまま開示すれば従来の心内想起も継続利用可能）。
  - **受入基準**:
    - 同一条件で `en2jp` の安定性増加幅が `pat_cloze`/`cloze` および `free_recall` より明確に小さいこと。
    - `adaptiveApplied: true` のもと `reps === 2` のカードが `en2jp` から `pat_cloze` / `cloze` 等の産出・穴埋め形式へ遷移すること。
    - `free_recall` / `pat_cloze` / 周回 `ja2en` でテキスト入力＋Enter により自動照合バッジと差分が表示され、空欄時の開示ショートカットも阻害しないこと。
  - **根拠文献**:
    - Karpicke, J. D., & Roediger, H. L. (2008). [The critical importance of retrieval for learning](https://pubmed.ncbi.nlm.nih.gov/18276894/). *Science*, 319(5865), 966–968.
    - Webb, S. (2005). [Receptive and productive vocabulary learning: The effects of reading and writing on word knowledge](https://www.cambridge.org/core/journals/studies-in-second-language-acquisition/article/receptive-and-productive-vocabulary-learning-the-effects-of-reading-and-writing-on-word-knowledge/DDF362AE7B13D1949B1CD591DA2F3414). *Studies in Second Language Acquisition*, 27(1), 33–52.
    - Sundqvist, M. L., Mäntylä, T., & Jönsson, F. U. (2017). [Assessing Boundary Conditions of the Testing Effect: On the Relative Efficacy of Covert vs. Overt Retrieval](https://pmc.ncbi.nlm.nih.gov/articles/PMC5478738/). *Frontiers in Psychology*, 8, 1018 (discussing Putnam & Roediger, 2013; cf. Tauber et al., 2018).

- [x] **#5 [completed] バックログ時（`totalDueCount > 80`）の出題順を Descending Retrievability（想起確率降順）へ自動切替**
  - **優先度**: `medium` ｜ **カテゴリ**: 渋滞耐性
  - **課題 (`index.html`)**: `getDueItems(limit = 80)` が常に `overdueRatio` 降順（最も遅れた＝想起確率が低い語を先頭）で 80 語を抽出するため、未消化が 80 語を超えると忘却済みの難語に時間を奪われ、まだ救済可能な語まで連鎖的に忘却域へ落ちる。
  - **対象ファイル**: `index.html`, `sw.js`
  - **対象シンボル**: `computeCardRetrievability`, `getTotalDueCount`, `getDueItems`, `buildQueue`, `renderStats`, `renderStudy`
  - **実装仕様**:
    - FSRS-5 忘却曲線に基づく現在想起確率算出ヘルパー（`computeCardRetrievability`）を追加する。
    - `getDueItems(limit = 80)` で対象期限到来総数が 80 語超（`totalDueCount > 80`）のとき、ソート順を `retrievability` 降順（思い出しやすい語を先に処理して総キューを圧縮）へ自動切替し、`<= 80` 語時は従来の `overdueRatio` 降順を維持する。
    - `renderStats`（`#statDueSub`）および Study 待機画面に「想起確率降順（バックログ救済）」稼働中を表示する。
  - **受入基準**:
    - 期限到来語数 `<= 80` では `overdueRatio` 降順が維持されること。
    - 期限到来語数 `> 80` では `getDueItems(80)` が算出 `retrievability` の降順（非増加順）で80語を返すこと。
    - バックログ状態で UI 上に切替通知が表示されること。
  - **根拠文献**:
    - Anki / FSRS Contributors (2024). [Make descending retrievability the default sort order (Anki Issue #3460)](https://github.com/ankitects/anki/issues/3460). *GitHub*.

- [x] **#7 [completed] 4択問題の日本語訳を回答前非表示（ヒント／回答後表示）化＋周回MCQ誤答時のセッション内再テストキュー追加**
  - **優先度**: `medium` ｜ **カテゴリ**: 4択設計
  - **課題 (`index.html`)**: `renderStudy`（MCQ）と `renderLoopMcqCard` が回答前から問題文下に日本語訳（`mcq.ja`）を露出しており、英語文脈や語法判断を経ずに訳語照合で正答できてしまう。また `renderLoopMcqCard` の `handleChoice` には誤答時のセッション内再テストキュー追加がなく、誤った誘惑選択肢による干渉を同一セッション内で上書き修正できない。
  - **対象ファイル**: `index.html`, `sw.js`
  - **対象シンボル**: `buildInitialState`, `normalizeStateObj`, `renderStudy`, `renderLoopTab`, `renderLoopMcqCard`, `buildThreeStepHints`, `renderStepHintsSectionHtml`
  - **実装仕様**:
    - Study MCQ と Loop MCQ の双方で、選択確定前は `.mcq-stem-ja` を隠蔽し（手動ヒント要求時または選択後のフィードバック枠にのみ表示）、英語文脈からの検索を強制する。
    - `renderLoopMcqCard` の `handleChoice` で `!isCorrect` の場合、元 `deckEntry` の B2 重複採点ガードを侵害しない独立エントリ（`{ wid: w.id, fmt: "mcq", clozeItem: deckEntry.clozeItem || null, isRetry: true }`）を数問後（例: `idx + 4`）に挿入し、セッション内再テスト上限を設ける（回答時は #1 の `sameSessionRepeat` で `reps` 重複防止）。
  - **受入基準**:
    - 選択肢クリック前の MCQ カード DOM 内に `mcq.ja` の日本語訳が表示されないこと。
    - 選択肢クリック後のフィードバックに日本語訳・解説・罠・見出し語が表示されること。
    - `renderLoopMcqCard` で誤答すると同セッション後半に未回答の再テストカードが挿入され、B2 ガードと干渉せず再解答できること。
  - **根拠文献**:
    - Roediger, H. L., & Marsh, E. J. (2005). [The positive and negative consequences of multiple-choice testing](https://pubmed.ncbi.nlm.nih.gov/16248758/). *Journal of Experimental Psychology: Learning, Memory, and Cognition*, 31(5), 1155–1159.
    - Butler, A. C., & Roediger, H. L. (2008). [Feedback enhances the positive effects and reduces the negative effects of multiple-choice testing](https://pubmed.ncbi.nlm.nih.gov/18491500/). *Memory & Cognition*, 36(3), 604–616.

- [x] **#8 [completed] `tab-study`（`auto`/`patterns`/`weak`）への `interleaveStudyQueue` 適用、類義語比較の既習後弁別フェーズ推奨化、Leech 閾値統一（`LEECH_THRESHOLD = 3`）＋自動退避＆フック工房誘導**
  - **優先度**: `medium` ｜ **カテゴリ**: 干渉・難語
  - **課題 (`index.html`)**: (1) `buildQueue`（`auto`/`patterns`/`weak`）が交差配置を行わず類似型・意味グループが連続出題されやすい。(2) Study 待機画面が学習前の段階から類義語グループ比較を促している。(3) Leech 基準が `lapses >= 4`（`renderStudy`, `renderWordList`, `#filterStatus`）と `lapses >= 3`（`renderSchedule`, `selectLoopCandidates`, `renderLoopControlsUI`）で分裂しており、自動退避（キュー隔離）や記憶フック工房への直接導線がない。
  - **対象ファイル**: `index.html`, `sw.js`
  - **対象シンボル**: `LEECH_THRESHOLD`, `studySigOf`, `interleaveStudyQueue`, `buildQueue`, `getDueItems`, `getTotalDueCount`, `previewNext`, `renderStudy`, `submitGrade`, `renderSynonyms`, `renderSchedule`, `renderWordList`, `selectLoopCandidates`, `renderLoopControlsUI`, `openLeechWorkshop`, `renderHookWorkshopCard`, `openWordModal`
  - **実装仕様**:
    - `studySigOf` と優先度保持交差ヘルパー `interleaveStudyQueue` を追加し、`buildQueue` の `auto`（選択済み最大80語の適応モード保持交差配列、バックログ時は lookahead=4）・`patterns`・`weak` に適用する。
    - Study 待機画面・`tab-synonyms` の誘導表現を「既習後の混同弁別フェーズ」へ改め、`#synCatBar` の `learned` フィルタと既習数バッジで弁別導線を強化する。
    - 単一定数 `LEECH_THRESHOLD = 3` を定義して全画面・全フィルタの判定と表示ラベルを統一し、確定保存時（`autoSuspendLeech: true`）に `leechSuspended` フラグで通常 `getDueItems` / `getTotalDueCount` / 7日予測から自動退避しつつ、`openLeechWorkshop` でフック工房（`workshop`）へワンタップ送出・解除ボタン（再退避猶予付き）で復帰できる導線を実装する。
  - **受入基準**:
    - `buildQueue('auto'|'patterns'|'weak')` が `interleaveStudyQueue` により同一意味グループ・動詞型シグネチャの連続を最小化すること。
    - `tab-study` と `tab-synonyms` のガイドが既習後弁別フェーズとして整合していること。
    - 全タブ・フィルタ・バッジの Leech 閾値が単一定数 `LEECH_THRESHOLD = 3` に統一されていること。
    - Leech 到達カードが通常復習キューから退避され、UI からフック工房（`workshop`）へ直接遷移し解除できること。
  - **根拠文献**:
    - Brunmair, M., & Richter, T. (2019). [Similarity matters: A meta-analysis of interleaved learning and its moderators](https://pubmed.ncbi.nlm.nih.gov/31556629/). *Psychological Bulletin*, 145(11), 1029–1052.
    - Tinkham, T. (1993). [The effect of semantic clustering on the learning of second language vocabulary](https://eric.ed.gov/?id=EJ472775). *System*, 21(3), 371–380.

---

## Phase 3: 転移・高確信誤答修正・精緻化・音読・生活リズム最適化

- [x] **#10 [completed] 文脈バリエーション（復習ごとに例文・コロケーション・AI4択文脈を切替）**
  - **優先度**: `enhancement` ｜ **カテゴリ**: 転移・多義語
  - **課題 (`index.html`)**: 通常学習や周回フラッシュカードは常に単一の `w.ph` しか出せず、MCQ もセッションカウンタ剰余のみで `extPack.cloze` を参照するため、復習のたびに同一文脈へ固定化されて多義語・初見文脈への転移が起きにくい。
  - **対象ファイル**: `index.html`, `sw.js`
  - **対象シンボル**: `getContextVariantsForWord`, `getContextVariantForWord`, `renderContextBoxHtml`, `buildStudyMcqForWord`, `buildMcqForWord`, `renderStudy`, `renderLoopFlashCard`, `getLatestAiReviewForWord`, `previewNext`
  - **実装仕様**:
    - `w.ph`、`extPack.cloze`、`aiReviews` の `check_phrase`、`w.pt` コロケーションを束ねる文脈取得ヘルパー（`getContextVariantsForWord` / `getContextVariantForWord`）と表示UI（`renderContextBoxHtml`）およびカード別ローテーション状態（`c.ctxIdx` / `lastClozeId`）を導入し、確定コミットごと（`advanceContext: true`）に異なる文脈（回答前ネタバレ防止マスク付き）へ自動切替＋「🔀 別の文脈」手動切替を提供する。
  - **受入基準**:
    - 複数文脈を持つ語を繰り返し復習・MCQ 出題したとき、直前と異なる文脈・問題文が提示されること。
    - 切替後の全出力形式で回答前ネタバレ防止が維持されること。
  - **根拠文献**:
    - Bolger, D. J., Balass, M., Landen, E., & Perfetti, C. A. (2008). [Context variation and definitions in learning the meanings of words](https://www.tandfonline.com/doi/abs/10.1080/01638530701792826). *Discourse Processes*, 45(2), 122–159.

- [x] **#11 [completed] 高確信ミス（即答かつ不正解）の自動検出・Hypercorrection 強調フィードバック**
  - **優先度**: `enhancement` ｜ **カテゴリ**: 誤答修正
  - **課題 (`index.html`)**: 現在は正解時のみ `isFast` を判定しており、ヒントなし・即答閾値内（`ms <= th.fast`）で自信満々に誤答した「高確信ミス」を検出・強調するフィードバック機構がない。
  - **対象ファイル**: `index.html`, `sw.js`
  - **対象シンボル**: `isHypercorrectionError`, `renderStudy`, `submitGrade`, `renderLoopMcqCard`, `renderLoopFlashCard`, `renderLoopSummary`, `getLatThresholds`, `recordLatency`
  - **実装仕様**:
    - `isHypercorrectionError` により `!isCorrect && timed && ms <= th.fast && !hintUsed`（およびフラッシュカード高速開示後の `x` 評価）を高確信ミス（`hyperError`）として検出し、誤答選択肢と正解・`trap` の対比を強調表示して `sessionLogs` / `latLog` へ記録、`renderLoopSummary` で高確信ミス語一覧と `#sumRetestHyperBtn` 優先再テストを促す。
  - **受入基準**:
    - タイマーON・ヒント未使用かつ `ms <= th.fast` での MCQ 誤答時に Hypercorrection 強調UIが表示されること。
    - 遅延誤答（`ms > th.fast`）やヒント使用後誤答では発火しないこと。
  - **根拠文献**:
    - Butterfield, B., & Metcalfe, J. (2001). [Errors committed with high confidence are hypercorrected](https://pubmed.ncbi.nlm.nih.gov/11713883/). *Journal of Experimental Psychology: Learning, Memory, and Cognition*, 27(6), 1491–1494.

- [x] **#12 [completed] Leech語フック工房（Round 2）での1行自作連想・例文入力促進（生成効果）**
  - **優先度**: `enhancement` ｜ **カテゴリ**: 精緻化
  - **課題 (`index.html`)**: `renderHookWorkshopCard` は3軸フック入力欄を備えるものの、未記入のままでも素通りできるため、Leech 語に対して既成情報を見るだけの受動確認に終わりやすい。
  - **対象ファイル**: `index.html`, `sw.js`
  - **対象シンボル**: `renderHookWorkshopCard`, `saveUserHook`, `renderMergedHookPanelHtml`, `openWordModal`
  - **実装仕様**:
    - Leech 語かつ自作フック・メモが空のとき、`renderHookWorkshopCard`（および `openWordModal`）に1行自作連想・短文入力を促すキューとフォーカス誘導（スキップ選択肢も併設しブロックはしない）を追加し、入力完了時に `userHooks` / `note` へ即座に保存・視覚フィードバックを行う。
  - **受入基準**:
    - Round 2 工房で Leech 語かつ未記入時に 1 行連想入力プロンプトが強調表示され、入力後 `userHooks`/`note` へ永続保存されること。
    - スキップ操作で入力なし進行も可能であること。
  - **根拠文献**:
    - Slamecka, N. J., & Graf, P. (1978). [The generation effect: Delineation of a phenomenon](https://www.researchgate.net/publication/232485723_The_generation_effect_Delineation_of_a_phenomenon). *Journal of Experimental Psychology: Human Learning and Memory*, 4(6), 592–604.

- [x] **#13 [completed] 単語＋動詞の型の音読・シャドーイング促進プロンプト（産出効果）**
  - **優先度**: `enhancement` ｜ **カテゴリ**: 多重符号化
  - **課題 (`index.html`)**: 音声再生機能（`speak`）は単発確認に留まり、回答開示後に単語＋動詞の型＋ミニフレーズを声に出して復唱・シャドーイングさせる導線がない。
  - **対象ファイル**: `index.html`, `sw.js`
  - **対象シンボル**: `speak`, `speakSequence`, `renderVocalPromptHtml`, `renderStudy`, `revealCard`, `renderLoopFlashCard`, `renderLoopMcqCard`, `renderPatternQuiz`, `extractVerbSkeletons`, `getPrimaryVerbPattern`
  - **実装仕様**:
    - 回答開示後のみ `renderVocalPromptHtml` で「単語＋動詞の型＋例文」の音読・シャドーイングプロンプトおよび `speakSequence` 連続再生ボタン（`state.vocalPrompt` 設定・`#vocalPromptChk` / `#loopVocalPromptChk` で ON/OFF 可）を表示し、回答前フォーマット（`ja2en`/`free_recall`/`cloze`/`mcq`）のネタバレ禁止と `#autoAudioChk` 準拠・キーボード評価速度を損なわずに産出効果を取り入れる。
  - **受入基準**:
    - 回答開示後のみ音読プロンプトが表示され、設定切替と連続音声再生が機能すること。
    - 回答前の英単語非公開フォーマットで音声・テキストの答え漏れが起きないこと。
  - **根拠文献**:
    - MacLeod, C. M., Gopie, N., Hourihan, K. L., Neary, K. R., & Ozubko, J. D. (2010). [The production effect: Delineation of a phenomenon](https://pubmed.ncbi.nlm.nih.gov/20438265/). *Journal of Experimental Psychology: Learning, Memory, and Cognition*, 36(3), 671–685.

- [x] **#14 [completed] 「夜の新規導入 → 睡眠 → 翌朝の再テスト」2分割セッション運用ガイド・時間帯統計**
  - **優先度**: `enhancement` ｜ **カテゴリ**: 生活リズム
  - **課題 (`index.html`)**: `recordDailyAnswer` は日付合算のみを記録し、朝・昼・夜の時間帯別成績や「夜の新規導入 → 睡眠 → 翌朝再テスト」を促すスケジュールガイド・統計・ワンタップ再テスト導線がない。
  - **対象ファイル**: `index.html`, `sw.js`
  - **対象シンボル**: `getDayPeriod`, `emptyByPeriod`, `ensureDailyPeriodShape`, `recordDailyAnswer`, `getSleepConsolidationStats`, `normalizeStateObj`, `buildInitialState`, `renderSchedule`, `renderStats`, `buildWikiSummaryMd`, `buildQueue`
  - **実装仕様**:
    - `recordDailyAnswer` で朝（04:00–11:59）・昼（12:00–17:59）・夜（18:00–03:59）の `byPeriod` 集計を後方互換で追加し（`ensureDailyPeriodShape` / `normalizeStateObj` で補完、`undoBtn` 取消対応）、`getSleepConsolidationStats()` とともに `tab-schedule`（`#sleepRoutineCard`）および `buildWikiSummaryMd` へ睡眠2分割セッション運用ガイド・時間帯別グラフ・前日導入語の翌朝再テストワンタップ起動ボタンを追加する。
  - **受入基準**:
    - 既存 `state.daily` フォーマットとの後方互換を保ったまま `byPeriod.{morning,daytime,night}` が記録されること。
    - `tab-schedule` に睡眠2分割ガイドと時間帯統計が表示され、前日導入語の朝再テストを起動できること。
  - **根拠文献**:
    - Mazza, S., Gerbier, E., Gustin, M.-P., Kasikci, Z., Koenig, O., Toppino, T. C., & Magnin, M. (2016). [Relearn faster and retain longer: Along with practice, sleep makes perfect](https://pubmed.ncbi.nlm.nih.gov/27530500/). *Psychological Science*, 27(10), 1321–1330.
