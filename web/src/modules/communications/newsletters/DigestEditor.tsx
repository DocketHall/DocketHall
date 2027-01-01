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

import React, { useRef, useState } from 'react';
import { useWatch } from 'react-hook-form';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import FormError from '../../../core/FormError.jsx';
import { api } from '../../../core/api.js';
import { useAppForm } from '../../../core/form.js';
import { guardNavigation } from '../../../core/unsavedChanges.js';
import { refresh } from '../../../core/loaded.js';
import { counted } from '../../../core/words.js';
import type { DigestIssueOut, DigestOut, DigestTestOut } from '../../../core/apiTypes/index.js';
import { AudiencePicker } from './AudiencePicker.jsx';
import { SECTION_KIND_LABELS, someoneIn, toggleIn } from './types.js';
import type { AudienceData, DigestIssue, DigestItem, DigestSection } from './types.js';

interface DigestEditorProps {
  digest: DigestIssue;
  audiences: AudienceData;
  /** The draft as the server has it now. */
  onSaved: (saved: DigestIssueOut) => void;
  onClose: () => void;
  /** What to say about the last press; '' while the next is on its way. */
  onMessage: (message: string) => void;
}

const PATH = '/api/communications/newsletters';

type Action = 'save' | 'test' | 'send';

export function DigestEditor({ digest, audiences, onSaved, onClose, onMessage }: DigestEditorProps) {
  const [action, setAction] = useState<Action>('save');
  const pressed = useRef<Action>('save');
  const form = useAppForm({
    values: {
      audiences: (digest.topic || 'all').split(',').map((x) => x.trim()).filter(Boolean),
      subject: digest.subject,
      subtitle: digest.subtitle,
      sections: digest.sections,
    },
    record: digest.id,
    send: async (values, { changes, opened }) => {
      const wanted = pressed.current;
      onMessage('');
      // The server emails the draft that it has, so what was typed is saved first.
      if (wanted === 'save' || Object.keys(changes).length) {
        const { audiences: chosen, ...draft } = values;
        onSaved(await api<DigestIssueOut>(`${PATH}/digests/${digest.id}`, { method: 'PUT', body: JSON.stringify({ ...draft, topic: someoneIn(chosen).join(',') }), opened }));
      }
      if (wanted === 'test') {
        const res = await api<DigestTestOut>(`${PATH}/digests/${digest.id}/test`, { method: 'POST' });
        return { sent: false, message: `Test digest sent to ${res.sent_to}.` };
      }
      if (wanted === 'send') {
        const res = await api<DigestOut>(`${PATH}/digests/${digest.id}/send`, { method: 'POST' });
        return { sent: true, message: `Digest queued for ${counted(res.recipient_count, 'recipient')}.` };
      }
      return { sent: false, message: 'Draft saved.' };
    },
    done: async ({ sent, message }) => {
      if (sent) {
        onClose();
        await refresh(PATH);
      }
      onMessage(message);
    },
  });
  const [selected, sections] = useWatch({ control: form.control, name: ['audiences', 'sections'] });
  const busy = form.busy ? action : null;

  function press(next: Action) {
    if (form.busy) return;
    pressed.current = next;
    setAction(next);
    void form.submit();
  }

  const changeItems = (sIdx: number, change: (items: DigestItem[], kind: DigestSection['kind']) => DigestItem[]) => (
    form.set('sections', sections.map((sec, si) => (si === sIdx ? { ...sec, items: change(sec.items, sec.kind) } : sec)))
  );
  const updateItem = (sIdx: number, iIdx: number, patch: Partial<DigestItem>) => (
    changeItems(sIdx, (items) => items.map((it, ii) => (ii === iIdx ? { ...it, ...patch } : it)))
  );
  const addItem = (sIdx: number) => changeItems(sIdx, (items, kind) => [...items, kind === 'note' ? { body: '' } : { title: '', body: '' }]);
  const removeItem = (sIdx: number, iIdx: number) => changeItems(sIdx, (items) => items.filter((_, ii) => ii !== iIdx));

  return (
    <div className="surface box-pad list-grid">
      <div className="between">
        <strong className="flush">Editing Draft: {digest.slug}</strong>
        <button type="button" className="btn sm" onClick={() => { void guardNavigation(onClose); }}>Close Editor</button>
      </div>
      <FormError error={form.error} />
      <AudiencePicker
        audiences={audiences}
        selected={selected}
        onToggle={(id) => form.set('audiences', toggleIn(selected, id))}
      />
      <Field label="Subject">
        <input {...form.register('subject')} />
      </Field>
      <Field label="Subtitle">
        <input {...form.register('subtitle')} />
      </Field>

      {sections.map((sec, sIdx) => (
        <div key={`${sec.kind}-${sIdx}`} className="list-grid gap-above">
          <div className="between">
            <strong>{sec.heading || SECTION_KIND_LABELS[sec.kind] || sec.kind}</strong>
            <button type="button" className="btn sm" onClick={() => addItem(sIdx)}>
              + Add {SECTION_KIND_LABELS[sec.kind] || 'Item'}
            </button>
          </div>
          {sec.items.map((item, iIdx) => (
            <div key={iIdx} className="surface box-pad list-grid">
              {sec.kind !== 'note' && (
                <div className="row">
                  <Field label="Title" className="field-main">
                    <input value={item.title || ''} onChange={(e) => updateItem(sIdx, iIdx, { title: e.target.value })} />
                  </Field>
                  {(sec.kind === 'events' || sec.kind === 'meetings') && (
                    <Field label="When">
                      <input value={item.when || ''} onChange={(e) => updateItem(sIdx, iIdx, { when: e.target.value })} />
                    </Field>
                  )}
                  {sec.kind === 'events' && (
                    <Field label="Location">
                      <input value={item.location || ''} onChange={(e) => updateItem(sIdx, iIdx, { location: e.target.value })} />
                    </Field>
                  )}
                  {sec.kind === 'meetings' && (
                    <div className="field">
                      <label htmlFor={`nl-dg-status-${sIdx}-${iIdx}`}>Status</label>
                      <select
                        id={`nl-dg-status-${sIdx}-${iIdx}`}
                        value={item.status || ''}
                        onChange={(e) => updateItem(sIdx, iIdx, { status: e.target.value })}
                      >
                        <option value="">Regular</option>
                        <option value="special">Special Meeting</option>
                        <option value="rescheduled">Rescheduled</option>
                        <option value="cancelled">Cancelled</option>
                      </select>
                    </div>
                  )}
                </div>
              )}
              <Field label="Body">
                <textarea rows={2} value={item.body || ''} onChange={(e) => updateItem(sIdx, iIdx, { body: e.target.value })} />
              </Field>
              {sec.kind === 'announcements' && (
                <Field label="Optional Link URL">
                  <input placeholder="https://..." value={item.url || ''} onChange={(e) => updateItem(sIdx, iIdx, { url: e.target.value })} />
                </Field>
              )}
              <div>
                <button type="button" className="btn sm danger" onClick={() => removeItem(sIdx, iIdx)}>
                  Remove Item
                </button>
              </div>
            </div>
          ))}
        </div>
      ))}

      <div className="cluster gap-above">
        <BusyButton type="button" className="btn sm" busy={busy === 'save'} onClick={() => press('save')}>
          {busy === 'save' ? 'Saving…' : 'Save Draft'}
        </BusyButton>
        <BusyButton type="button" className="btn sm" busy={busy === 'test'} onClick={() => press('test')}>
          {busy === 'test' ? 'Sending Test…' : 'Send Test Email'}
        </BusyButton>
        <BusyButton type="button" className="btn sm primary" busy={busy === 'send'} onClick={() => press('send')}>
          {busy === 'send' ? 'Sending…' : 'Send Digest'}
        </BusyButton>
      </div>
    </div>
  );
}
