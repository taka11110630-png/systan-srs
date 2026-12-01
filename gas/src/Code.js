// ===== システム英単語 SRS Google Drive 自動同期 (Code.gs) =====
// Managed by clasp from GitHub: taka11110630-png/systan-srs/gas/src
// API contract (used by index.html):
//   GET  ?action=init&key=...   -> { ok, hasData, data, state }
//   GET  ?action=state&key=...  -> { ok, state }
//   GET  ?action=ping&key=...   -> { ok, version, time }
//   POST {key, state, summaryMd} (text/plain JSON) -> { ok, updatedAt }
const SYNC_VERSION = '1.3.0';
const OPS_FOLDER_ID = '1CArKJNjuntQFJ0D7saBqRmHJFZWUiqtx';
const DATA_FILE_ID = '1SoOigYCcNDhTyDavYdz8dLp6QgOZrImh'; // systan_data.json
const STATE_FILE_NAME = 'systan_state.json';
const SUMMARY_FILE_NAME = 'systan_progress_latest.md';
const WEAK_WORDS_FILE_NAME = 'systan_weak_words_latest.md';
const AI_REVIEWS_FILE_NAME = 'systan_ai_reviews.json';
const AI_INBOX_NAMES = ['systan_ai_inbox.json', 'systan_ai_inbox.txt', 'systan_ai_inbox.md'];

function getSecret_() {
  return PropertiesService.getScriptProperties().getProperty('SYNC_KEY') || '';
}

