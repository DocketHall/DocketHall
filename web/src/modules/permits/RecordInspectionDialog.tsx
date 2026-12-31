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

import { useState, type ChangeEvent, type FormEvent } from 'react';
import Field from '../../core/Field.jsx';
import RequiredMark from '../../core/RequiredMark.jsx';
import ModalHeader from '../../core/ModalHeader.jsx';
import { api, todayIso } from '../../core/api.js';
import { validationError } from '../../core/http.js';
import ModalDialog from '../../core/ModalDialog.jsx';
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import FormError from '../../core/FormError.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import type { ComplianceProgram } from './types.js';
import WordOptions from '../../core/WordOptions.jsx';
import type { ComplianceProgramOut } from '../../core/apiTypes/index.js';

const RESULT_EFFECTS: Record<string, string> = {
  passed: 'Moves the next due date forward by one cycle and issues a compliance certificate.',
  conditional: 'Sets a follow-up inspection 30 days out. No new certificate is issued.',
  failed: 'Marks the program non-compliant and sets a re-inspection 30 days out. The local agent is emailed your notes.',
};

interface RecordInspectionDialogProps {
  program: Pick<ComplianceProgram, 'id' | 'program_type' | 'property_address' | 'inspector'>;
  onClose: () => void;
  /** `answer` says of a failed inspection whether the agent got an email. */
  onSaved: (result: string, answer: { told?: string } | null) => unknown;
}

export default function RecordInspectionDialog({ program, onClose, onSaved }: RecordInspectionDialogProps) {
  const [form, setForm] = useState({ result: '', inspected_date: todayIso(), inspector: program.inspector || '', notes: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const set = (key: string) => (e: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => {
    const { value } = e.target;
    setForm((f) => ({ ...f, [key]: value }));
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (form.result === 'failed' && !form.notes.trim()) {
      setError(validationError([{ loc: ['body', 'notes'], msg: 'Write in the notes what must be corrected.' }]));
      return;
    }
    setBusy(true);
    setError(null);
    let saved;
    try {
      saved = await api<ComplianceProgramOut>(`/api/permits/compliance-programs/${program.id}/record-inspection`, {
        method: 'POST',
        body: JSON.stringify(form),
      });
    } catch (err) {
      setError(err);
      setBusy(false);
      return;
    }
    await onSaved(form.result, saved);
  };

  return (
    <ModalDialog
      onClose={onClose}
      busy={busy}
      ariaLabelledBy="record-inspection-title"
      className="modal-backdrop"
    >
      <form className="modal-card md" onSubmit={submit}>
        <ModalHeader id="record-inspection-title">Record Inspection</ModalHeader>
        <p className="muted flush-top">{program.program_type} — {program.property_address}</p>
        <div className="field gap-below">
          <label htmlFor="record-inspection-result">Result<RequiredMark /></label>
          <select id="record-inspection-result" name="result" required value={form.result} onChange={set('result')}>
            <option value="">Choose a result…</option>
            <WordOptions kind="compliance_result" only={['passed', 'conditional', 'failed']} />
          </select>
          {form.result && <small className="muted">{RESULT_EFFECTS[form.result]}</small>}
        </div>
        <div className="row gap-below">
          <Field label="Inspection Date" className="field-sm" required>
            <input id="record-inspection-date" name="inspected_date" type="date" max={todayIso()} value={form.inspected_date} onChange={set('inspected_date')} />
          </Field>
          <div className="field field-sm">
            <label htmlFor="record-inspection-inspector">Inspector</label>
            <input id="record-inspection-inspector" name="inspector" value={form.inspector} onChange={set('inspector')} />
          </div>
        </div>
        <div className="field gap-below">
          <label htmlFor="record-inspection-notes">Notes ({form.result === 'failed' ? 'required: what must be corrected' : 'replaces the program’s notes when filled in'})</label>
          <textarea id="record-inspection-notes" name="notes" rows={3} aria-required={form.result === 'failed' || undefined} value={form.notes} onChange={set('notes')} />
        </div>
        <FormError error={error} />
        <div className="actions actions-end">
          <CloseDialogButton />
          <BusyButton type="submit" className="btn primary" busy={busy}>{busy ? 'Saving…' : 'Save Result'}</BusyButton>
        </div>
      </form>
    </ModalDialog>
  );
}
