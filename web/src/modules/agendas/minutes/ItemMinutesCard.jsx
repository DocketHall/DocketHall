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
import { itemMinutes, rollCallRows, trimmed, voteChange } from '../rollCall.js';
import { useRecordEdits } from '../../../core/recordForm.js';
import { announce } from '../../../core/announce.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';

export default function ItemMinutesCard({ agendaId, item, rosterMembers, onSaved }) {
  const saved = itemMinutes(item);
  const edits = useRecordEdits(item.id, saved);
  const { changed, setValues, markSaved } = edits;
  const values = /** @type {typeof saved} */ (edits.values);
  const [addedMembers, setAddedMembers] = useState([]);
  const [newMember, setNewMember] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(/** @type {import('../types.js').FormMessage} */ ({ text: '', isError: false }));
  const rollCall = rollCallRows(values.minutes_roll_call, [...rosterMembers, ...addedMembers]);

  function addMemberToRollCall() {
    const m = newMember.trim();
    if (!m) return;
    if (!rollCall.some((r) => r.member.toLowerCase() === m.toLowerCase())) {
      setAddedMembers((prev) => [...prev, m]);
    }
    setNewMember('');
  }

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!Object.keys(changed).length) {
      setMsg({ text: 'No changes to save.', isError: false });
      return;
    }
    setBusy(true);
    setMsg({ text: '', isError: false });
    try {
      const updated = await api(`/api/agendas/${agendaId}/items/${item.id}`, {
        method: 'PATCH',
        body: JSON.stringify(trimmed(changed)),
      });
      onSaved?.(updated);
      markSaved(changed);
      setMsg({ text: 'Saved.', isError: false });
      announce(`Minutes saved for item ${item.position}`);
    } catch (err) {
      setMsg({ text: err.message, isError: true, error: err });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card" role="group" aria-labelledby={`minutes-item-${item.id}`}>
      <div className="between" style={{ marginBottom: '.65rem', gap: '.5rem', flexWrap: 'wrap' }}>
        <h3 id={`minutes-item-${item.id}`} style={{ margin: 0, fontSize: '1rem' }}>{item.position}. {item.title}</h3>
        <div style={{ display: 'flex', alignItems: 'center', gap: '.4rem' }}>
          <label htmlFor={`agendaminutestab-ord-res-${item.id}`} className="muted" style={{ fontSize: '.8rem' }}>Ord / Res #:</label>
          <input id={`agendaminutestab-ord-res-${item.id}`}
            style={{ width: 150 }}
            placeholder="e.g. Ord. 2026-04"
            value={values.ordinance_number}
            onChange={(e) => setValues({ ordinance_number: e.target.value })}
          />
        </div>
      </div>
      <form onSubmit={handleSubmit}>
        <div className="row" style={{ marginBottom: '.6rem' }}>
          <div className="field" style={{ minWidth: '150px', flex: 1 }}>
            <label htmlFor={`agendaminutestab-action-taken-${item.id}`}>Action Taken</label>
            <input id={`agendaminutestab-action-taken-${item.id}`} list="minutes-action-datalist" placeholder="e.g. Passed / Approved" value={values.minutes_action} onChange={(e) => setValues({ minutes_action: e.target.value })} />
          </div>
          <div className="field" style={{ minWidth: '150px', flex: 1 }}>
            <label htmlFor={`agendaminutestab-motion-by-${item.id}`}>Motion By</label>
            <input id={`agendaminutestab-motion-by-${item.id}`} placeholder="e.g. Councilmember Lee" value={values.minutes_motion_by} onChange={(e) => setValues({ minutes_motion_by: e.target.value })} />
          </div>
          <div className="field" style={{ minWidth: '150px', flex: 1 }}>
            <label htmlFor={`agendaminutestab-seconded-by-${item.id}`}>Seconded By</label>
            <input id={`agendaminutestab-seconded-by-${item.id}`} placeholder="e.g. Councilmember Patel" value={values.minutes_second_by} onChange={(e) => setValues({ minutes_second_by: e.target.value })} />
          </div>
          <div className="field" style={{ minWidth: '150px', flex: 1 }}>
            <label htmlFor={`agendaminutestab-vote-tally-${item.id}`}>Vote Tally</label>
            <input id={`agendaminutestab-vote-tally-${item.id}`} placeholder="e.g. 5-0" value={values.minutes_vote} onChange={(e) => setValues({ minutes_vote: e.target.value })} />
          </div>
        </div>

        <div style={{ marginBottom: '.65rem', padding: '.6rem', border: '1px solid var(--cd-slate-200)', borderRadius: 6, background: 'var(--cd-slate-50)' }}>
          <div className="between" style={{ marginBottom: '.4rem', flexWrap: 'wrap', gap: '.4rem' }}>
            <strong style={{ fontSize: '.86rem' }}>Roll-Call Votes</strong>
            <div style={{ display: 'flex', gap: '.35rem' }}>
              <label className="labelled-field">
                <span>Add councilmember</span>
                <input aria-label={`Add councilmember for item ${item.position}`}
                  style={{ width: 180 }}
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
            <div className="muted" style={{ fontSize: '.82rem' }}>Add councilmembers above to record Aye / Nay / Abstain / Absent votes.</div>
          ) : (
            <div style={{ display: 'grid', gap: '.35rem' }}>
              {rollCall.map((rc) => (
                <div key={rc.member} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '.5rem', flexWrap: 'wrap' }}>
                  <span style={{ fontSize: '.88rem', fontWeight: 500 }}>{rc.member}</span>
                  <div style={{ display: 'flex', gap: '.25rem' }}>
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

        <div className="field" style={{ marginBottom: '.6rem' }}>
          <label htmlFor={`agendaminutestab-minutes-discussion-notes-${item.id}`}>Minutes / Discussion Notes</label>
          <textarea id={`agendaminutestab-minutes-discussion-notes-${item.id}`} rows={2} placeholder="Summary of discussion, public comment, or conditions..." value={values.minutes_notes} onChange={(e) => setValues({ minutes_notes: e.target.value })} />
        </div>
        <div className="actions">
          <BusyButton type="submit" className="btn sm primary" aria-label={`Save Item Minutes: item ${item.position}`} busy={busy}>Save Item Minutes</BusyButton>
          {msg.text && !msg.isError && <span role="status" className="ok-msg" style={{ margin: 0 }}>{msg.text}</span>}
        </div>
        <div>
          <FormError
            error={msg.isError ? (msg.error || msg.text) : null}
            fields={{ minutes_action: `agendaminutestab-action-taken-${item.id}`, minutes_motion_by: `agendaminutestab-motion-by-${item.id}`, minutes_second_by: `agendaminutestab-seconded-by-${item.id}`, minutes_vote: `agendaminutestab-vote-tally-${item.id}`, minutes_notes: `agendaminutestab-minutes-discussion-notes-${item.id}`, ordinance_number: `agendaminutestab-ord-res-${item.id}` }}
          />
        </div>
      </form>
    </div>
  );
}
