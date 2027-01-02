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
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import CloseDialogButton from '../../../core/CloseDialogButton.jsx';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import ModalDialog from '../../../core/ModalDialog.jsx';
import ModalHeader from '../../../core/ModalHeader.jsx';
import { useToast } from '../../../core/toast.jsx';
import NextNumberButton from '../NextNumberButton.jsx';
import type { OrdinanceOut } from '../../../core/apiTypes/index.js';

const BLANK = {
  number: '', title: '', code_section: '', summary: '', first_reading_on: '', hearing_on: '', hearing_notice_on: '', hearing_proof_on: '',
  adopted_on: '', publish_as: 'full' as OrdinanceOut['publish_as'], summary_approved_on: '', published_on: '', publication_proof_on: '',
  code_updated_on: '', effective_on: '', outcome: '' as OrdinanceOut['outcome'], notes: '',
};

const DAYS = [
  ['first_reading_on', 'First Reading'],
  ['hearing_on', 'Public Hearing'],
  ['hearing_notice_on', 'Hearing Notice Published'],
  ['hearing_proof_on', 'Proof of Hearing Notice Received'],
  ['adopted_on', 'Adopted'],
  ['summary_approved_on', 'Summary Publication Approved'],
  ['published_on', 'Published'],
  ['publication_proof_on', 'Proof of Publication Received'],
  ['effective_on', 'Takes Effect'],
  ['code_updated_on', 'City Code Updated'],
] as const;

interface OrdinanceDialogProps {
  /** As it was when the dialog opened, or null for a new one. */
  ordinance: OrdinanceOut | null;
  onClose: () => void;
  onSaved: () => void;
}

export default function OrdinanceDialog({ ordinance, onClose, onSaved }: OrdinanceDialogProps) {
  const showToast = useToast();
  const form = useAppForm({
    values: ordinance ? Object.fromEntries(Object.keys(BLANK).map((key) => [key, ordinance[key as keyof typeof BLANK]])) as typeof BLANK : BLANK,
    record: ordinance?.id ?? 'new',
    send: (values, { changes, opened }) => (ordinance
      ? api<OrdinanceOut>(`/api/agendas/ordinances/${ordinance.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened })
      : api<OrdinanceOut>('/api/agendas/ordinances', { method: 'POST', body: JSON.stringify(values) })),
    done: () => {
      showToast(ordinance ? 'Ordinance saved' : 'Ordinance added', 'ok');
      onSaved();
    },
  });
  return (
    <ModalDialog ariaLabelledBy="ordinance-dialog-title" onClose={onClose} busy={form.busy} className="modal-backdrop">
      <div className="modal-card lg">
        <ModalHeader id="ordinance-dialog-title">{ordinance ? `Edit Ordinance ${ordinance.number}` : 'Add Ordinance'}</ModalHeader>
        <Form of={form} className="form-stack">
          <Field label="Ordinance Number" required hint="Type it as on the agenda item. Meetings with the same number are then listed here.">
            <input {...form.register('number')} />
          </Field>
          {!ordinance && <div><NextNumberButton kind="ordinance" onNumber={(number) => form.set('number', number)} onError={form.setError} /></div>}
          <Field label="Title" required>
            <input maxLength={900} placeholder="An ordinance amending…" {...form.register('title')} />
          </Field>
          <Field label="City Code Section" hint="Leave it empty if the ordinance does not change the city code.">
            <input placeholder="e.g. Section 302.055" {...form.register('code_section')} />
          </Field>
          <div className="card-grid">
            {DAYS.map(([name, label]) => (
              <Field label={label} key={name}>
                <input type="date" {...form.register(name)} />
              </Field>
            ))}
          </div>
          <Field label="What the Newspaper Prints">
            <select {...form.register('publish_as')}>
              <option value="full">The full text</option>
              <option value="summary">A summary</option>
            </select>
          </Field>
          <Field label="Summary" hint="One or two plain sentences. The notices use them.">
            <textarea rows={3} {...form.register('summary')} />
          </Field>
          <Field label="Outcome">
            <select {...form.register('outcome')}>
              <option value="">Under way or adopted</option>
              <option value="withdrawn">Withdrawn</option>
              <option value="not_adopted">Not adopted</option>
            </select>
          </Field>
          <Field label="Notes">
            <textarea rows={3} {...form.register('notes')} />
          </Field>
          <div className="actions actions-end">
            <CloseDialogButton />
            <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Saving…' : 'Save Ordinance'}</BusyButton>
          </div>
        </Form>
      </div>
    </ModalDialog>
  );
}
