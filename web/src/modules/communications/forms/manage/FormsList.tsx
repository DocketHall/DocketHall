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

import DataTable from '../../../../core/DataTable.jsx';
import LoadError from '../../../../core/LoadError.jsx';
import Tag from '../../../../core/Tag.jsx';
import { api } from '../../../../core/api.js';
import { refresh } from '../../../../core/loaded.js';
import { scrollBehavior } from '../../../../core/a11y.js';
import RowActions from '../../../../core/RowActions.jsx';
import type { CityForm } from '../../types.js';
import type { FormsVm } from './useFormsEditor.js';

function statusOf(frm: CityForm) {
  if (!frm.is_public) return 'Hidden';
  return frm.is_closed ? 'Closed' : 'Public';
}

interface FormsListProps {
  vm: FormsVm;
}

export default function FormsList({ vm }: FormsListProps) {
  const { allForms, forms, setTab, selectedForm, openForm, showResponses } = vm;
  return (
    <div className="card">
      <h2>Configured Forms &amp; Polls ({forms.length})</h2>
      {allForms.error && (
        <LoadError what="Forms" message={allForms.error} onRetry={allForms.reload} />
      )}
      <div role="region" tabIndex={0} aria-label="Configured Forms & Polls" className="scroll-x">
      <DataTable aria-label="Configured Forms & Polls">
        <thead>
          <tr><th scope="col">Title</th><th scope="col">Type</th><th scope="col">Submissions</th><th scope="col">Status</th><th scope="col" className="col-actions">Actions</th></tr>
        </thead>
        <tbody>
          {forms.map((frm) => (
            <tr key={frm.id}>
              <td>
                <strong>{frm.title}</strong>
                {frm.description && <div className="muted small-text">{frm.description}</div>}
              </td>
              <td><Tag>{frm.form_kind === 'poll' ? 'Opinion Poll' : 'Form'}</Tag></td>
              <td>{frm.submission_count || 0}</td>
              <td><Tag tone={frm.is_public && !frm.is_closed ? 'ok' : 'danger'}>{statusOf(frm)}</Tag></td>
              <td>
                <RowActions label={`More actions for form ${frm.title}`}>
                  <button type="button" className="btn sm primary" aria-label={`Responses for ${frm.title}`} onClick={() => showResponses(frm)}>Responses</button>
                  <button
                    type="button"
                    className="btn sm"
                    aria-label={`Edit form ${frm.title}`}
                    onClick={() => {
                      openForm(frm.id);
                      window.scrollTo({ top: 0, behavior: scrollBehavior() });
                    }}
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    className="btn sm danger"
                    aria-label={`Delete form ${frm.title}`}
                    onClick={async () => {
                      await api(`/api/forms/${frm.id}`, { method: 'DELETE' });
                      if (selectedForm?.id === frm.id) setTab('list', { saved: true });
                      await refresh('/api/forms');
                    }}
                  >
                    Delete
                  </button>
                </RowActions>
              </td>
            </tr>
          ))}
        </tbody>
      </DataTable>
      </div>
    </div>
  );
}
