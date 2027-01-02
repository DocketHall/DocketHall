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
import { announce } from '../../../core/announce.js';
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import CloseDialogButton from '../../../core/CloseDialogButton.jsx';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import ModalDialog from '../../../core/ModalDialog.jsx';
import ModalHeader from '../../../core/ModalHeader.jsx';
import { counted } from '../../../core/words.js';
import RollCallVotes from '../live/RollCallVotes.jsx';
import { rollCallRows, trimmed } from '../rollCall.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';
import type { AgendaItem, AgendaMotion, UpdateAgenda } from '../types.js';

const BLANK = {
  minutes_motion_by: '', minutes_second_by: '', minutes_action: '', minutes_vote: '', minutes_roll_call: [] as AgendaMotion['minutes_roll_call'],
};

interface SharedVoteDialogProps {
  agendaId: number;
  section: string;
  /** The items of the section that have no result yet. */
  items: AgendaItem[];
  members: string[];
  attendance?: string;
  onSaved?: UpdateAgenda;
  onClose: () => void;
}

/** One motion and one vote for the items of a consent agenda. */
export default function SharedVoteDialog({ agendaId, section, items, members, attendance, onSaved, onClose }: SharedVoteDialogProps) {
  const [pulled, setPulled] = useState<number[]>([]);
  const together = items.filter((item) => !pulled.includes(item.id));
  const form = useAppForm({
    values: BLANK,
    send: (values) => api<AgendaDetailOut>(`/api/agendas/${agendaId}/shared-vote`, {
      method: 'POST', body: JSON.stringify({ ...trimmed(values), item_ids: together.map((item) => item.id) }),
    }),
    done: (updated) => {
      announce(`Recorded one vote for ${counted(together.length, 'item')}`);
      onSaved?.(updated);
      onClose();
    },
  });
  const values = useWatch({ control: form.control }) as typeof BLANK;
  const pull = (id: number) => setPulled((before) => (before.includes(id) ? before.filter((one) => one !== id) : [...before, id]));

  return (
    <ModalDialog ariaLabelledBy="shared-vote-title" onClose={onClose} busy={form.busy} className="modal-backdrop">
      <div className="modal-card lg">
        <ModalHeader id="shared-vote-title">One Vote for {section}</ModalHeader>
        <Form of={form} className="form-stack">
          <fieldset className="gap-below">
            <legend>Items in this motion</legend>
            <p className="field-hint">Clear the box of an item that a member asked to discuss. Record its vote on the item itself.</p>
            {items.map((item) => (
              <label key={item.id} className="check-option">
                <input type="checkbox" className="fit-width" checked={!pulled.includes(item.id)} onChange={() => pull(item.id)} />
                <span>{item.position}. {item.title}</span>
              </label>
            ))}
          </fieldset>
          <Field label="Motion By">
            <input {...form.register('minutes_motion_by')} />
          </Field>
          <Field label="Seconded By">
            <input {...form.register('minutes_second_by')} />
          </Field>
          <RollCallVotes
            rollCall={rollCallRows(values.minutes_roll_call, members)}
            values={values}
            setValues={(patch) => {
              for (const [field, value] of Object.entries(patch)) form.set(field as keyof typeof BLANK, value as never);
            }}
            attendance={attendance}
            fillOutcome
          />
          <Field label="Vote Tally">
            <input placeholder="e.g. 5-0" {...form.register('minutes_vote')} />
          </Field>
          <Field label="Action Taken" required>
            <input list="minutes-action-datalist" {...form.register('minutes_action')} />
          </Field>
          {together.length < 2 && <p className="muted small-text" role="status">Choose at least two items. Record the vote on a single item on the item itself.</p>}
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={form.busy} unavailable={together.length < 2}>Record Vote for {counted(together.length, 'Item')}</BusyButton>
            <CloseDialogButton className="btn" />
          </div>
        </Form>
      </div>
    </ModalDialog>
  );
}
