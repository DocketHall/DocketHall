/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { handleTabListKeyDown } from '../../core/a11y.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { INSPECTOR_DRAFTS_KEY_PREFIX, api, todayIso, formatDateOnly } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { inspectorScope } from '../../core/fieldWork.js';
import { useToast } from '../../core/toast.jsx';
import { useUrlItemId, useUrlTab } from '../../core/useUrlTab.js';
import { fieldPhotoStore } from '../../core/fieldPhotoStore.js';
import { announce } from '../../core/announce.js';
import FormError from '../../core/FormError.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { useKeepFocus } from '../records/shared/useKeepFocus.js';
import BusyButton from '../../core/BusyButton.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';

const FIELD_TABS = ['today', 'mine', 'scheduled', 'map', 'completed'];

function inspectorStorageKeys(me) {
  const scope = inspectorScope(me);
  return {
    scope,
    draftsKey: `${INSPECTOR_DRAFTS_KEY_PREFIX}${scope}`,
    cacheKey: `dockethall_inspector_queue_cache_v2_${scope}`,
    parcelsKey: `dockethall_inspector_parcels_v2_${scope}`,
  };
}

function readJsonStorage(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function writeJsonStorage(key, val) {
  try {
    localStorage.setItem(key, JSON.stringify(val));
    return true;
  } catch {
    return false;
  }
}

function fileToDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error('Failed to read photo'));
    reader.readAsDataURL(file);
  });
}

async function downscaleImageFile(file, maxDim = 1600, quality = 0.8) {
  const rawUrl = await fileToDataUrl(file);
  if (typeof document === 'undefined' || typeof Image === 'undefined') return rawUrl;
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => {
      try {
        const w = img.naturalWidth || img.width;
        const h = img.naturalHeight || img.height;
        if (!w || !h || (w <= maxDim && h <= maxDim && rawUrl.length < 350_000)) {
          resolve(rawUrl);
          return;
        }
        const scale = Math.min(1, maxDim / Math.max(w, h));
        const canvas = document.createElement('canvas');
        canvas.width = Math.max(1, Math.round(w * scale));
        canvas.height = Math.max(1, Math.round(h * scale));
        const ctx = canvas.getContext('2d');
        if (!ctx) {
          resolve(rawUrl);
          return;
        }
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        const compressed = canvas.toDataURL('image/jpeg', quality);
        resolve(compressed && compressed.length < rawUrl.length ? compressed : rawUrl);
      } catch {
        resolve(rawUrl);
      }
    };
    img.onerror = () => resolve(rawUrl);
    img.src = rawUrl;
  });
}

// The API client sets a status on every answer from the server, so an error without one means
// the request never got through.
const isConnectionError = (err) => !err?.status;

function dataUrlToBlob(dataUrl) {
  const [meta, b64] = dataUrl.split(',');
  const mime = (meta.match(/data:([^;]+);/) || [])[1] || 'image/jpeg';
  const bin = atob(b64);
  const arr = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) arr[i] = bin.charCodeAt(i);
  return new Blob([arr], { type: mime });
}

