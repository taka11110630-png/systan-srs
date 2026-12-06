# GAS CLI (`@google/clasp`) 運用ガイド

このディレクトリ (`gas/`) は、Google公式 CLI **`@google/clasp`** を使って既存の Google Apps Script (GAS) プロジェクトをローカル／CLI から自動操作（取得・反映・再デプロイ・ログ確認）するためのワークスペースです。

## 構成

- `gas/src/` — GAS のソースコード格納先
  - `gas/src/Code.js` — 英単語アプリ用 **SystanAutoSync**（Drive 自動同期 API。GAS 上では `Code.gs`）
  - `gas/src/appsscript.json` — マニフェスト（ウェブアプリ公開設定：自分として実行／全員アクセス）
- `gas/.claspignore` — `src/` 配下の GAS ファイルのみを push 対象にする設定
- `gas/.clasp.json.example` — `.clasp.json` のテンプレート（実ファイルは `.gitignore` 済み）
- `gas/.env.example` — `GAS_DEPLOYMENT_ID` / `GAS_URL` / `GAS_KEY` のテンプレート（`.env` は `.gitignore` 済み）
- `gas/scripts/setup.mjs` — 既存 GAS のスクリプト ID を `.clasp.json` に紐づけるヘルパー
- `gas/scripts/create.mjs` — 新規 GAS プロジェクトを作成して紐づけるヘルパー（`src/` を上書きしない）
- `gas/scripts/redeploy.mjs` — `push` → 既存デプロイ ID を維持したまま再デプロイするヘルパー
- `gas/scripts/smoke.mjs` — デプロイ済みウェブアプリをアプリと同じ方法で叩いて疎通確認

---

## 🚀 英単語アプリとの連携クイックスタート

アプリ（`index.html`）の「☁️ 自動同期」は以下の API を使います。`gas/src/Code.js` はこれと完全互換です。

| リクエスト | 用途 |
|---|---|
| `GET ?action=init&key=...` | 初回：単語データ `systan_data.json` ＋学習履歴を取得 |
| `GET ?action=state&key=...` | 起動時：最新の学習履歴を取得 |
| `POST {key, state, summaryMd}` | 回答 2.5 秒後：履歴と進捗サマリーを Drive の `ops` に保存 |
| `GET ?action=ping&key=...` | CLI 疎通確認用 |

```bash
cd gas
npm run login:remote        # 1. Google ログイン（初回のみ）
npm run create              # 2. 新規 GAS プロジェクト作成（既存なら: npm run setup -- <ID>）
npm run push:force          # 3. Code.gs / appsscript.json を反映（マニフェスト上書き確認を自動承認）
#    → GAS エディタ（npx clasp open-script）でスクリプトプロパティ SYNC_KEY を設定し、
#      doGet を一度「実行」して Drive 権限を承認
npm run deploy -- -d "v1"   # 4. ウェブアプリとしてデプロイ → 表示された ID を .env の GAS_DEPLOYMENT_ID へ
npm run smoke               # 5. .env に GAS_URL / GAS_KEY を書いて疎通確認
```

最後にアプリの「☁️ 自動同期」に `GAS_URL` と合言葉を入力すれば連携完了です。以降のコード修正は `npm run redeploy` で **URL を変えずに** 反映されます。

---

## 初回セットアップ（既存 GAS プロジェクト連携）

### 1. Google Apps Script API を有効化（初回のみ）
Google アカウントで以下を開き、**「Google Apps Script API」をオン** にします。  
https://script.google.com/home/usersettings

### 2. Google アカウントへログイン
`gas/` ディレクトリで実行します。

- **ローカル PC（ブラウザが開ける環境）**:
  ```bash
  cd gas
  npm run login
  ```
- **リモート環境 / ブラウザがない環境**:
  ```bash
  cd gas
  npm run login:remote
  ```
  表示された URL をブラウザで開いて認証し、返ってきた認証コードを貼り付けます。

ログイン確認:
```bash
npm run whoami
```

### 3. 既存 GAS プロジェクトのスクリプト ID を連携
GAS エディタの **プロジェクトの設定（歯車アイコン）→ スクリプト ID** をコピーして実行します。

```bash
npm run setup -- <YOUR_SCRIPT_ID> --pull
```

これで `gas/.clasp.json` が作成され、既存 GAS のコードが `gas/src/` にダウンロードされます。

---

## 日常の自動操作コマンド

