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
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import FormError from '../../../core/FormError.jsx';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import { holdFocus } from '../../../core/holdFocus.js';
import RollCallVotes from '../live/RollCallVotes.jsx';
import { rollCallRows, trimmed } from '../rollCall.js';
import VoteNeededField from './VoteNeededField.jsx';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';
import type { AgendaItem, AgendaMotion, UpdateAgenda } from '../types.js';

const BLANK = {
  motion: '', minutes_motion_by: '', minutes_second_by: '', minutes_action: '', minutes_vote: '',
  minutes_roll_call: [] as AgendaMotion['minutes_roll_call'], minutes_vote_needed: '' as AgendaMotion['minutes_vote_needed'],
};

interface MotionFormProps {
  address: string;
  /** What screen readers call this motion, such as "motion 2 on item 4". */
  name: string;
  motion?: AgendaMotion;
  members: string[];
  attendance?: string;
  onSaved?: UpdateAgenda;
  onClose?: () => void;
}

function MotionForm({ address, name, motion, members, attendance, onSaved, onClose }: MotionFormProps) {
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<unknown>(null);
  const form = useAppForm({
    values: motion ? Object.fromEntries(Object.keys(BLANK).map((key) => [key, motion[key as keyof typeof BLANK]])) as typeof BLANK : BLANK,
    record: motion?.id ?? 'new',
    send: async (values, { changes, opened }) => {
      if (!motion) return api<AgendaDetailOut>(address, { method: 'POST', body: JSON.stringify(trimmed(values)) });
      if (Object.keys(changes).length) return api<AgendaDetailOut>(`${address}/${motion.id}`, { method: 'PATCH', body: JSON.stringify(trimmed(changes)), opened });
      announce('No changes to save');
      return NOT_SENT;
    },
    done: (updated) => {
      announce(motion ? `Saved ${name}` : 'Motion added');
      onSaved?.(updated);
      onClose?.();
    },
  });
  const values = useWatch({ control: form.control }) as typeof BLANK;

  const remove = async () => {
    const restore = holdFocus();
    setDeleting(true);
    setDeleteError(null);
    try {
      const updated = await api<AgendaDetailOut>(`${address}/${motion?.id}`, { method: 'DELETE' });
      announce(`Deleted ${name}`);
      onSaved?.(updated);
      restore();
    } catch (err) {
      setDeleteError(err);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="box-pad surface gap-below" role="group" aria-label={name}>
      <Form of={form}>
        <Field label="Motion" required>
          <input autoFocus={!motion} placeholder="e.g. Publish a summary of the ordinance" {...form.register('motion')} />
        </Field>
        <div className="row gap-below">
          <Field label="Motion By" className="field-sm">
            <input {...form.register('minutes_motion_by')} />
          </Field>
          <Field label="Seconded By" className="field-sm">
            <input {...form.register('minutes_second_by')} />
          </Field>
          <Field label="Action Taken" className="field-sm">
            <input list="minutes-action-datalist" {...form.register('minutes_action')} />
          </Field>
          <Field label="Vote Tally" className="field-sm">
            <input placeholder="e.g. 5-0" {...form.register('minutes_vote')} />
          </Field>
          <VoteNeededField {...form.register('minutes_vote_needed')} />
        </div>
        <RollCallVotes
          rollCall={rollCallRows(values.minutes_roll_call, members)}
          values={values}
          setValues={(patch) => {
            for (const [field, value] of Object.entries(patch)) form.set(field as keyof typeof BLANK, value as never);
          }}
          attendance={attendance}
          context={name}
          fillOutcome
        />
        <FormError error={deleteError} />
        <div className="actions">
          <BusyButton type="submit" className="btn sm primary" aria-label={`Save Motion: ${name}`} busy={form.busy}>Save Motion</BusyButton>
          {motion
            ? <BusyButton type="button" className="btn sm danger" aria-label={`Delete Motion: ${name}`} busy={deleting} onClick={() => void remove()}>Delete Motion</BusyButton>
            : <button type="button" className="btn sm" onClick={onClose}>Cancel</button>}
        </div>
      </Form>
    </div>
  );
}

interface FurtherMotionsProps {
  agendaId: number;
  item: AgendaItem;
  members: string[];
  attendance?: string;
  onSaved?: UpdateAgenda;
}

/** The motions on an item after its first, each with its own mover, second and vote. */
export default function FurtherMotions({ agendaId, item, members, attendance, onSaved }: FurtherMotionsProps) {
  const [adding, setAdding] = useState(false);
  const motions = item.motions ?? [];
  const shared = { address: `/api/agendas/${agendaId}/items/${item.id}/motions`, members, attendance, onSaved };
  // The item's own motion is the first.
  const name = (index: number) => `motion ${index + 2} on item ${item.position}`;
  const close = () => {
    const restore = holdFocus();
    setAdding(false);
    restore();
  };
  return (
    <div className="gap-above">
      {motions.length > 0 && <h4 className="plain-heading small-text gap-below-sm">Further Motions</h4>}
      {motions.map((motion, index) => <MotionForm key={motion.id} {...shared} name={name(index)} motion={motion} />)}
      {adding
        ? <MotionForm {...shared} name={`new ${name(motions.length)}`} onClose={close} />
        : <button type="button" className="btn sm" aria-label={`+ Another Motion: item ${item.position}`} onClick={() => setAdding(true)}>+ Another Motion</button>}
    </div>
  );
}
