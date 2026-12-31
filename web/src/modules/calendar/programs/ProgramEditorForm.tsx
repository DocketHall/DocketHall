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
import FormError from '../../../core/FormError.jsx';
import ProgramBasicFields from './ProgramBasicFields.jsx';
import ProgramEnrollmentFields from './ProgramEnrollmentFields.jsx';
import type { Dispatch, FormEvent, Ref, SetStateAction } from 'react';
import type { ProgramDraft } from './programForm.js';

export default function ProgramEditorForm({
  headingRef: formHeadingRef, editingId, form, setForm, categories, saving, saveErr, saveProgram, closeEditor,
}: {
  headingRef: Ref<HTMLHeadingElement>;
  editingId: number | null;
  form: ProgramDraft;
  setForm: Dispatch<SetStateAction<ProgramDraft>>;
  categories: string[];
  saving: boolean;
  saveErr: unknown;
  saveProgram: (e: FormEvent) => void;
  closeEditor: () => void;
}) {
  return (
    <div className="card">
      <h2 ref={formHeadingRef} tabIndex={-1}>{editingId ? 'Edit Program / Activity' : 'Create Program / Activity'}</h2>
      <form onSubmit={saveProgram} className="stack">
        <div className="card-grid">
          <ProgramBasicFields form={form} setForm={setForm} categories={categories} />
          <ProgramEnrollmentFields form={form} setForm={setForm} />
        </div>
        <div>
          <label htmlFor="programsmanagetab-description" className="muted hint-label">Description</label>
          <textarea id="programsmanagetab-description" rows={2} value={form.description} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, description: value })); }} placeholder="Details, equipment needed, etc." />
        </div>
        <label className="check-label">
          <input type="checkbox" checked={!!form.is_public} onChange={(e) => { const { checked } = e.target; setForm((f) => ({ ...f, is_public: checked })); }} />
          Visible on the recreation portal
        </label>
        <FormError error={saveErr} fields={{ title: 'programsmanagetab-program-title', category: 'programsmanagetab-category', age_group: 'programsmanagetab-age-group', location: 'programsmanagetab-location', instructor: 'programsmanagetab-instructor', schedule_summary: 'programsmanagetab-schedule-summary', start_date: 'programsmanagetab-start-date', end_date: 'programsmanagetab-end-date', registration_deadline: 'programsmanagetab-registration-deadline', capacity: 'programsmanagetab-capacity', fee_amount: 'programsmanagetab-fee-amount', fee_note: 'programsmanagetab-fee-note', status: 'programsmanagetab-status', description: 'programsmanagetab-description' }} />
        <div className="actions">
          <BusyButton type="submit" className="btn sm primary" busy={saving}>
            {saving ? 'Saving…' : (editingId ? 'Save Changes' : 'Create Program')}
          </BusyButton>
          {editingId && (
            <button type="button" className="btn sm" onClick={closeEditor}>
              Cancel
            </button>
          )}
        </div>
      </form>
    </div>

  );
}
