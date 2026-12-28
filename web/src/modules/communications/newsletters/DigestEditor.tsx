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

import React from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import { AudiencePicker } from './AudiencePicker.jsx';
import { SECTION_KIND_LABELS, toggleIn } from './types.js';
import type { AudienceData, DigestIssue, DigestItem } from './types.js';

interface DigestEditorProps {
  editing: DigestIssue;
  setEditing: (next: DigestIssue | null) => void;
  audiences: AudienceData;
  digestAudiences: string[];
  setDigestAudiences: React.Dispatch<React.SetStateAction<string[]>>;
  busy: 'build' | 'save' | 'test' | 'send' | null;
  onSave: () => void;
  onTest: () => void;
  onSend: () => void;
}

export function DigestEditor({
  editing, setEditing, audiences, digestAudiences, setDigestAudiences, busy, onSave, onTest, onSend,
}: DigestEditorProps) {
  function updateItem(sIdx: number, iIdx: number, patch: Partial<DigestItem>) {
    setEditing({
      ...editing,
      sections: editing.sections.map((sec, si) => (
        si !== sIdx ? sec : { ...sec, items: sec.items.map((it, ii) => (ii === iIdx ? { ...it, ...patch } : it)) }
      )),
    });
  }

  function addItem(sIdx: number) {
    setEditing({
      ...editing,
      sections: editing.sections.map((sec, si) => (
        si !== sIdx ? sec : { ...sec, items: [...sec.items, sec.kind === 'note' ? { body: '' } : { title: '', body: '' }] }
      )),
    });
  }

  function removeItem(sIdx: number, iIdx: number) {
    setEditing({
      ...editing,
      sections: editing.sections.map((sec, si) => (
        si !== sIdx ? sec : { ...sec, items: sec.items.filter((_, ii) => ii !== iIdx) }
      )),
    });
  }

  return (
    <div className="surface box-pad list-grid">
      <div className="between">
        <strong className="flush">Editing Draft: {editing.slug}</strong>
        <button type="button" className="btn sm" onClick={() => setEditing(null)}>Close Editor</button>
      </div>
      <AudiencePicker
        audiences={audiences}
        selected={digestAudiences}
        onToggle={(id) => setDigestAudiences((prev) => toggleIn(prev, id))}
      />
      <Field label="Subject">
        <input value={editing.subject} onChange={(e) => setEditing({ ...editing, subject: e.target.value })} />
      </Field>
      <Field label="Subtitle">
        <input value={editing.subtitle} onChange={(e) => setEditing({ ...editing, subtitle: e.target.value })} />
      </Field>

      {editing.sections.map((sec, sIdx) => (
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
        <BusyButton type="button" className="btn sm" busy={busy === 'save'} onClick={onSave}>
          {busy === 'save' ? 'Saving…' : 'Save Draft'}
        </BusyButton>
        <BusyButton type="button" className="btn sm" busy={busy === 'test'} onClick={onTest}>
          {busy === 'test' ? 'Sending Test…' : 'Send Test Email'}
        </BusyButton>
        <BusyButton type="button" className="btn sm primary" busy={busy === 'send'} onClick={onSend}>
          {busy === 'send' ? 'Sending…' : 'Send Digest'}
        </BusyButton>
      </div>
    </div>
  );
}
