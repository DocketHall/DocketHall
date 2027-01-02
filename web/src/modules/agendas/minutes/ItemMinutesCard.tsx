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
import { api } from '../../../core/api.js';
import { allAyes, itemMinutes, rollCallRows, trimmed, voteChange } from '../rollCall.js';
import type { ItemMinutes } from '../rollCall.js';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import { announce } from '../../../core/announce.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { useUnsavedChanges } from '../../../core/unsavedChanges.js';
import FurtherMotions from './FurtherMotions.jsx';
import useAutosave from './useAutosave.js';
import VoteNeededField from './VoteNeededField.jsx';
import type { AgendaItem, UpdateAgenda } from '../types.js';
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
  const [message, setMessage] = useState('');
  const form = useAppForm({
    values: itemMinutes(item),
    record: item.id,
    send: async (_, { changes, opened }) => {
      if (!Object.keys(changes).length) {
        setMessage('No changes to save.');
        announce('No changes to save');
        return NOT_SENT;
      }
      setMessage('');
      return api<AgendaDetailOut>(`/api/agendas/${agendaId}/items/${item.id}`, { method: 'PATCH', body: JSON.stringify(trimmed(changes)), opened });
    },
    done: (updated) => {
      onSaved?.(updated);
      setMessage('Saved.');
      announce(`Minutes saved for item ${item.position}`);
    },
  });
  const autosave = useAutosave(form, !locked);
  const [minutes_roll_call, minutes_vote, minutes_action, minutes_vote_needed] = useWatch({
    control: form.control, name: ['minutes_roll_call', 'minutes_vote', 'minutes_action', 'minutes_vote_needed'],
  });
  const outcome = { minutes_vote, minutes_action, minutes_vote_needed };
  const [addedMembers, setAddedMembers] = useState<string[]>([]);
  const [newMember, setNewMember] = useState('');
  useUnsavedChanges(Boolean(newMember.trim()));
  const rollCall = rollCallRows(minutes_roll_call, [...rosterMembers, ...addedMembers]);

  /** The votes, and the tally and the outcome that follow them. */
  const setVotes = (change: Partial<ItemMinutes>) => {
    for (const [name, value] of Object.entries(change)) form.set(name as keyof ItemMinutes, value);
  };

  function addMemberToRollCall() {
    const m = newMember.trim();
    if (!m) return;
    if (!rollCall.some((r) => r.member.toLowerCase() === m.toLowerCase())) {
      setAddedMembers((prev) => [...prev, m]);
    }
    setNewMember('');
  }

  return (
    <div className="card" role="group" onBlur={autosave.onBlur} aria-labelledby={`minutes-item-${item.id}`}>
      <div className="between wraps-head">
        <h3 id={`minutes-item-${item.id}`} className="block-title">{item.position}. {item.title}</h3>
        <div className="icon-row">
          <label htmlFor={`agendaminutestab-ord-res-${item.id}`} className="muted small-text">Ord / Res #:</label>
          <input id={`agendaminutestab-ord-res-${item.id}`}
            className="input-sm"
            placeholder="e.g. Ord. 2026-04"
            {...form.register('ordinance_number')}
          />
        </div>
      </div>
      <Form of={form} takeFocus={!autosave.byItself} onSubmitCapture={autosave.onSubmitCapture} fields={{ ordinance_number: `agendaminutestab-ord-res-${item.id}` }}>
        <div className="row gap-below">
          <div className="field field-sm">
            <label htmlFor={`agendaminutestab-action-taken-${item.id}`}>Action Taken</label>
            <input id={`agendaminutestab-action-taken-${item.id}`} list="minutes-action-datalist" placeholder="e.g. Passed / Approved" {...form.register('minutes_action')} />
          </div>
          <div className="field field-sm">
            <label htmlFor={`agendaminutestab-motion-by-${item.id}`}>Motion By</label>
            <input id={`agendaminutestab-motion-by-${item.id}`} placeholder="e.g. Councilmember Lee" {...form.register('minutes_motion_by')} />
          </div>
          <div className="field field-sm">
            <label htmlFor={`agendaminutestab-seconded-by-${item.id}`}>Seconded By</label>
            <input id={`agendaminutestab-seconded-by-${item.id}`} placeholder="e.g. Councilmember Patel" {...form.register('minutes_second_by')} />
          </div>
          <div className="field field-sm">
            <label htmlFor={`agendaminutestab-vote-tally-${item.id}`}>Vote Tally</label>
            <input id={`agendaminutestab-vote-tally-${item.id}`} placeholder="e.g. 5-0" {...form.register('minutes_vote')} />
          </div>
          <VoteNeededField {...form.register('minutes_vote_needed')} />
        </div>

        <div className="gap-below box-pad surface">
          <div className="between wraps-row">
            <div className="small-text"><h4 className="plain-heading">Roll-Call Votes</h4></div>
            <div className="inline-group align-end">
              {rollCall.length > 0 && (
                <button type="button" className="btn sm" aria-label={`All Ayes: item ${item.position}`} onClick={() => setVotes(allAyes(outcome, rollCall, attendance, { fillOutcome: true }))}>All Ayes</button>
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
                          onClick={() => setVotes(voteChange(outcome, rollCall, rc.member, vk, { fillOutcome: true }))}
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
          <textarea id={`agendaminutestab-minutes-discussion-notes-${item.id}`} rows={2} placeholder="Summary of discussion, public comment, or conditions..." {...form.register('minutes_notes')} />
        </div>
        <div className="actions">
          <BusyButton type="submit" className="btn sm primary" aria-label={`Save Item Minutes: item ${item.position}`} busy={form.busy}>Save Item Minutes</BusyButton>
          {message && !form.error && <span className="ok-msg flush">{message}</span>}
        </div>
      </Form>
      <FurtherMotions agendaId={agendaId} item={item} members={rosterMembers} attendance={attendance} onSaved={onSaved} />
    </div>
  );
}
