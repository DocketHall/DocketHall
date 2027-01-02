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

import { useState } from 'react';
import { useWatch } from 'react-hook-form';
import { api, formatDateOnly } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import StatusBadge from '../../../core/StatusBadge.jsx';
import { useToast } from '../../../core/toast.jsx';
import WordOptions from '../../../core/WordOptions.jsx';
import { inWords } from '../../../core/words.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';
import type { PermitCondition, PermitDetail } from '../detailTypes.js';

interface Card { permit: PermitDetail; onUpdated: (permit: PermitDetail) => void }
type Values = Pick<PermitCondition, 'kind' | 'description' | 'hold_step' | 'met_on' | 'document_number'>;

const BLANK: Values = { kind: 'condition', description: '', hold_step: 'issued', met_on: '', document_number: '' };
const formOf = ({ kind, description, hold_step, met_on, document_number }: PermitCondition): Values => (
  { kind, description, hold_step, met_on, document_number }
);

/** Adds a condition, or changes one. What kind it is stays as it was added. */
function ConditionForm({ permit, condition, onUpdated, onClose }: Card & { condition?: PermitCondition; onClose?: () => void }) {
  const showToast = useToast();
  const url = `/api/permits/${permit.id}/conditions`;
  const form = useAppForm({
    values: condition ? formOf(condition) : BLANK,
    record: condition?.id ?? permit.id,
    blankAfter: !condition,
    send: (values, { changes, opened }) => (condition
      ? api<PermitDetailOut>(`${url}/${condition.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened })
      : api<PermitDetailOut>(url, { method: 'POST', body: JSON.stringify(values) })),
    done: (updated) => {
      onUpdated(updated);
      showToast(condition ? 'Condition saved' : 'Condition added', 'ok');
      onClose?.();
    },
  });
  const recording = useWatch({ control: form.control, name: 'kind' }) === 'recording';
  const id = (field: string) => `condition-${condition?.id ?? 'new'}-${field}`;
  const fields = Object.fromEntries(Object.keys(BLANK).map((field) => [field, id(field)]));
  return (
    <Form of={form} fields={fields} className="form-stack" aria-label={condition ? 'Edit this condition' : 'Add a condition'}>
      {!condition && (
        <Field label="Kind">
          <select id={id('kind')} {...form.register('kind')}><WordOptions kind="condition_kind" /></select>
        </Field>
      )}
      <Field label={recording ? 'Document' : 'Condition'} required>
        <textarea id={id('description')} rows={2} maxLength={2000} {...form.register('description')} />
      </Field>
      <div className="row">
        <Field label="Needed">
          <select id={id('hold_step')} {...form.register('hold_step')}><WordOptions kind="hold_step" /></select>
        </Field>
        <Field label={recording ? 'Recorded On' : 'Met On'}>
          <input id={id('met_on')} type="date" {...form.register('met_on')} />
        </Field>
        {recording && (
          <Field label="Document Number">
            <input id={id('document_number')} maxLength={200} {...form.register('document_number')} />
          </Field>
        )}
      </div>
      <div className="actions">
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>{condition ? 'Save Condition' : 'Add Condition'}</BusyButton>
        {onClose && <button type="button" className="btn sm" onClick={onClose}>Cancel</button>}
      </div>
    </Form>
  );
}

function ConditionActions({ permit, condition, number, onEdit, onUpdated }: Card & { condition: PermitCondition; number: number; onEdit: () => void }) {
  const showToast = useToast();
  const [busy, setBusy] = useState(false);
  const remove = async () => {
    setBusy(true);
    try {
      onUpdated(await api<PermitDetailOut>(`/api/permits/${permit.id}/conditions/${condition.id}`, { method: 'DELETE' }));
    } catch (err) {
      showToast((err as Error).message, 'error');
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="actions">
      <button type="button" className="btn sm" aria-label={`Edit condition ${number}`} onClick={onEdit}>Edit</button>
      <BusyButton type="button" className="btn sm danger" aria-label={`Remove condition ${number}`} busy={busy} onClick={remove}>Remove</BusyButton>
    </div>
  );
}

/** What the permit was approved on condition of, and the documents to record with the county. */
export default function PermitConditions({ permit, isManager, onUpdated }: Card & { isManager?: boolean }) {
  const [editing, setEditing] = useState<number | null>(null);
  const conditions = permit.conditions || [];
  return (
    <div className="card">
      <h2>Conditions and Recorded Documents</h2>
      {!conditions.length ? <EmptyState>This permit has no conditions.</EmptyState> : (
        <div role="region" tabIndex={0} aria-label="Conditions" className="table-scroll">
          <DataTable aria-label="Conditions">
            <thead>
              <tr>
                <th scope="col">No.</th><th scope="col">Condition</th><th scope="col">Needed</th><th scope="col">Status</th>
                {isManager && <th scope="col">Actions</th>}
              </tr>
            </thead>
            <tbody>
              {conditions.map((condition, index) => (editing === condition.id ? (
                <tr key={condition.id}>
                  <td colSpan={5}><ConditionForm permit={permit} condition={condition} onUpdated={onUpdated} onClose={() => setEditing(null)} /></td>
                </tr>
              ) : (
                <tr key={condition.id}>
                  <td>{index + 1}</td>
                  <td>
                    {condition.kind === 'recording' && <div className="muted">{inWords('condition_kind', 'recording')}</div>}
                    <span className="keep-lines">{condition.description}</span>
                  </td>
                  <td>{inWords('hold_step', condition.hold_step)}</td>
                  <td>
                    <StatusBadge kind="condition_state" status={condition.state} label={condition.kind === 'recording' && condition.met_on ? 'Recorded' : undefined} />
                    {condition.met_on && <div>{formatDateOnly(condition.met_on)}</div>}
                    {condition.document_number && <div>Document {condition.document_number}</div>}
                  </td>
                  {isManager && (
                    <td><ConditionActions permit={permit} condition={condition} number={index + 1} onEdit={() => setEditing(condition.id)} onUpdated={onUpdated} /></td>
                  )}
                </tr>
              )))}
            </tbody>
          </DataTable>
        </div>
      )}
      {isManager && <ConditionForm permit={permit} onUpdated={onUpdated} />}
    </div>
  );
}
