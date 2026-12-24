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
import { useToast } from '../../core/toast.jsx';
import LoadError from '../../core/LoadError.jsx';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { holdFocus } from '../../core/holdFocus.js';

export default function SpeakerQueuePanel({ agendaId, items = [], onCallSpeaker }) {
  const showToast = useToast();
  const [speakers, setSpeakers] = useState([]);
  const [walkinName, setWalkinName] = useState('');
  const [walkinItemId, setWalkinItemId] = useState('');
  const [adding, setAdding] = useState(false);
  const [loadErr, setLoadErr] = useState('');
  const [addErr, setAddErr] = useState(null);

  const loadSpeakers = useCallback(async () => {
    if (!agendaId) return;
    try {
      const list = await api(`/api/agendas/${agendaId}/speakers`);
      setSpeakers(Array.isArray(list) ? list : []);
      setLoadErr('');
    } catch (err) {
      setLoadErr(err.message || 'The speaker queue could not be loaded.');
    }
  }, [agendaId]);

  useEffect(() => {
    loadSpeakers();
  }, [loadSpeakers]);

  async function addWalkin(e) {
    e.preventDefault();
    if (!walkinName.trim()) return;
    setAdding(true);
    setAddErr(null);
    try {
      await api(`/api/agendas/${agendaId}/speakers`, {
        method: 'POST',
        body: JSON.stringify({
          speaker_name: walkinName.trim(),
          agenda_item_id: walkinItemId ? Number(walkinItemId) : null,
        }),
      });
      announce(`${walkinName.trim()} added to the speaker queue`);
      setWalkinName('');
      await loadSpeakers();
    } catch (err) {
      setAddErr(err);
    } finally {
      setAdding(false);
    }
  }

  async function setSpeakerStatus(s, status) {
    const restore = holdFocus();
    try {
      await api(`/api/agendas/${agendaId}/speakers/${s.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      });
      if (status === 'speaking') {
        onCallSpeaker?.(s);
      }
      await loadSpeakers();
      if (status !== 'speaking') announce(`${s.speaker_name}: ${status}`);
      restore();
    } catch (err) {
      showToast(err.message || 'Failed to update speaker', 'error');
    }
  }

  return (
    <div style={{ marginTop: '.75rem', paddingTop: '.65rem', borderTop: '1px solid var(--cd-slate-200)' }}>
      <div className="between" style={{ marginBottom: '.45rem' }}>
        <strong style={{ fontSize: '.88rem' }}>Speaker Queue ({speakers.filter((s) => s.status === 'waiting' || s.status === 'speaking').length} active)</strong>
        <button type="button" className="btn sm" onClick={loadSpeakers}>Refresh</button>
      </div>

      {loadErr && <LoadError message={`Speaker queue: ${loadErr}`} onRetry={loadSpeakers} />}
      {speakers.length > 0 && (
        <div style={{ display: 'grid', gap: '.35rem', maxHeight: 200, overflowY: 'auto', marginBottom: '.55rem' }}>
          {speakers.map((s) => (
            <div
              key={s.id}
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: '.5rem',
                padding: '.35rem .55rem',
                borderRadius: '6px',
                border: '1px solid var(--cd-slate-200)',
                background: s.status === 'speaking' ? 'var(--cd-blue-50)' : 'var(--cd-white)',
                fontSize: '.82rem',
              }}
            >
              <div>
                <strong>#{s.queue_order} {s.speaker_name}</strong>
                {s.item_title ? <span className="muted"> · {s.item_title}</span> : null}
                <span className={`badge ${s.status === 'speaking' ? 'active' : 'draft'}`} style={{ marginLeft: '.35rem' }}>
                  {s.status}
                </span>
                {(s.organization || s.topic_note) && (
                  <div className="muted" style={{ overflowWrap: 'anywhere' }}>
                    {[s.organization, s.topic_note].filter(Boolean).join(' · ')}
                  </div>
                )}
              </div>
              <div style={{ display: 'flex', gap: '.25rem', flexShrink: 0 }}>
                {s.status === 'waiting' && (
                  <button type="button" className="btn sm primary" aria-label={`Call Up: ${s.speaker_name}`} data-focus-key={`speaker-action-${s.id}`} data-focus-group="speaker-action" onClick={() => setSpeakerStatus(s, 'speaking')}>
                    Call Up
                  </button>
                )}
                {s.status === 'speaking' && (
                  <button type="button" className="btn sm primary" aria-label={`Done: ${s.speaker_name}`} data-focus-key={`speaker-action-${s.id}`} data-focus-group="speaker-action" onClick={() => setSpeakerStatus(s, 'completed')}>
                    Done
                  </button>
                )}
                {(s.status === 'waiting' || s.status === 'speaking') && (
                  <button type="button" className="btn sm" aria-label={`Skip: ${s.speaker_name}`} data-focus-key={`speaker-skip-${s.id}`} data-focus-group="speaker-skip" onClick={() => setSpeakerStatus(s, 'skipped')}>
                    Skip
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      <form onSubmit={addWalkin} className="row" style={{ gap: '.4rem', flexWrap: 'wrap' }}>
        <label className="labelled-field">
          <span>Add walk-in speaker</span>
          <input aria-label="Add walk-in speaker"
            data-field="speaker_name"
            placeholder="Add walk-in speaker…"
            value={walkinName}
            onChange={(e) => setWalkinName(e.target.value)}
          />
        </label>
        <select
          value={walkinItemId}
          onChange={(e) => setWalkinItemId(e.target.value)}
          aria-label="Walk-in agenda item"
          data-field="agenda_item_id"
          style={{ width: 'auto', maxWidth: 180 }}
        >
          <option value="">General Comment</option>
          {items.map((it) => (
            <option key={it.id} value={it.id}>{it.position}. {it.title}</option>
          ))}
        </select>
        <BusyButton type="submit" className="btn sm" busy={adding || !walkinName.trim()}>
          Add
        </BusyButton>
        <FormError error={addErr} />
      </form>
    </div>
  );
}