| コマンド | 動作 |
|---|---|
| `npm run status` | push 対象ファイル一覧を確認 |
| `npm run pull` | リモート GAS の最新コードを `gas/src/` に取得 |
| `npm run push` | `gas/src/` の変更をリモート GAS へ反映 |
| `npm run deployments` | 既存のデプロイ ID 一覧を表示 |
| `npm run redeploy -- <DEPLOYMENT_ID> "変更メモ"` | `push` 後、**ウェブアプリ URL を変えずに**本番デプロイを更新 |
| `npm run versions` | バージョン履歴を表示 |
| `npm run logs` | 実行ログを表示 |

### ウェブアプリ URL を変えずに再デプロイするコツ
`systan-srs` の自動同期設定では GAS のウェブアプリ URL を固定で使うため、毎回 `clasp deploy`（新規デプロイ）するのではなく **既存のデプロイ ID を指定して更新** します。

1. `npm run deployments` で本番用の `AKfycb...`（`@HEAD` ではない方）を確認
2. `gas/.env.example` をコピーして `gas/.env` を作成し、`GAS_DEPLOYMENT_ID=AKfycb...` を記入
3. 以降は `npm run redeploy` だけで `push` → 本番反映まで一括実行できます

---

## 🤖 GitHub Actions 自動デプロイ設定（推奨）

`.github/workflows/deploy-gas.yml` により、`gas/src/**` を `main` に push するだけで **URLを変えずに** GAS 本番へ自動再デプロイされます。初回のみ GitHub リポジトリの **Settings → Secrets and variables → Actions** に以下3つを登録してください：

1. `CLASP_RC_JSON`: ローカルで `cd gas && npm run login` 実行後に生成される `~/.clasprc.json` の中身（JSON 全文）
2. `GAS_SCRIPT_ID`: GAS エディタ → プロジェクトの設定 → スクリプト ID
3. `GAS_DEPLOYMENT_ID`: 本番デプロイ ID（`AKfycb...`。`npm run deployments` で確認）

---

## セキュリティ上の注意

- `.clasp.json`（個人スクリプト ID）、`.clasprc.json`（OAuth 認証トークン）、`.env`（デプロイ ID 等）はルート `.gitignore` で除外されています。絶対に Git へコミットしないでください。
- `SYNC_KEY` や `GEMINI_API_KEY` などの合言葉・秘密情報はコードに直書きせず、GAS の **スクリプト プロパティ (`PropertiesService.getScriptProperties()`)** に保存してください。

---

## ✨ Gemini API 自動連携のセットアップ（任意）

アプリ内の「🤖 AI弱点連携 → ✨ Geminiで自動生成」を使う場合は、GAS 側に以下を設定してください。

1. GAS エディタ（`npx clasp open-script`）の **プロジェクトの設定 → スクリプト プロパティ** に以下を追加：
   - `GEMINI_API_KEY`: Google AI Studio で取得した API キー
   - `GEMINI_MODEL`（任意）: 既定は `gemini-2.5-flash-lite`
2. コードを反映し、初回のみ外部通信権限（`script.external_request`）を承認：
   ```bash
   cd gas
   npm run redeploy
   ```
   その後 GAS エディタで `authorizeExternalRequest` を 1 回だけ「実行」して権限を承認します。
3. 疎通確認：
   ```bash
   npm run smoke            # ping で gemini=ON(gemini-2.5-flash-lite) を確認
   npm run smoke -- --gemini # 1語だけの軽量生成テスト（任意）
   ```

---

## ☁️ Google Drive 媒介 × 契約済み Gemini Pro（API費 0 円・全自動保存）運用

API 課金をかけずに契約済みの Gemini Pro（Web / アプリ）を使う場合は、`GEMINI_API_KEY` の設定は不要です。

### 初回セットアップ（1回だけ）
1. `cd gas && npm run redeploy` で GAS を更新します。
2. GAS エディタ（`npx clasp open-script`）で `setupAutoSaveTrigger` を 1 回だけ「実行」し、Google ドキュメント読み取り権限を承認＆10分ごとの自動保存トリガーを有効化します。

### 普段の使い方
1. 普段通り学習するだけで、Drive フォルダに `systan_weak_words_latest.md` が自動更新されます。
2. Gemini Pro で生成した回答を **「Google ドキュメントにエクスポート」**（1タップ）するだけで、GAS が `"systan_ai_review": true` マーカー付きドキュメントを自動検出し、`systan_ai_reviews.json` へ自動保存します（`systan_ai_inbox.json` にも対応）。
3. アプリを開き直す（または画面に戻る）と、自動でアプリ内の復習メモ＆確認用ミニ問題に保存・反映されます。
