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
import Field from '../../../../core/Field.jsx';
import Tag from '../../../../core/Tag.jsx';
import EmptyState from '../../../../core/EmptyState.jsx';
import { api } from '../../../../core/api.js';
import { refresh } from '../../../../core/loaded.js';
import CreatePanel from '../../../../core/CreatePanel.jsx';
import BusyButton from '../../../../core/BusyButton.jsx';
import Form from '../../../../core/Form.jsx';
import RowActions from '../../../../core/RowActions.jsx';
import { EMPTY_CONTACT } from './constants.js';
import type { DirectoryContact } from '../../types.js';
import { useOpenRow, useRowForm } from '../../rowForm.js';
import { EMAIL_LENGTH } from '../../../../core/contactLimits.js';

export default function ContactsTab({ contacts, loadError }: { contacts: DirectoryContact[]; loadError: string }) {
  const { row, open, close, headingRef } = useOpenRow('contact', contacts);
  const form = useRowForm({
    path: '/api/directory/contacts', area: '/api/directory', blank: EMPTY_CONTACT, row, added: 'Contact added', updated: 'Contact updated', onClose: close,
  });
  return (
    <>
      <CreatePanel label="+ Add Person" editing={Boolean(row)} savedCount={contacts.length}>
        <div className="card">
          <h2 ref={headingRef} tabIndex={-1}>{row ? 'Edit Directory Entry' : 'Add Staff Member or Council Official'}</h2>
          <Form of={form}>
            <div className="row gap-below">
              <Field label="Name" className="field-md" required>
                <input id="dir-name" {...form.register('name')} />
              </Field>
              <div className="field field-md">
                <label htmlFor="dir-role">Title / Role</label>
                <input id="dir-role" placeholder="e.g. Mayor, City Clerk, Building Official" {...form.register('title_role')} />
              </div>
              <div className="field field-sm">
                <label htmlFor="dir-dept">Department</label>
                <input id="dir-dept" placeholder="e.g. City Council, Administration" {...form.register('department')} />
              </div>
            </div>
            <div className="row gap-below">
              <div className="field field-md">
                <label htmlFor="dir-email">Email</label>
                <input id="dir-email" type="email" maxLength={EMAIL_LENGTH} autoComplete="email" {...form.register('email')} />
              </div>
              <div className="field field-sm">
                <label htmlFor="dir-phone">Phone</label>
                <input id="dir-phone" {...form.register('phone')} />
              </div>
              <div className="field field-sm">
                <label htmlFor="dir-hours">Office Hours (optional)</label>
                <input id="dir-hours" placeholder="e.g. Mon–Thu 8am–4pm" {...form.register('office_hours')} />
              </div>
              <div className="field input-xs">
                <label htmlFor="dir-sort">Order</label>
                <input id="dir-sort" type="number" {...form.register('sort_order')} />
              </div>
            </div>
            <div className="field gap-below">
              <label htmlFor="dir-notes">Notes</label>
              <input id="dir-notes" maxLength={2000} {...form.register('notes')} />
            </div>
            <div className="cluster-section">
              <label className="check-option">
                <input type="checkbox" className="keep-size" {...form.register('is_elected')} />
                <span>Elected Official (City Council / Mayor)</span>
              </label>
              <label className="check-option">
                <input type="checkbox" className="keep-size" {...form.register('is_public')} />
                <span>Visible on Public Portal</span>
              </label>
            </div>
            <div className="actions">
              <BusyButton type="submit" className="btn primary" busy={form.busy}>
                {form.busy ? 'Saving…' : (row ? 'Save Contact' : 'Add Contact')}
              </BusyButton>
              {row && (
                <button type="button" className="btn" onClick={close}>
                  Cancel
                </button>
              )}
            </div>
          </Form>
        </div>
      </CreatePanel>

      <div className="card">
        <h2>Directory Entries ({contacts.length})</h2>
        {loadError && contacts.length === 0 ? null : contacts.length === 0 ? (
          <EmptyState>No directory entries yet.</EmptyState>
        ) : (
          <div role="region" aria-label="Directory Entries" tabIndex={0} className="scroll-x">
          <DataTable aria-label="Directory Entries">
            <thead>
              <tr><th scope="col">Name &amp; Role</th><th scope="col">Department</th><th scope="col">Contact</th><th scope="col">Visibility</th><th scope="col" className="input-sm">Actions</th></tr>
            </thead>
            <tbody>
              {contacts.map((c) => (
                <tr key={c.id}>
                  <td>
                    <strong>{c.name}</strong>
                    {c.is_elected && <Tag className="gap-left">Council / Elected</Tag>}
                    {c.title_role && <div className="muted small-text">{c.title_role}</div>}
                  </td>
                  <td>{c.department || '—'}</td>
                  <td className="small-text">
                    {c.email && <div>{c.email}</div>}
                    {c.phone && <div>{c.phone}</div>}
                  </td>
                  <td><Tag tone={c.is_public ? 'ok' : 'danger'}>{c.is_public ? 'Public' : 'Hidden'}</Tag></td>
                  <td>
                    <RowActions label={`More actions for contact ${c.name}`}>
                      <button type="button" className="btn sm" aria-label={`Edit contact ${c.name}`} onClick={() => open(c)}>Edit</button>
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Delete contact ${c.name}`}
                        onClick={async () => {
                          await api(`/api/directory/contacts/${c.id}`, { method: 'DELETE' });
                          await refresh('/api/directory');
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
        )}
      </div>
    </>
  );
}
