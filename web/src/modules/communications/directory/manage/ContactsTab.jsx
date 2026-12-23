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
import EmptyState from '../../../../core/EmptyState.jsx';
import { api } from '../../../../core/api.js';
import CreatePanel from '../../../../core/CreatePanel.jsx';
import BusyButton from '../../../../core/BusyButton.jsx';
import FormError from '../../../../core/FormError.jsx';
import RowActions from '../../../../core/RowActions.jsx';
import { EMPTY_CONTACT } from './constants.js';

export default function ContactsTab({ vm }) {
  const { editContactId, contacts, contactHeadingRef, saveContact, contactError, contactForm, setContactForm, busy, setEditContactId, loadError, openContact, loadAll } = vm;
  return (
    <>
      <CreatePanel label="+ Add Person" editing={Boolean(editContactId)} savedCount={contacts.length}>
        <div className="card">
          <h2 ref={contactHeadingRef} tabIndex={-1}>{editContactId ? 'Edit Directory Entry' : 'Add Staff Member or Council Official'}</h2>
          <form onSubmit={saveContact}>
            <FormError error={contactError} fields={{ name: 'dir-name', title_role: 'dir-role', department: 'dir-dept', email: 'dir-email', phone: 'dir-phone', office_hours: 'dir-hours', sort_order: 'dir-sort', notes: 'dir-notes' }} />
            <div className="row" style={{ marginBottom: '.75rem' }}>
              <div className="field" style={{ flex: 1, minWidth: 180 }}>
                <label htmlFor="dir-name">Name (required)</label>
                <input id="dir-name" required value={contactForm.name} onChange={(e) => { const { value } = e.target; setContactForm((f) => ({ ...f, name: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 180 }}>
                <label htmlFor="dir-role">Title / Role</label>
                <input id="dir-role" placeholder="e.g. Mayor, City Clerk, Building Official" value={contactForm.title_role} onChange={(e) => { const { value } = e.target; setContactForm((f) => ({ ...f, title_role: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="dir-dept">Department</label>
                <input id="dir-dept" placeholder="e.g. City Council, Administration" value={contactForm.department} onChange={(e) => { const { value } = e.target; setContactForm((f) => ({ ...f, department: value })); }} />
              </div>
            </div>
            <div className="row" style={{ marginBottom: '.75rem' }}>
              <div className="field" style={{ flex: 1, minWidth: 180 }}>
                <label htmlFor="dir-email">Email</label>
                <input id="dir-email" type="email" autoComplete="email" value={contactForm.email} onChange={(e) => { const { value } = e.target; setContactForm((f) => ({ ...f, email: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 150 }}>
                <label htmlFor="dir-phone">Phone</label>
                <input id="dir-phone" value={contactForm.phone} onChange={(e) => { const { value } = e.target; setContactForm((f) => ({ ...f, phone: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="dir-hours">Office Hours (optional)</label>
                <input id="dir-hours" placeholder="e.g. Mon–Thu 8am–4pm" value={contactForm.office_hours} onChange={(e) => { const { value } = e.target; setContactForm((f) => ({ ...f, office_hours: value })); }} />
              </div>
              <div className="field" style={{ width: 90 }}>
                <label htmlFor="dir-sort">Order</label>
                <input id="dir-sort" type="number" value={contactForm.sort_order} onChange={(e) => { const { value } = e.target; setContactForm((f) => ({ ...f, sort_order: value })); }} />
              </div>
            </div>
            <div className="field" style={{ marginBottom: '.75rem' }}>
              <label htmlFor="dir-notes">Notes</label>
              <input id="dir-notes" maxLength={2000} value={contactForm.notes} onChange={(e) => { const { value } = e.target; setContactForm((f) => ({ ...f, notes: value })); }} />
            </div>
            <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={contactForm.is_elected} onChange={(e) => { const { checked } = e.target; setContactForm((f) => ({ ...f, is_elected: checked })); }} />
                <span>Elected Official (City Council / Mayor)</span>
              </label>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={contactForm.is_public} onChange={(e) => { const { checked } = e.target; setContactForm((f) => ({ ...f, is_public: checked })); }} />
                <span>Visible on Public Portal</span>
              </label>
            </div>
            <div className="actions">
              <BusyButton type="submit" className="btn primary" busy={busy}>
                {busy ? 'Saving…' : (editContactId ? 'Save Contact' : 'Add Contact')}
              </BusyButton>
              {editContactId && (
                <button type="button" className="btn" onClick={() => { setEditContactId(null); setContactForm({ ...EMPTY_CONTACT }); }}>
                  Cancel
                </button>
              )}
            </div>
          </form>
        </div>
      </CreatePanel>

      <div className="card">
        <h2>Directory Entries ({contacts.length})</h2>
        {loadError && contacts.length === 0 ? null : contacts.length === 0 ? (
          <EmptyState>No directory entries yet.</EmptyState>
        ) : (
          <div role="region" aria-label="Directory Entries" tabIndex={0} style={{ overflowX: 'auto' }}>
          <DataTable aria-label="Directory Entries">
            <thead>
              <tr><th scope="col">Name &amp; Role</th><th scope="col">Department</th><th scope="col">Contact</th><th scope="col">Visibility</th><th scope="col" style={{ width: 150 }}>Actions</th></tr>
            </thead>
            <tbody>
              {contacts.map((c) => (
                <tr key={c.id}>
                  <td>
                    <strong>{c.name}</strong>
                    {c.is_elected && <span className="badge neutral" style={{ marginLeft: '.4rem' }}>Council / Elected</span>}
                    {c.title_role && <div className="muted" style={{ fontSize: '.82rem' }}>{c.title_role}</div>}
                  </td>
                  <td>{c.department || '—'}</td>
                  <td style={{ fontSize: '.84rem' }}>
                    {c.email && <div>{c.email}</div>}
                    {c.phone && <div>{c.phone}</div>}
                  </td>
                  <td><span className={`badge ${c.is_public ? 'active' : 'disabled'}`}>{c.is_public ? 'Public' : 'Hidden'}</span></td>
                  <td>
                    <RowActions label={`More actions for contact ${c.name}`}>
                      <button type="button" className="btn sm" aria-label={`Edit contact ${c.name}`} onClick={() => openContact(c)}>Edit</button>
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Delete contact ${c.name}`}
                        onClick={async () => {
                          if (!(await confirmAction(`Delete "${c.name}"?`))) return;
                          await api(`/api/directory/contacts/${c.id}`, { method: 'DELETE' });
                          await loadAll();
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
