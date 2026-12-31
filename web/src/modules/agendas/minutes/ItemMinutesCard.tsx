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
import { api } from '../../../core/api.js';
import { allAyes, itemMinutes, rollCallRows, trimmed, voteChange } from '../rollCall.js';
import { useRecordEdits } from '../../../core/recordForm.js';
import { announce } from '../../../core/announce.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import useAutosave from './useAutosave.js';
import type { FormEvent } from 'react';
import type { AgendaItem, FormMessage, UpdateAgenda } from '../types.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

interface ItemMinutesCardProps {
  agendaId: number;
  item: AgendaItem;
  rosterMembers: string[];
  /** The attendance as typed, which says who is absent. */
  attendance?: string;
  /** The minutes are approved, so nothing saves by itself. */
  locked?: boolean;
  onSaved?: UpdateAgenda;
}

export default function ItemMinutesCard({ agendaId, item, rosterMembers, attendance = '', locked = false, onSaved }: ItemMinutesCardProps) {
  const saved = itemMinutes(item);
  const edits = useRecordEdits(item.id, saved);
  const { changed, opened, setValues, markSaved } = edits;
  const values = edits.values;
  const [addedMembers, setAddedMembers] = useState<string[]>([]);
  const [newMember, setNewMember] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<FormMessage>({ text: '', isError: false });
  const rollCall = rollCallRows(values.minutes_roll_call, [...rosterMembers, ...addedMembers]);

  function addMemberToRollCall() {
    const m = newMember.trim();
    if (!m) return;
    if (!rollCall.some((r) => r.member.toLowerCase() === m.toLowerCase())) {
      setAddedMembers((prev) => [...prev, m]);
    }
    setNewMember('');
  }

  /** Whether it was saved. */
  const save = async (byItself = false) => {
    setBusy(true);
    setMsg({ text: '', isError: false });
    try {
      const updated = await api<AgendaDetailOut>(`/api/agendas/${agendaId}/items/${item.id}`, {
        method: 'PATCH',
        body: JSON.stringify(trimmed(changed)),
        opened,
      });
      onSaved?.(updated);
      markSaved(changed);
      setMsg({ text: 'Saved.', isError: false });
      announce(`Minutes saved for item ${item.position}`);
      return true;
    } catch (err) {
      // What a failed request or upload throws is an Error.
      setMsg({ text: (err as Error).message, isError: true, error: err, byItself });
      return false;
    } finally {
      setBusy(false);
    }
  };
  const autosave = useAutosave(changed, !locked, () => save(true));

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    if (!Object.keys(changed).length) {
      setMsg({ text: 'No changes to save.', isError: false });
      announce('No changes to save');
      return;
    }
    await save();
  };

  return (
    <div className="card" role="group" onBlur={autosave.onBlur} aria-labelledby={`minutes-item-${item.id}`}>
      <div className="between wraps-head">
        <h3 id={`minutes-item-${item.id}`} className="block-title">{item.position}. {item.title}</h3>
        <div className="icon-row">
          <label htmlFor={`agendaminutestab-ord-res-${item.id}`} className="muted small-text">Ord / Res #:</label>
          <input id={`agendaminutestab-ord-res-${item.id}`}
            className="input-sm"
            placeholder="e.g. Ord. 2026-04"
            value={values.ordinance_number}
            onChange={(e) => setValues({ ordinance_number: e.target.value })}
          />
        </div>
      </div>
      <form onSubmit={handleSubmit}>
        <div className="row gap-below">
          <div className="field field-sm">
            <label htmlFor={`agendaminutestab-action-taken-${item.id}`}>Action Taken</label>
            <input id={`agendaminutestab-action-taken-${item.id}`} list="minutes-action-datalist" placeholder="e.g. Passed / Approved" value={values.minutes_action} onChange={(e) => setValues({ minutes_action: e.target.value })} />
          </div>
          <div className="field field-sm">
            <label htmlFor={`agendaminutestab-motion-by-${item.id}`}>Motion By</label>
            <input id={`agendaminutestab-motion-by-${item.id}`} placeholder="e.g. Councilmember Lee" value={values.minutes_motion_by} onChange={(e) => setValues({ minutes_motion_by: e.target.value })} />
          </div>
          <div className="field field-sm">
            <label htmlFor={`agendaminutestab-seconded-by-${item.id}`}>Seconded By</label>
            <input id={`agendaminutestab-seconded-by-${item.id}`} placeholder="e.g. Councilmember Patel" value={values.minutes_second_by} onChange={(e) => setValues({ minutes_second_by: e.target.value })} />
          </div>
          <div className="field field-sm">
            <label htmlFor={`agendaminutestab-vote-tally-${item.id}`}>Vote Tally</label>
            <input id={`agendaminutestab-vote-tally-${item.id}`} placeholder="e.g. 5-0" value={values.minutes_vote} onChange={(e) => setValues({ minutes_vote: e.target.value })} />
          </div>
        </div>

        <div className="gap-below box-pad surface">
          <div className="between wraps-row">
            <div className="small-text"><h4 className="plain-heading">Roll-Call Votes</h4></div>
            <div className="inline-group align-end">
              {rollCall.length > 0 && (
                <button type="button" className="btn sm" aria-label={`All Ayes: item ${item.position}`} onClick={() => setValues(allAyes(values, rollCall, attendance, { fillOutcome: true }))}>All Ayes</button>
              )}
              <label className="labelled-field">
                <span>Add councilmember</span>
                <input aria-label={`Add councilmember for item ${item.position}`}
                  className="input-sm"
                  placeholder="Add councilmember…"
                  value={newMember}
                  onChange={(e) => setNewMember(e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addMemberToRollCall(); } }}
                />
              </label>
              <button type="button" className="btn sm" aria-label={`+ Member: item ${item.position}`} onClick={addMemberToRollCall}>+ Member</button>
            </div>
          </div>
          {!rollCall.length ? (
            <div className="muted small-text">Add councilmembers above to record Aye / Nay / Abstain / Absent votes.</div>
          ) : (
            <div className="stack-sm">
              {rollCall.map((rc) => (
                <div key={rc.member} className="cluster-between">
                  <span className="small-text">{rc.member}</span>
                  <div className="inline-group">
                    {[
                      ['aye', 'Aye', 'var(--cd-green-700)'],
                      ['nay', 'Nay', 'var(--cd-red-700)'],
                      ['abstain', 'Abstain', 'var(--cd-amber-700)'],
                      ['absent', 'Absent', 'var(--cd-slate-600)'],
                    ].map(([vk, lbl, clr]) => {
                      const active = rc.vote === vk;
                      return (
                        <button
                          key={vk}
                          type="button"
                          className="btn sm"
                          aria-pressed={active}
                          aria-label={`${lbl}: ${rc.member}, item ${item.position}`}
                          onClick={() => setValues(voteChange(values, rollCall, rc.member, vk, { fillOutcome: true }))}
                          style={{
                            background: active ? clr : 'var(--cd-white)',
                            color: active ? 'var(--cd-white)' : 'var(--cd-slate-700)',
                            borderColor: active ? clr : 'var(--cd-slate-500)',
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

        <div className="field gap-below">
          <label htmlFor={`agendaminutestab-minutes-discussion-notes-${item.id}`}>Minutes / Discussion Notes</label>
          <textarea id={`agendaminutestab-minutes-discussion-notes-${item.id}`} rows={2} placeholder="Summary of discussion, public comment, or conditions..." value={values.minutes_notes} onChange={(e) => setValues({ minutes_notes: e.target.value })} />
        </div>
        <div className="actions">
          <BusyButton type="submit" className="btn sm primary" aria-label={`Save Item Minutes: item ${item.position}`} busy={busy}>Save Item Minutes</BusyButton>
          {msg.text && !msg.isError && <span className="ok-msg flush">{msg.text}</span>}
        </div>
        <div>
          <FormError
            error={msg.isError ? (msg.error || msg.text) : null}
            takeFocus={!msg.byItself}
            fields={{ minutes_action: `agendaminutestab-action-taken-${item.id}`, minutes_motion_by: `agendaminutestab-motion-by-${item.id}`, minutes_second_by: `agendaminutestab-seconded-by-${item.id}`, minutes_vote: `agendaminutestab-vote-tally-${item.id}`, minutes_notes: `agendaminutestab-minutes-discussion-notes-${item.id}`, ordinance_number: `agendaminutestab-ord-res-${item.id}` }}
          />
        </div>
      </form>
    </div>
  );
}
