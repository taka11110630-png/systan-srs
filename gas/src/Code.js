// ===== システム英単語 SRS Google Drive 自動同期 (Code.gs) =====
// Managed by clasp from GitHub: taka11110630-png/systan-srs/gas/src
// API contract (used by index.html):
//   GET  ?action=init&key=...   -> { ok, hasData, data, state }
//   GET  ?action=state&key=...  -> { ok, state }
//   GET  ?action=ping&key=...   -> { ok, version, time }
//   POST {key, state, summaryMd} (text/plain JSON) -> { ok, updatedAt }
const SYNC_VERSION = '1.1.0';
const OPS_FOLDER_ID = '1CArKJNjuntQFJ0D7saBqRmHJFZWUiqtx';
const DATA_FILE_ID = '1SoOigYCcNDhTyDavYdz8dLp6QgOZrImh'; // systan_data.json
const STATE_FILE_NAME = 'systan_state.json';
const SUMMARY_FILE_NAME = 'systan_progress_latest.md';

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
      return jsonOut_({ ok: true, version: SYNC_VERSION, time: new Date().toISOString() });
    }

    const folder = DriveApp.getFolderById(OPS_FOLDER_ID);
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

function doPost(e) {
  const lock = LockService.getScriptLock();
  try {
    const raw = (e && e.postData && e.postData.contents) ? e.postData.contents : '{}';
    const body = JSON.parse(raw);
    const secret = getSecret_();
    if (!secret || body.key !== secret) {
      return jsonOut_({ ok: false, error: 'Unauthorized: invalid key' });
    }

    // Prevent concurrent writes from multiple devices corrupting files.
    if (!lock.tryLock(20000)) {
      return jsonOut_({ ok: false, error: 'Busy: another sync is in progress' });
    }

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

    return jsonOut_({
      ok: true,
      updatedAt: new Date().toISOString()
    });
  } catch (err) {
    return jsonOut_({ ok: false, error: String(err) });
  } finally {
    try { lock.releaseLock(); } catch (_) {}
  }
}