function SignaturePad({ value, onChange }) {
  const canvasRef = useRef(null);
  const drawingRef = useRef(false);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    if (value) {
      const img = new Image();
      img.onload = () => ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      img.src = value;
    }
  }, [value]);

  function getPoint(e) {
    const canvas = canvasRef.current;
    const rect = canvas.getBoundingClientRect();
    return {
      x: ((e.clientX - rect.left) / rect.width) * canvas.width,
      y: ((e.clientY - rect.top) / rect.height) * canvas.height,
    };
  }

  function handleDown(e) {
    e.preventDefault();
    const canvas = canvasRef.current;
    canvas.setPointerCapture?.(e.pointerId);
    const ctx = canvas.getContext('2d');
    const pt = getPoint(e);
    ctx.strokeStyle = '#0f172a';
    ctx.lineWidth = 2.5;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(pt.x, pt.y);
    drawingRef.current = true;
  }

  function handleMove(e) {
    if (!drawingRef.current) return;
    e.preventDefault();
    const ctx = canvasRef.current.getContext('2d');
    const pt = getPoint(e);
    ctx.lineTo(pt.x, pt.y);
    ctx.stroke();
  }

  function handleUp() {
    if (!drawingRef.current) return;
    drawingRef.current = false;
    const drawn = canvasRef.current.toDataURL('image/png');
    setMade({ how: 'drawn', value: drawn });
    onChange(drawn);
  }

  const [typedName, setTypedName] = useState('');
  // What the current signature is, for people who cannot see the canvas.
  const [made, setMade] = useState(null); // { how: 'typed' | 'drawn', name, value }
  let state = 'empty';
  if (value) {
    if (made?.value !== value) state = 'saved';
    else state = made.how === 'typed' ? `signed as ${made.name}` : 'drawn';
  }

  function clearPad() {
    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    setTypedName('');
    setMade(null);
    onChange('');
    announce('Signature cleared');
  }

  function applyTypedSignature() {
    const label = typedName.trim();
    if (!label) return;
    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = '#0f172a';
    ctx.font = 'italic 30px Georgia, serif';
    ctx.textBaseline = 'middle';
    ctx.fillText(label, 20, canvas.height / 2);
    const typed = canvas.toDataURL('image/png');
    setMade({ how: 'typed', name: label, value: typed });
    onChange(typed);
    announce(`Signature applied: signed as ${label}`);
  }

  return (
    <div>
      <div className="between" style={{ marginBottom: '.35rem' }}>
        <span className="muted" style={{ fontSize: '.82rem' }}>Inspector / Site Signature (draw or type below)</span>
        <button type="button" className="btn sm" onClick={clearPad}>Clear</button>
      </div>
      <canvas
        ref={canvasRef}
        role="img"
        aria-label={`Signature: ${state}`}
        width={480}
        height={130}
        onPointerDown={handleDown}
        onPointerMove={handleMove}
        onPointerUp={handleUp}
        onPointerCancel={handleUp}
        style={{
          width: '100%',
          maxWidth: 480,
          height: 130,
          border: '1px solid var(--cd-slate-500)',
          borderRadius: 6,
          background: 'var(--cd-white)',
          touchAction: 'none',
          display: 'block',
        }}
      />
      <label htmlFor="field-typed-signature" style={{ display: 'block', marginTop: '.4rem', fontSize: '.82rem' }}>Type full name to sign</label>
      <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap', maxWidth: 480 }}>
        <input
          id="field-typed-signature"
          type="text"
          style={{ flex: '1 1 12rem', minWidth: 0 }}
          value={typedName}
          onChange={(e) => setTypedName(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault();
              applyTypedSignature();
            }
          }}
        />
        <BusyButton type="button" className="btn sm" onClick={applyTypedSignature} unavailable={!typedName.trim()}>
          Apply Typed Signature
        </BusyButton>
      </div>
    </div>
  );
}

/** What the inspection form starts with: the unsynced draft on this device, then the record. */
function formValues(ins, draft, me) {
  const saved = draft || {};
  const checklist = Array.isArray(ins.checklist) ? ins.checklist.map((c) => ({ ...c })) : [];
  return {
    checklist: saved.checklist || checklist,
    result: saved.result || ins.result || 'scheduled',
    notes: saved.notes ?? ins.notes ?? '',
    signedBy: saved.signed_by ?? ins.signed_by ?? me?.username ?? '',
    signatureData: saved.signature_data ?? ins.signature_data ?? '',
  };
}

