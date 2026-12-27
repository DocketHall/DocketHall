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

import BusyButton from '../../../../core/BusyButton.jsx';
import Field from '../../../../core/Field.jsx';
import FormError from '../../../../core/FormError.jsx';
import FieldList from './FieldList.jsx';
import FieldBuilder from './FieldBuilder.jsx';
import type { FormsVm } from './useFormsEditor.js';

export default function FormEditor({ vm }: { vm: FormsVm }) {
  const { editHeadingRef, editingId, saveForm, saveError, formDraft, setFormDraft, startEditField, removeField, busy, cancelEditing } = vm;
  return (
    <div className="card">
      <h2 ref={editHeadingRef} tabIndex={-1}>{editingId ? 'Edit Form / Poll' : 'Create New Form or Opinion Poll'}</h2>
      <form onSubmit={saveForm}>
        <FormError error={saveError} fields={{ title: 'frm-title', label: 'frm-question', form_kind: 'frm-kind', closes_at: 'frm-closes', description: 'frm-desc', forward_emails: 'frm-forward' }} />
        <div className="row gap-below">
          <Field label="Title" className="field-main" required>
            <input id="frm-title" value={formDraft.title} onChange={(e) => { const { value } = e.target; setFormDraft((d) => ({ ...d, title: value })); }} />
          </Field>
          <div className="field field-sm">
            <label htmlFor="frm-kind">Type</label>
            <select id="frm-kind" value={formDraft.form_kind} onChange={(e) => { const { value } = e.target; setFormDraft((d) => ({ ...d, form_kind: value })); }}>
              <option value="form">Custom Form / Application</option>
              <option value="poll">Community Opinion Poll</option>
            </select>
          </div>
          <div className="field field-sm">
            <label htmlFor="frm-closes">Closes After Date</label>
            <input id="frm-closes" type="date" value={formDraft.closes_at || ''} onChange={(e) => { const { value } = e.target; setFormDraft((d) => ({ ...d, closes_at: value })); }} />
          </div>
        </div>

        <div className="field gap-below">
          <label htmlFor="frm-desc">Description / Instructions</label>
          <input id="frm-desc" value={formDraft.description} onChange={(e) => { const { value } = e.target; setFormDraft((d) => ({ ...d, description: value })); }} />
        </div>

        <div className="field gap-below">
          <label htmlFor="frm-forward">Forward Submissions To (optional, comma-separated email addresses)</label>
          <input
            id="frm-forward"
            placeholder="e.g. planner@city.gov, engineer@city.gov"
            value={formDraft.forward_emails || ''}
            onChange={(e) => { const { value } = e.target; setFormDraft((d) => ({ ...d, forward_emails: value })); }}
          />
        </div>

        <div className="cluster-section">
          <label className="check-option">
            <input type="checkbox" className="keep-size" checked={formDraft.is_public} onChange={(e) => { const { checked } = e.target; setFormDraft((d) => ({ ...d, is_public: checked })); }} />
            <span>Published on Public Portal</span>
          </label>
          <label className="check-option">
            <input type="checkbox" className="keep-size" checked={formDraft.allow_anonymous} onChange={(e) => { const { checked } = e.target; setFormDraft((d) => ({ ...d, allow_anonymous: checked })); }} />
            <span>{formDraft.form_kind === 'poll' ? 'Informal poll: anyone can vote without signing in, and may vote more than once' : 'Allow anonymous submissions'}</span>
          </label>
          {formDraft.form_kind === 'poll' && (
            <label className="check-option">
              <input type="checkbox" className="keep-size" checked={formDraft.show_poll_results} onChange={(e) => { const { checked } = e.target; setFormDraft((d) => ({ ...d, show_poll_results: checked })); }} />
              <span>Show live poll results to residents</span>
            </label>
          )}
        </div>

        <div className="surface box-pad gap-below">
          <strong className="small-text">Form Questions ({(formDraft.fields || []).length})</strong>
          <FieldList formDraft={formDraft} startEditField={startEditField} removeField={removeField} />

          <FieldBuilder vm={vm} />
        </div>

        <div className="actions">
          <BusyButton type="submit" className="btn primary" busy={busy}>
            {busy ? 'Saving…' : (editingId ? 'Save Form' : 'Create Form')}
          </BusyButton>
          <button type="button" className="btn" onClick={cancelEditing}>
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
