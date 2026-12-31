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

import React, { useState } from 'react';
import { useWatch } from 'react-hook-form';
import StatusBadge from '../../core/StatusBadge.jsx';
import { api } from '../../core/api.js';
import { listOf, refresh } from '../../core/loaded.js';
import { useApi } from '../../core/useApi.js';
import { useToast } from '../../core/toast.jsx';
import LoadError from '../../core/LoadError.jsx';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import { holdFocus } from '../../core/holdFocus.js';
import type { AgendaItem, Speaker } from './types.js';
import { inWords } from '../../core/words.js';
import type { AgendaSpeakerOut } from '../../core/apiTypes/index.js';

interface SpeakerQueuePanelProps {
  agendaId: number;
  items?: AgendaItem[];
  onCallSpeaker?: (speaker: Speaker) => void;
}

export default function SpeakerQueuePanel({ agendaId, items = [], onCallSpeaker }: SpeakerQueuePanelProps) {
  const showToast = useToast();
  const { data, error: loadErr, reload } = useApi<AgendaSpeakerOut[]>(`/api/agendas/${agendaId}/speakers`, { fallback: 'The speaker queue could not be loaded.' });
  const speakers = listOf(data);
  // The item stays for the next speaker.
  const [itemId, setItemId] = useState('');
  const walkin = useAppForm({
    values: { speaker_name: '', agenda_item_id: itemId },
    blankAfter: true,
    send: ({ speaker_name, agenda_item_id }) => api<AgendaSpeakerOut>(`/api/agendas/${agendaId}/speakers`, {
      method: 'POST',
      body: JSON.stringify({ speaker_name: speaker_name.trim(), agenda_item_id: agenda_item_id ? Number(agenda_item_id) : null }),
    }),
    done: (_, { speaker_name, agenda_item_id }) => {
      setItemId(agenda_item_id);
      announce(`${speaker_name.trim()} added to the speaker queue`);
      return refresh('/api/agendas');
    },
  });
  const named = useWatch({ control: walkin.control, name: 'speaker_name' }).trim();

  async function setSpeakerStatus(s: Speaker, status: string) {
    const restore = holdFocus();
    try {
      await api(`/api/agendas/${agendaId}/speakers/${s.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      });
      if (status === 'speaking') {
        onCallSpeaker?.(s);
      }
      await refresh('/api/agendas');
      if (status !== 'speaking') announce(`${s.speaker_name}: ${inWords('speaker_status', status)}`);
      restore();
    } catch (err) {
      showToast((err as Error).message || 'Failed to update speaker', 'error');
    }
  }

  return (
    <div className="divided">
      <div className="between gap-below">
        <div className="small-text"><h3 className="plain-heading">Speaker Queue ({speakers.filter((s) => s.status === 'waiting' || s.status === 'speaking').length} active)</h3></div>
        <button type="button" className="btn sm" onClick={reload}>Refresh</button>
      </div>

      {loadErr && <LoadError message={`Speaker queue: ${loadErr}`} onRetry={reload} />}
      {speakers.length > 0 && (
        <div className="stack-sm scroll-y gap-below">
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
                <strong>{s.queue_place ? `#${s.queue_place} ` : ''}{s.speaker_name}</strong>
                {s.item_title ? <span className="muted"> · {s.item_title}</span> : null}
                <StatusBadge kind="speaker_status" status={s.status} className="gap-left" />
                {(s.organization || s.topic_note) && (
                  <div className="muted wrap-anywhere">
                    {[s.organization, s.topic_note].filter(Boolean).join(' · ')}
                  </div>
                )}
              </div>
              <div className="inline-group keep-size">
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

      <Form of={walkin} className="row wraps">
        <label className="labelled-field">
          <span>Add walk-in speaker</span>
          <input aria-label="Add walk-in speaker" placeholder="Add walk-in speaker…" {...walkin.register('speaker_name')} />
        </label>
        <label className="labelled-field">
          <span>Walk-in agenda item</span>
          <select className="fit-width excerpt" {...walkin.register('agenda_item_id')}>
            <option value="">General Comment</option>
            {items.map((it) => (
              <option key={it.id} value={it.id}>{it.position}. {it.title}</option>
            ))}
          </select>
        </label>
        <BusyButton type="submit" className="btn sm" busy={walkin.busy || !named}>
          Add
        </BusyButton>
      </Form>
    </div>
  );
}