export default function FieldInspectorPage({ me, initialTab = '', initialInspectionId = null }) {
  const { scope, draftsKey, cacheKey, parcelsKey } = useMemo(() => inspectorStorageKeys(me), [me]);
  const [queue, setQueue] = useState(() => readJsonStorage(cacheKey, []));
  const [drafts, setDrafts] = useState(() => readJsonStorage(draftsKey, {}));
  const [online, setOnline] = useState(() => (typeof navigator !== 'undefined' ? navigator.onLine : true));
  const [tab, setTab] = useUrlTab('field-inspector', FIELD_TABS, 'today', initialTab);
  const [search, setSearch] = useState('');
  // Unsynced edits are saved as drafts, and leaving the page still warns.
  const [selectedId, setSelectedId] = useUrlItemId(`field-inspector/${tab}`, initialInspectionId, {
    within: 'field-inspector', closed: tab === 'today' ? 'field-inspector' : `field-inspector/${tab}`, guard: false,
  });
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const syncingRef = useRef(false);
  const [parcels, setParcels] = useState(() => readJsonStorage(parcelsKey, []));

  // Active inspection form state
  const [checklist, setChecklist] = useState([]);
  const [result, setResult] = useState('scheduled');
  const [notes, setNotes] = useState('');
  const [signedBy, setSignedBy] = useState('');
  const [signatureData, setSignatureData] = useState('');
  const [photos, setPhotos] = useState([]); // every photo on this device not yet uploaded
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [formError, setFormError] = useState('');
  const [syncErrors, setSyncErrors] = useState([]);
  const draftsRef = useRef(drafts);
  const uploadingRef = useRef(new Set());
  const toast = useToast();

  const headingRef = useViewFocus(selectedId);
  const keepRef = useKeepFocus();
  const wasOnline = useRef(online);
  useEffect(() => {
    if (wasOnline.current === online) return;
    wasOnline.current = online;
    announce(online ? 'Back online.' : 'Offline. Drafts are saved on this device.');
  }, [online]);

  // Changes always start from the latest drafts, never from the copy a slow request began with.
  const updateDrafts = useCallback((change) => {
    const next = change({ ...draftsRef.current });
    draftsRef.current = next;
    setDrafts(next);
    return writeJsonStorage(draftsKey, next);
  }, [draftsKey]);

  const addPhotos = useCallback(async (added) => {
    setPhotos((prev) => [...prev, ...added]);
    try {
      for (const photo of added) await fieldPhotoStore.put(photo);
      return true;
    } catch {
      return false;
    }
  }, []);

  const removePhoto = useCallback(async (id) => {
    setPhotos((prev) => prev.filter((p) => p.id !== id));
    await fieldPhotoStore.remove(id).catch(() => {});
  }, []);

  /** Upload one stored photo; it leaves the device only once the server has accepted it. */
  const uploadPhoto = useCallback(async (photo) => {
    if (uploadingRef.current.has(photo.id)) return;
    uploadingRef.current.add(photo.id);
    try {
      const fd = new FormData();
      fd.append('file', photo.blob, photo.name || 'field-photo.jpg');
      fd.append('doc_category', 'Inspection Photo');
      fd.append('title', photo.name || 'Field Photo');
      fd.append('inspection_id', String(photo.inspectionId));
      await api(`/api/permits/${photo.permitId}/documents`, { method: 'POST', body: fd });
      await removePhoto(photo.id);
    } finally {
      uploadingRef.current.delete(photo.id);
    }
  }, [removePhoto]);

  // Restore waiting photos, including any that older versions kept inside the drafts.
  useEffect(() => {
    let active = true;
    (async () => {
      const legacy = Object.entries(draftsRef.current).filter(([, d]) => d.photos?.length);
      for (const [inspId, draft] of legacy) {
        try {
          for (const [i, p] of draft.photos.entries()) {
            await fieldPhotoStore.put({
              id: `${scope}-${inspId}-${draft.saved_at || ''}-${i}`,
              scope,
              inspectionId: Number(inspId),
              permitId: draft.permit_id,
              name: p.name,
              blob: dataUrlToBlob(p.dataUrl),
              savedAt: draft.saved_at,
            });
          }
          updateDrafts((d) => ({ ...d, [inspId]: { ...d[inspId], photos: [] } }));
        } catch { /* stays in the draft until the photo store works */ }
      }
      const stored = await fieldPhotoStore.list(scope).catch(() => []);
      if (active) setPhotos((prev) => [...stored, ...prev.filter((p) => !stored.some((q) => q.id === p.id))]);
    })();
    return () => { active = false; };
  }, [scope, updateDrafts]);

  const loadQueue = useCallback(async () => {
    setLoading(true);
    try {
      const [items, parcelRows] = await Promise.all([
        fetchAllPages('/api/permits/inspections/queue?result=', { firstPageBare: true }),
        api('/api/permits/parcels/map').catch(() => null),
      ]);
      const list = Array.isArray(items) ? items : [];
      setQueue(list);
      writeJsonStorage(cacheKey, list);
      if (Array.isArray(parcelRows)) {
        setParcels(parcelRows);
        writeJsonStorage(parcelsKey, parcelRows);
      }
      setLoadError('');
    } catch (err) {
      setQueue(readJsonStorage(cacheKey, []));
      setLoadError(isConnectionError(err)
        ? 'The server cannot be reached. Showing the inspections last saved on this device.'
        : `Inspections could not be refreshed: ${err.message}`);
    } finally {
      setLoading(false);
    }
  }, [cacheKey, parcelsKey]);

  useEffect(() => { loadQueue(); }, [loadQueue]);

  useEffect(() => {
    const onAiAction = () => loadQueue().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadQueue]);

  useEffect(() => {
    const onOnline = () => setOnline(true);
    const onOffline = () => setOnline(false);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, []);

  const sendDraft = useCallback((inspId, draft) => {
    const body = {};
    for (const key of ['checklist', 'result', 'notes', 'signed_by', 'signature_data']) {
      if (draft[key] !== undefined) body[key] = draft[key];
    }
    return api(`/api/permits/${draft.permit_id}/inspections/${inspId}`, { method: 'PATCH', body: JSON.stringify(body) });
  }, []);

  const pendingPhotos = photos.filter((p) => p.scope === scope);
  const pendingIds = new Set([...Object.keys(drafts), ...pendingPhotos.map((p) => String(p.inspectionId))]);

  const syncAll = async () => {
    if (!online || syncingRef.current || !pendingIds.size) return;
    syncingRef.current = true;
    setSyncing(true);
    const errors = [];
    const describe = (inspId) => {
      const ins = queue.find((i) => String(i.id) === String(inspId));
      return ins ? `${ins.inspection_type} — ${ins.property_address || ins.permit_number}` : `Inspection #${inspId}`;
    };
    let synced = 0;
    try {
      for (const [inspId, draft] of Object.entries(draftsRef.current)) {
        if (draft.owner_user_id != null && me?.id != null && Number(draft.owner_user_id) !== Number(me.id)) continue;
        try {
          if (!draft.inspectionPatched) await sendDraft(inspId, draft);
          synced += 1;
          updateDrafts((latest) => {
            // A newer version saved while this one was being sent still has to go out.
            if (latest[inspId]?.saved_at !== draft.saved_at) return latest;
            if (latest[inspId].photos?.length) latest[inspId] = { ...latest[inspId], inspectionPatched: true };
            else delete latest[inspId];
            return latest;
          });
        } catch (err) {
          errors.push(`${describe(inspId)}: ${isConnectionError(err) ? 'no connection' : err.message}`);
          if (isConnectionError(err)) throw err;
        }
      }
      for (const photo of pendingPhotos) {
        try {
          await uploadPhoto(photo);
          synced += 1;
        } catch (err) {
          errors.push(`Photo ${photo.name || ''} for ${describe(photo.inspectionId)}: ${isConnectionError(err) ? 'no connection' : err.message}`);
          if (isConnectionError(err)) throw err;
        }
      }
    } catch { /* connection lost: everything not sent stays on the device */ }
    syncingRef.current = false;
    setSyncing(false);
    setSyncErrors(errors);
    if (synced > 0) {
      toast(`Synced ${synced} saved item(s)`);
      loadQueue();
    }
  };

  useEffect(() => {
    if (online && pendingIds.size > 0) syncAll();
    // Send what is waiting when the connection returns, not after every save or new syncAll.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [online]);

  const today = todayIso();
  const filteredQueue = useMemo(() => {
    const ql = search.trim().toLowerCase();
    const myName = (me?.username || '').toLowerCase();
    return queue.filter((ins) => {
      if (tab === 'today') {
        if (ins.result !== 'scheduled') return false;
        if (ins.scheduled_date && ins.scheduled_date > today) return false;
      } else if (tab === 'mine') {
        if (ins.result !== 'scheduled') return false;
        if (myName && !(ins.inspector || '').toLowerCase().includes(myName)) return false;
      } else if (tab === 'scheduled') {
        if (ins.result !== 'scheduled') return false;
      } else if (tab === 'completed') {
        if (ins.result === 'scheduled') return false;
      }
      if (ql && !`${ins.permit_number} ${ins.property_address} ${ins.inspection_type} ${ins.inspector}`.toLowerCase().includes(ql)) {
        return false;
      }
      return true;
    });
  }, [queue, tab, search, today, me]);

  const activeIns = useMemo(() => queue.find((i) => i.id === selectedId) || null, [queue, selectedId]);

  // The form is filled when a different inspection appears, however it was reached:
  // a row, a map stop, its address after a reload, or Back.
  const [shownId, setShownId] = useState(null);
  if ((activeIns?.id ?? null) !== shownId) {
    setShownId(activeIns?.id ?? null);
    if (activeIns) {
      const form = formValues(activeIns, drafts[String(activeIns.id)], me);
      setChecklist(form.checklist);
      setResult(form.result);
      setNotes(form.notes);
      setSignedBy(form.signedBy);
      setSignatureData(form.signatureData);
      setFormError('');
    }
  }

  function openInspection(ins) {
    setSelectedId(ins.id);
  }

  function setChecklistStatus(idx, nextStatus) {
    setChecklist((prev) => prev.map((item, i) => (i === idx ? { ...item, status: nextStatus } : item)));
  }

  async function handlePhotoCapture(e) {
    const input = e.target;
    const files = Array.from(input.files || []);
    if (!files.length || !activeIns) return;
    setFormError('');
    setBusy(true);
    try {
      const added = [];
      for (const f of files) {
        added.push({
          id: `${scope}-${Date.now()}-${Math.random().toString(36).slice(2)}`,
          scope,
          inspectionId: activeIns.id,
          permitId: activeIns.permit_id,
          name: f.name,
          blob: dataUrlToBlob(await downscaleImageFile(f)),
          savedAt: new Date().toISOString(),
        });
      }
      const stored = await addPhotos(added);
      let uploaded = 0;
      let failure = '';
      if (online) {
        for (const photo of added) {
          try {
            await uploadPhoto(photo);
            uploaded += 1;
          } catch (err) {
            if (isConnectionError(err)) break;
            failure = `${photo.name || 'Photo'} was not accepted: ${err.message}`;
          }
        }
      }
      const waiting = added.length - uploaded;
      if (uploaded > 0) toast(`Uploaded ${uploaded} inspection photo(s)`);
      if (failure) setFormError(failure);
      if (waiting > 0 && !stored) {
        setFormError('This device could not store the photo(s). Keep this page open until they have been uploaded.');
      } else if (waiting > 0 && !failure) {
        toast(`Saved ${waiting} photo(s) on this device for upload`);
      }
    } catch (err) {
      setFormError(err.message || 'The photo could not be read');
    } finally {
      setBusy(false);
      input.value = '';
    }
  }

  /** The result plus whatever differs from the inspection as loaded. */
  function buildDraft(nextResult) {
    const draft = {
      owner_user_id: me?.id ?? null,
      permit_id: activeIns.permit_id,
      result: nextResult,
      saved_at: new Date().toISOString(),
    };
    if (JSON.stringify(checklist) !== JSON.stringify(activeIns.checklist || [])) draft.checklist = checklist;
    if (notes !== (activeIns.notes || '')) draft.notes = notes;
    if (signedBy !== (activeIns.signed_by || '')) draft.signed_by = signedBy;
    if (signatureData !== (activeIns.signature_data || '')) draft.signature_data = signatureData;
    return draft;
  }

  function saveOfflineDraft(nextResult = result) {
    if (!activeIns) return;
    const inspId = String(activeIns.id);
    const draft = buildDraft(nextResult);
    const ok = updateDrafts((latest) => {
      const waiting = latest[inspId]?.photos;
      return { ...latest, [inspId]: waiting?.length ? { ...draft, photos: waiting } : draft };
    });
    if (!ok) {
      setFormError('This device\'s storage is full, so the draft was not saved. Keep this page open and submit when you have a connection.');
      return;
    }
    toast('Saved field inspection draft locally (offline-safe)');
  }

  async function submitInspection(nextResult = result) {
    if (!activeIns || busy) return;
    setFormError('');
    if (!online) {
      saveOfflineDraft(nextResult);
      return;
    }
    setBusy(true);
    try {
      await sendDraft(activeIns.id, buildDraft(nextResult));
      updateDrafts((latest) => {
        const key = String(activeIns.id);
        if (latest[key]?.photos?.length) latest[key] = { ...latest[key], inspectionPatched: true };
        else delete latest[key];
        return latest;
      });
    } catch (err) {
      if (isConnectionError(err)) saveOfflineDraft(nextResult);
      else setFormError(`Inspection not saved: ${err.message}`);
      setBusy(false);
      return;
    }
    let photoError = '';
    for (const photo of pendingPhotos.filter((p) => p.inspectionId === activeIns.id)) {
      try {
        await uploadPhoto(photo);
      } catch (err) {
        photoError = isConnectionError(err) ? 'no connection' : err.message;
        break;
      }
    }
    toast(`Inspection marked ${nextResult}`);
    setSyncErrors(photoError ? [`Photos for ${activeIns.inspection_type} are still on this device: ${photoError}`] : []);
    await loadQueue();
    setSelectedId(null);
    setBusy(false);
  }

  usePageTitle(activeIns
    ? `${activeIns.inspection_type}: ${activeIns.property_address || activeIns.permit_number}`
    : { today: 'Today', mine: 'My Inspections', scheduled: 'Scheduled', map: 'Map', completed: 'Completed' }[tab]);

  const activePhotos = activeIns ? pendingPhotos.filter((p) => p.inspectionId === activeIns.id) : [];

  return (
    <section ref={keepRef} id="section-field-inspector" className="page-narrow">
      <div className="between" style={{ marginBottom: '.85rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h1 style={{ margin: 0 }}>Field Inspector Mode</h1>
          <p className="muted" style={{ margin: '.2rem 0 0' }}>
            Mobile-friendly queue with one-tap checklists, camera photos, signature capture, and offline draft sync.
          </p>
        </div>
        <div className="actions" style={{ flexWrap: 'wrap' }}>
          <span className={`badge ${online ? 'final' : 'disabled'}`}>
            {online ? 'Online' : 'Offline Mode'}
          </span>
          {pendingIds.size > 0 && (
            <BusyButton type="button" className="btn sm primary" onClick={syncAll} unavailable={!online || syncing}>
              {syncing ? 'Syncing…' : `Sync ${pendingIds.size} Draft(s)`}
            </BusyButton>
          )}
          <BusyButton type="button" className="btn sm" onClick={loadQueue} busy={loading}>Refresh</BusyButton>
        </div>
      </div>

      {loadError && (
        <div className="error-msg" role="alert" style={{ marginBottom: '.75rem' }}>
          {loadError}{' '}
          <BusyButton type="button" className="btn sm" onClick={loadQueue} busy={loading}>Try Again</BusyButton>
        </div>
      )}
      {syncErrors.length > 0 && (
        <div className="error-msg" role="alert" style={{ marginBottom: '.75rem' }}>
          <strong>Not synced yet (kept on this device):</strong>
          <ul style={{ margin: '.25rem 0 0', paddingLeft: '1.2rem' }}>
            {syncErrors.map((msg, i) => <li key={i}>{msg}</li>)}
          </ul>
        </div>
      )}

      {!activeIns ? (
        <div className="card">
          <div style={{ display: 'flex', gap: '.75rem', flexWrap: 'wrap', marginBottom: '.75rem', alignItems: 'center', justifyContent: 'space-between' }}>
            <div className="tabs" style={{ marginBottom: 0 }} role="tablist" aria-label="Field inspection views" onKeyDown={handleTabListKeyDown}>
              {[
                ['today', "Today's Queue"],
                ['mine', 'Assigned to Me'],
                ['scheduled', 'All Scheduled'],
                ['map', 'Route Map'],
                ['completed', 'Completed'],
              ].map(([k, lbl]) => (
                <button role="tab" aria-selected={tab === k} tabIndex={tab === k ? 0 : -1}
                  key={k}
                  type="button"
                  className={`btn sm${tab === k ? ' active' : ''}`}
                  onClick={() => setTab(k)}
                >
                  {lbl}
                </button>
              ))}
            </div>
            <input aria-label="Search permit or address"
              style={{ width: 'min(260px, 100%)', maxWidth: '100%' }}
              placeholder="Search permit or address…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          {tab === 'map' ? (() => {
            const parcelByAddr = new Map();
            for (const p of parcels) {
              if (p.latitude != null && p.longitude != null && p.address) {
                parcelByAddr.set(p.address.trim().toLowerCase(), p);
              }
            }
            const scheduledStops = queue.filter((ins) => ins.result === 'scheduled');
            const mapped = scheduledStops
              .map((ins) => {
                const match = parcelByAddr.get((ins.property_address || '').trim().toLowerCase());
                return match ? { ins, lat: Number(match.latitude), lng: Number(match.longitude) } : null;
              })
              .filter(Boolean);
            const lats = mapped.map((m) => m.lat);
            const lngs = mapped.map((m) => m.lng);
            const minLat = lats.length ? Math.min(...lats) : 0;
            const maxLat = lats.length ? Math.max(...lats) : 1;
            const minLng = lngs.length ? Math.min(...lngs) : 0;
            const maxLng = lngs.length ? Math.max(...lngs) : 1;
            const spanLat = Math.max(0.002, maxLat - minLat);
            const spanLng = Math.max(0.002, maxLng - minLng);
            const pts = mapped.map((m, i) => ({
              ...m,
              idx: i + 1,
              x: 40 + ((m.lng - minLng) / spanLng) * 520,
              y: 260 - ((m.lat - minLat) / spanLat) * 220,
            }));
            return (
              <div style={{ display: 'grid', gap: '.85rem' }}>
                {pts.length === 0 ? (
                  <p className="muted" style={{ margin: 0 }}>
                    No scheduled inspections currently match parcels with latitude/longitude coordinates. Add coordinates in Property Profiles to plot inspection routes.
                  </p>
                ) : (
                  <>
                  <p id="route-map-summary" className="sr-only">
                    Map showing {pts.length} scheduled inspection stop{pts.length === 1 ? '' : 's'}. Use the list below for keyboard selection.
                  </p>
                  <svg role="group" aria-label="Scheduled inspections route map" aria-describedby="route-map-summary" viewBox="0 0 600 300" style={{ width: '100%', maxHeight: 320, background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-500)', borderRadius: 8 }}>
                    <title>Scheduled inspections route map ({pts.length} stop{pts.length === 1 ? '' : 's'})</title>
                    <line aria-hidden="true" x1="20" y1="150" x2="580" y2="150" stroke="var(--cd-slate-200)" strokeDasharray="4 4" />
                    <line aria-hidden="true" x1="300" y1="20" x2="300" y2="280" stroke="var(--cd-slate-200)" strokeDasharray="4 4" />
                    {pts.length > 1 && (
                      <polyline
                        aria-hidden="true"
                        fill="none"
                        stroke="var(--cd-blue-700)"
                        strokeWidth="2"
                        strokeDasharray="5 4"
                        points={pts.map((pt) => `${pt.x},${pt.y}`).join(' ')}
                      />
                    )}
                    {pts.map((pt) => (
                      <g
                        key={pt.ins.id}
                        role="button"
                        tabIndex={0}
                        data-focus-key={`stop-${pt.ins.id}`}
                        aria-label={`Open stop ${pt.idx}: ${pt.ins.inspection_type} at ${pt.ins.property_address || pt.ins.permit_number}`}
                        style={{ cursor: 'pointer' }}
                        onClick={() => openInspection(pt.ins)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            openInspection(pt.ins);
                          }
                        }}
                      >
                        <circle aria-hidden="true" cx={pt.x} cy={pt.y} r="13" fill="var(--cd-blue-700)" stroke="var(--cd-white)" strokeWidth="2" />
                        <text aria-hidden="true" x={pt.x} y={pt.y + 4} textAnchor="middle" fill="var(--cd-white)" fontSize="11" fontWeight="700">
                          {pt.idx}
                        </text>
                      </g>
                    ))}
                  </svg>
                  </>
                )}
                <div style={{ display: 'grid', gap: '.45rem' }}>
                  {scheduledStops.map((ins, _i) => {
                    const m = pts.find((p) => p.ins.id === ins.id);
                    return (
                      <div
                        key={ins.id}
                        className="between"
                        onClick={() => openInspection(ins)}
                        style={{ padding: '.55rem .75rem', border: '1px solid var(--cd-slate-500)', borderRadius: 6, cursor: 'pointer' }}
                      >
                        <div>
                          <strong>{m ? `#${m.idx} ` : ''}{ins.inspection_type}</strong> — {ins.property_address || ins.permit_number}
                          <div className="muted" style={{ fontSize: '.8rem' }}>
                            {formatDateOnly(ins.scheduled_date, 'Unscheduled')}{m ? ` · GPS: ${m.lat.toFixed(5)}, ${m.lng.toFixed(5)}` : ' · No parcel GPS coordinates'}
                          </div>
                        </div>
                        <button
                          type="button"
                          className="btn sm"
                          data-focus-key={`open-${ins.id}`}
                          aria-label={`Open ${ins.inspection_type} for ${ins.property_address || ins.permit_number}`}
                          onClick={(e) => { e.stopPropagation(); openInspection(ins); }}
                        >
                          Open
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })() : loading && !queue.length ? (
            <LoadingSkeleton variant="table" label="Loading inspections…" />
          ) : !filteredQueue.length ? (
            <p className="muted" style={{ margin: 0 }}>No inspections match this queue view.</p>
          ) : (
            <div style={{ display: 'grid', gap: '.6rem' }}>
              {filteredQueue.map((ins) => {
                const hasDraft = pendingIds.has(String(ins.id));
                return (
                  <div
                    key={ins.id}
                    onClick={() => openInspection(ins)}
                    style={{
                      padding: '.85rem',
                      border: '1px solid var(--cd-slate-500)',
                      borderRadius: 8,
                      cursor: 'pointer',
                      background: hasDraft ? 'var(--cd-amber-50)' : 'var(--cd-white)',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: '.75rem',
                      flexWrap: 'wrap',
                    }}
                  >
                    <div>
                      <div style={{ fontWeight: 700, fontSize: '1rem' }}>
                        {ins.inspection_type} — {ins.property_address || ins.permit_number}
                      </div>
                      <div className="muted" style={{ fontSize: '.85rem', marginTop: '.15rem' }}>
                        Permit {ins.permit_number} · {formatDateOnly(ins.scheduled_date, 'Unscheduled')}
                        {ins.requested_window ? ` (${ins.requested_window})` : ''}
                        {ins.inspector ? ` · Inspector: ${ins.inspector}` : ''}
                      </div>
                    </div>
                    <div className="actions">
                      {hasDraft && <span className="badge draft">Offline Draft</span>}
                      <span className={`badge ${ins.result === 'passed' ? 'final' : ins.result === 'failed' ? 'disabled' : ''}`}>
                        {ins.result}
                      </span>
                      <button
                        type="button"
                        className="btn sm primary"
                        data-focus-key={`inspect-${ins.id}`}
                        aria-label={`Inspect ${ins.inspection_type} for ${ins.property_address || ins.permit_number}`}
                        onClick={(e) => { e.stopPropagation(); openInspection(ins); }}
                      >
                        Inspect
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      ) : (
        <div className="card" style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)', gap: '1rem' }}>
          <div className="between" style={{ flexWrap: 'wrap', gap: '.5rem' }}>
            <div>
              <button type="button" className="btn sm" onClick={() => setSelectedId(null)} style={{ marginBottom: '.4rem' }}>
                <span aria-hidden="true">←</span> Back to Queue
              </button>
              <h2 ref={headingRef} tabIndex={-1} style={{ margin: 0 }}>{activeIns.inspection_type}</h2>
              <div className="muted" style={{ fontSize: '.88rem' }}>
                {activeIns.property_address} · Permit {activeIns.permit_number} · {formatDateOnly(activeIns.scheduled_date, 'Unscheduled')}
              </div>
            </div>
            <span className="badge">{activeIns.result}</span>
          </div>

          <div>
            <h3 style={{ margin: '0 0 .5rem', fontSize: '1rem' }}>Checklist Items</h3>
            {!checklist.length ? (
              <p className="muted" style={{ margin: 0 }}>No checklist items configured for this inspection.</p>
            ) : (
              <div style={{ display: 'grid', gap: '.55rem' }}>
                {checklist.map((item, idx) => (
                  <div
                    key={idx}
                    style={{
                      padding: '.65rem .75rem',
                      border: '1px solid var(--cd-slate-200)',
                      borderRadius: 8,
                      background: 'var(--cd-slate-50)',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: '.6rem',
                      flexWrap: 'wrap',
                    }}
                  >
                    <span style={{ fontWeight: 500, flex: '1 1 220px' }}>{item.item || item.label}</span>
                    <div style={{ display: 'flex', gap: '.35rem' }}>
                      {[
                        ['pass', 'Pass', 'var(--cd-green-700)'],
                        ['fail', 'Fail', 'var(--cd-red-700)'],
                        ['na', 'N/A', 'var(--cd-slate-600)'],
                      ].map(([st, lbl, color]) => {
                        const active = item.status === st;
                        return (
                          <button
                            key={st}
                            type="button"
                            className="btn sm"
                            aria-pressed={active}
                            aria-label={`${lbl}: ${item.item || item.label}`}
                            onClick={() => setChecklistStatus(idx, st)}
                            style={{
                              minWidth: 56,
                              minHeight: 36,
                              fontWeight: 600,
                              background: active ? color : 'var(--cd-white)',
                              color: active ? 'var(--cd-white)' : 'var(--cd-slate-700)',
                              borderColor: active ? color : 'var(--cd-border-interactive)',
                            }}
                          >
                            {lbl}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div>
            <h3 style={{ margin: '0 0 .45rem', fontSize: '1rem' }}>Field Photos (Camera Capture)</h3>
            <input aria-label="Upload field inspection photos"
              type="file"
              accept="image/*"
              capture="environment"
              multiple
              aria-disabled={busy || undefined}
              onChange={(e) => { if (!busy) handlePhotoCapture(e); }}
            />
            {activePhotos.length > 0 && (
              <div className="muted" style={{ fontSize: '.85rem', marginTop: '.35rem' }}>
                {activePhotos.length} photo(s) on this device waiting to upload:
                <ul style={{ margin: '.25rem 0 0', paddingLeft: '1.2rem' }}>
                  {activePhotos.map((p) => (
                    <li key={p.id}>
                      {p.name || 'Photo'}{' '}
                      <button
                        type="button"
                        className="link-btn"
                        aria-label={`Remove photo ${p.name || ''}`}
                        onClick={async () => {
                          if (await confirmAction({ message: `Remove ${p.name || 'this photo'}? It has not been uploaded.`, confirmLabel: 'Remove', danger: true })) {
                            await removePhoto(p.id);
                            announce(`${p.name || 'Photo'} removed`);
                          }
                        }}
                      >
                        Remove
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          <div>
            <label htmlFor="field-notes" style={{ fontWeight: 600, display: 'block', marginBottom: '.3rem' }}>
              Field Notes &amp; Corrections
            </label>
            <textarea
              id="field-notes"
              rows={3}
              placeholder="Enter field observations, code corrections, or conditions…"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </div>

          <div style={{ display: 'grid', gap: '.5rem' }}>
            <div>
              <label htmlFor="field-signed-by" className="muted" style={{ fontSize: '.82rem', display: 'block' }}>
                Signed By (Inspector / Representative)
              </label>
              <input
                id="field-signed-by"
                type="text"
                value={signedBy}
                onChange={(e) => setSignedBy(e.target.value)}
                style={{ maxWidth: 320 }}
              />
            </div>
            <SignaturePad value={signatureData} onChange={setSignatureData} />
          </div>

          <FormError error={formError} />
          <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap', alignItems: 'center', borderTop: '1px solid var(--cd-slate-200)', paddingTop: '.85rem' }}>
            <select
              aria-label="Inspection result"
              value={result}
              onChange={(e) => setResult(e.target.value)}
              style={{ width: 'auto', minHeight: 40 }}
            >
              <option value="scheduled">Scheduled (In Progress)</option>
              <option value="passed">Passed</option>
              <option value="partial">Partial Pass</option>
              <option value="failed">Failed</option>
            </select>
            <button type="button" className="btn" onClick={() => saveOfflineDraft(result)}>
              Save Offline Draft
            </button>
            <BusyButton type="button" className="btn primary" busy={busy} onClick={() => submitInspection('passed')}>
              Pass &amp; Complete
            </BusyButton>
            <BusyButton type="button" className="btn" busy={busy} onClick={() => submitInspection(result)}>
              Submit Result
            </BusyButton>
          </div>
        </div>
      )}
    </section>
  );
}
