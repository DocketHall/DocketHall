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

import React, { useCallback, useEffect, useState } from 'react';
import { api } from '../../core/api.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import FormError from '../../core/FormError.jsx';
import LoadError from '../../core/LoadError.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { holdFocus } from '../../core/holdFocus.js';
import { fetchAllPages } from '../../core/fetchAllPages.js';

export default function ImportAgendaDialog({ open, currentAgendaId, onClose, onImported }) {
  const [others, setOthers] = useState([]);
  const [sourceId, setSourceId] = useState('');
  const [srcData, setSrcData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState('');
  const [moveErr, setMoveErr] = useState(null);
  const [listErr, setListErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [reloads, setReloads] = useState(0);
  const showToast = useToast();

  const loadList = useCallback(async () => {
    setListErr('');
    try {
      const all = await fetchAllPages('/api/agendas', { firstPageBare: true });
      const list = (Array.isArray(all) ? all : []).filter(a => a.id !== currentAgendaId);
      setOthers(list);
      setSourceId(list.length ? String(list[0].id) : '');
      setReloads(n => n + 1);
    } catch (error) {
      setListErr(error.message || 'Agendas could not be loaded.');
    }
  }, [currentAgendaId]);

  useEffect(() => {
    if (open) loadList();
  }, [open, loadList]);

  useEffect(() => {
    if (!open || !sourceId) return undefined;
    let stale = false;
    setSrcData(null);
    setErr('');
    setMoveErr(null);
    setLoading(true);
    api(`/api/agendas/${sourceId}`)
      .then((data) => { if (!stale) setSrcData(data); })
      .catch((error) => { if (!stale) setErr(error.message); })
      .finally(() => { if (!stale) setLoading(false); });
    return () => { stale = true; };
  }, [open, sourceId, reloads]);

  // Never offer items of an agenda other than the one selected.
  const source = !loading && srcData && String(srcData.id) === sourceId ? srcData : null;

  const importHere = async (path, body, label) => {
    if (busy) return;
    const restore = holdFocus();
    setBusy(true);
    setMoveErr(null);
    try {
      await api(`/api/agendas/${source.id}/${path}`, {
        method: 'POST',
        body: JSON.stringify({ ...body, target_agenda_id: currentAgendaId }),
      });
      showToast(`${body.copy ? 'Copied' : 'Moved'} ${label} here`, 'ok');
      await onImported?.();
      setReloads(n => n + 1);
      // The moved row disappears once the source list has reloaded.
      setTimeout(restore, 300);
    } catch (error) {
      setMoveErr(error);
    } finally {
      setBusy(false);
    }
  };

  if (!open) return null;

  const sections = [];
  if (source?.items?.length) {
    const map = new Map();
    for (const it of source.items) {
      const s = it.section || '';
      if (!map.has(s)) map.set(s, []);
      map.get(s).push(it);
    }
    for (const [secName, secItems] of map.entries()) {
      sections.push({ secName, secItems });
    }
  }

  return (
    <ModalDialog className="modal-backdrop" ariaLabelledBy="import-agenda-dialog-title" onClose={onClose}>
      <div className="modal-card md">
      <div className="modal-header">
        <h2 id="import-agenda-dialog-title">Import Items from Another Agenda</h2>
        <button type="button" className="btn sm" aria-label="Close dialog" onClick={onClose}><span aria-hidden="true">✕</span></button>
      </div>
      <p className="muted" style={{ marginTop: 0 }}>
        Move or copy individual items or whole sections from another agenda into this one.
      </p>
      <div className="field">
        <label htmlFor="import-source-agenda">Source Agenda</label>
        <select
          id="import-source-agenda"
          aria-disabled={busy || undefined}
          value={sourceId}
          onChange={(e) => { if (!busy) setSourceId(e.target.value); }}
        >
          {!others.length ? (
            <option value="">(No other agendas available)</option>
          ) : others.map(a => (
            <option key={a.id} value={a.id}>{a.meeting_date ? `${a.title} (${a.meeting_date})` : a.title}</option>
          ))}
        </select>
      </div>

      <div style={{ maxHeight: '340px', overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '.65rem', marginBottom: '.5rem' }}>
        {listErr && <LoadError message={listErr} onRetry={loadList} />}
        {!listErr && !others.length && <p className="muted">Create another agenda first to import items from it.</p>}
        {loading && <LoadingSkeleton variant="table" label="Loading…" />}
        {err && <p role="alert" className="error-msg">{err}</p>}
        {source && !(source.items || []).length && <p className="muted">This agenda has no items.</p>}
        {sections.map(({ secName, secItems }) => (
          <div key={secName || '__none__'} style={{ border: '1px solid var(--cd-steel-line)', borderRadius: '8px', padding: '.65rem .8rem', background: 'var(--cd-slate-50)' }}>
            {secName && (
              <div className="between" style={{ marginBottom: '.45rem' }}>
                <strong>Section: {secName} ({secItems.length})</strong>
                <div className="actions">
                  {[false, true].map(copy => (
                    <BusyButton
                      key={String(copy)}
                      type="button"
                      className={copy ? 'btn sm' : 'btn sm primary'}
                      aria-label={`${copy ? 'Copy' : 'Move'} Section Here: ${secName}`}
                      data-focus-group={`import-section-${copy}`}
                      busy={busy}
                      onClick={() => importHere('sections/move', { section: secName, copy }, `section "${secName}"`)}
                    >
                      {copy ? 'Copy Section Here' : 'Move Section Here'}
                    </BusyButton>
                  ))}
                </div>
              </div>
            )}
            {secItems.map(it => (
              <div key={it.id} className="between" style={{ background: 'var(--cd-white)', border: '1px solid var(--cd-slate-200)', borderRadius: '6px', padding: '.4rem .6rem', marginTop: '.35rem', gap: '.5rem' }}>
                <span>{it.position}. {it.title}</span>
                <div className="actions">
                  {[false, true].map(copy => (
                    <BusyButton
                      key={String(copy)}
                      type="button"
                      className="btn sm"
                      aria-label={`${copy ? 'Copy' : 'Move'} Here: ${it.title}`}
                      data-focus-group={`import-item-${copy}`}
                      busy={busy}
                      onClick={() => importHere(`items/${it.id}/move`, { copy }, `"${it.title}"`)}
                    >
                      {copy ? 'Copy Here' : 'Move Here'}
                    </BusyButton>
                  ))}
                </div>
              </div>
            ))}
          </div>
        ))}
      </div>

      <FormError error={moveErr} />
      <div className="modal-footer">
        <button type="button" className="btn" onClick={onClose}>Close</button>
      </div>
      </div>
    </ModalDialog>
  );
}
