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

import { confirmAction } from '../../../../core/ConfirmDialog.jsx';
import DataTable from '../../../../core/DataTable.jsx';
import { api } from '../../../../core/api.js';
import { scrollBehavior } from '../../../../core/a11y.js';
import { pushAppUrl } from '../../../../core/useUrlTab.js';
import RowActions from '../../../../core/RowActions.jsx';
import type { RefObject } from 'react';
import type { CityForm } from '../../types.js';
import type { FormsVm, LoadSubmissions } from './useFormsEditor.js';

function statusOf(frm: CityForm) {
  if (!frm.is_public) return 'Hidden';
  return frm.is_closed ? 'Closed' : 'Public';
}

interface FormsListProps {
  vm: FormsVm;
  openedRef: RefObject<string>;
  loadSubmissions: LoadSubmissions;
}

export default function FormsList({ vm, openedRef, loadSubmissions }: FormsListProps) {
  const { forms, formsError, loadForms, populateEditDraft, setTab, selectedForm, setSelectedForm } = vm;
  return (
    <div className="card">
      <h2>Configured Forms &amp; Polls ({forms.length})</h2>
      {formsError && (
        <div role="alert" className="error-msg">
          Forms could not be loaded: {formsError}{' '}
          <button type="button" className="btn sm" onClick={loadForms}>Try Again</button>
        </div>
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
              <td><span className="badge neutral">{frm.form_kind === 'poll' ? 'Opinion Poll' : 'Form'}</span></td>
              <td>{frm.submission_count || 0}</td>
              <td><span className={`badge ${frm.is_public && !frm.is_closed ? 'active' : 'disabled'}`}>{statusOf(frm)}</span></td>
              <td>
                <RowActions label={`More actions for form ${frm.title}`}>
                  <button type="button" className="btn sm primary" aria-label={`Responses for ${frm.title}`} onClick={() => loadSubmissions(frm)}>Responses</button>
                  <button
                    type="button"
                    className="btn sm"
                    aria-label={`Edit form ${frm.title}`}
                    onClick={() => {
                      populateEditDraft(frm);
                      setTab('create', { skipUrl: true });
                      const target = `/app/forms-manage/${frm.id}`;
                      openedRef.current = String(frm.id);
                      if (location.pathname !== target) pushAppUrl(target);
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
                      if (!(await confirmAction(`Delete "${frm.title}" and all its submissions?`))) return;
                      await api(`/api/forms/${frm.id}`, { method: 'DELETE' });
                      if (selectedForm?.id === frm.id) setSelectedForm(null);
                      await loadForms();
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