function jsonOut_(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

function findFileInFolder_(folder, name) {
  const it = folder.getFilesByName(name);
  return it.hasNext() ? it.next() : null;
}

function upsertFileInFolder_(folder, name, content, mimeType) {
  const existing = findFileInFolder_(folder, name);
  if (existing) {
    existing.setContent(content);
    return existing;
  }
  return folder.createFile(Utilities.newBlob(content, mimeType, name));
}

function doGet(e) {
  try {
    const params = (e && e.parameter) || {};
    const secret = getSecret_();
    if (!secret || params.key !== secret) {
      return jsonOut_({ ok: false, error: 'Unauthorized: invalid key' });
    }

    const action = params.action || 'state';

    if (action === 'ping') {
      const gCfg = getGeminiConfig_();
      return jsonOut_({
        ok: true,
        version: SYNC_VERSION,
        time: new Date().toISOString(),
        geminiConfigured: Boolean(gCfg.apiKey),
        geminiModel: gCfg.model,
        opsFolderUrl: 'https://drive.google.com/drive/folders/' + OPS_FOLDER_ID
      });
    }

    const folder = DriveApp.getFolderById(OPS_FOLDER_ID);

    if (action === 'ai_reviews') {
      const revFile = findFileInFolder_(folder, AI_REVIEWS_FILE_NAME);
      const revObj = revFile ? JSON.parse(revFile.getBlob().getDataAsString('UTF-8')) : { version: 1, batches: [] };
      return jsonOut_({
        ok: true,
        reviews: revObj
      });
    }

    if (action === 'pull_ai_inbox') {
      let inboxFile = null;
      for (let i = 0; i < AI_INBOX_NAMES.length; i++) {
        inboxFile = findFileInFolder_(folder, AI_INBOX_NAMES[i]);
        if (inboxFile) break;
      }
      if (!inboxFile) {
        return jsonOut_({
          ok: true,
          found: false,
          expectedNames: AI_INBOX_NAMES,
          opsFolderUrl: 'https://drive.google.com/drive/folders/' + OPS_FOLDER_ID
        });
      }
      const rawText = inboxFile.getBlob().getDataAsString('UTF-8') || '';
      return jsonOut_({
        ok: true,
        found: Boolean(rawText.trim()),
        fileName: inboxFile.getName(),
        updatedAt: inboxFile.getLastUpdated().toISOString(),
        rawText
      });
    }

    const stateFile = findFileInFolder_(folder, STATE_FILE_NAME);
    const stateObj = stateFile ? JSON.parse(stateFile.getBlob().getDataAsString('UTF-8')) : null;

    if (action === 'init') {
      const dataFile = DriveApp.getFileById(DATA_FILE_ID);
      const dataObj = JSON.parse(dataFile.getBlob().getDataAsString('UTF-8'));
      return jsonOut_({
        ok: true,
        hasData: true,
        data: dataObj,
        state: stateObj
      });
    }

    if (action === 'state') {
      return jsonOut_({
        ok: true,
        state: stateObj
      });
    }

    return jsonOut_({ ok: false, error: 'Unknown action' });
  } catch (err) {
    return jsonOut_({ ok: false, error: String(err) });
  }
}

function saveAiReviewBatchToDrive_(pack, targetLabel) {
  const folder = DriveApp.getFolderById(OPS_FOLDER_ID);
  const existingFile = findFileInFolder_(folder, AI_REVIEWS_FILE_NAME);
  let store = { version: 1, batches: [] };
  if (existingFile) {
    try {
      const parsed = JSON.parse(existingFile.getBlob().getDataAsString('UTF-8'));
      if (parsed && Array.isArray(parsed.batches)) {
        store.batches = parsed.batches;
      }
    } catch (_) {}
  }
  const batch = {
    id: 'gem-' + Date.now().toString(36),
    generatedAt: pack.generatedAt,
    model: pack.model,
    targetLabel: String(targetLabel || '弱点自動抽出'),
    summary: pack.summary,
    items: pack.items
  };
  store.batches.unshift(batch);
  if (store.batches.length > 20) {
    store.batches = store.batches.slice(0, 20);
  }
  upsertFileInFolder_(folder, AI_REVIEWS_FILE_NAME, JSON.stringify(store), 'application/json');
  return batch;
}

function authorizeExternalRequest() {
  // Run once in GAS Editor to authorize script.external_request scope.
  UrlFetchApp.fetch('https://generativelanguage.googleapis.com/', { muteHttpExceptions: true });
}

function doPost(e) {
  const lock = LockService.getScriptLock();
  let lockHeld = false;
  try {
    const raw = (e && e.postData && e.postData.contents) ? e.postData.contents : '{}';
    const body = JSON.parse(raw);
    const secret = getSecret_();
    if (!secret || body.key !== secret) {
      return jsonOut_({ ok: false, error: 'Unauthorized: invalid key' });
    }

    if (body.action === 'gemini_assist') {
      const pack = runGeminiAssist_(body.payload || {});
      let savedBatchId = '';
      try {
        if (lock.tryLock(5000)) {
          lockHeld = true;
          const batch = saveAiReviewBatchToDrive_(pack, body.payload && body.payload.targetLabel);
          savedBatchId = batch.id;
        }
      } catch (_) {
        // Best-effort Drive persistence; still return generated pack to client.
      } finally {
        if (lockHeld) {
          try { lock.releaseLock(); } catch (_) {}
          lockHeld = false;
        }
      }
      return jsonOut_({
        ok: true,
        model: pack.model,
        generatedAt: pack.generatedAt,
        batchId: savedBatchId,
        pack
      });
    }

    if (body.action === 'save_ai_review') {
      if (!lock.tryLock(15000)) {
        return jsonOut_({ ok: false, error: 'Busy: another sync is in progress' });
      }
      lockHeld = true;
      const incoming = body.batch || body.pack;
      if (!incoming || !Array.isArray(incoming.items) || !incoming.items.length) {
        return jsonOut_({ ok: false, error: 'Invalid AI review payload: items required' });
      }
      const saved = saveAiReviewBatchToDrive_(
        {
          generatedAt: incoming.generatedAt || new Date().toISOString(),
          model: incoming.model || 'gemini-pro-drive',
          summary: incoming.summary || '',
          items: incoming.items
        },
        incoming.targetLabel || 'Gemini Pro (Drive連携)'
      );
      return jsonOut_({
        ok: true,
        batchId: saved.id,
        updatedAt: new Date().toISOString()
      });
    }

    // Prevent concurrent writes from multiple devices corrupting files.
    if (!lock.tryLock(20000)) {
      return jsonOut_({ ok: false, error: 'Busy: another sync is in progress' });
    }
    lockHeld = true;

    const folder = DriveApp.getFolderById(OPS_FOLDER_ID);

    if (body.state) {
      const stateToSave = Object.assign({}, body.state);
      if (!stateToSave.updatedAt) {
        stateToSave.updatedAt = Date.now();
      }
      upsertFileInFolder_(
        folder,
        STATE_FILE_NAME,
        JSON.stringify(stateToSave),
        'application/json'
      );
    }

    if (body.summaryMd) {
      upsertFileInFolder_(
        folder,
        SUMMARY_FILE_NAME,
        String(body.summaryMd),
        'text/markdown'
      );
    }

    if (body.weakWordsMd) {
      upsertFileInFolder_(
        folder,
        WEAK_WORDS_FILE_NAME,
        String(body.weakWordsMd),
        'text/markdown'
      );
    }

    return jsonOut_({
      ok: true,
      updatedAt: new Date().toISOString()
    });
  } catch (err) {
    return jsonOut_({ ok: false, error: String(err) });
  } finally {
    if (lockHeld) {
      try { lock.releaseLock(); } catch (_) {}
    }
  }
}
