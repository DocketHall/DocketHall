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

import React, { useCallback, useEffect, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { handleTabListKeyDown } from '../../core/a11y.js';
import { api } from '../../core/api.js';
import { safeHttpUrl } from '../../core/safeUrl.js';
import { useToast } from '../../core/toast.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';

const DIRECTORY_TABS = ['contacts', 'resources', 'boards', 'locations', 'faqs'];

const EMPTY_CONTACT = {
  name: '',
  title_role: '',
  department: '',
  email: '',
  phone: '',
  office_hours: '',
  notes: '',
  is_elected: false,
  sort_order: 0,
  is_public: true,
};

const EMPTY_FAQ = {
  question: '',
  answer: '',
  category: 'General',
  sort_order: 0,
  is_public: true,
};

const EMPTY_RESOURCE = {
  name: '',
  category: 'Local Business',
  description: '',
  address: '',
  phone: '',
  email: '',
  website_url: '',
  hours: '',
  is_featured: false,
  sort_order: 0,
  is_public: true,
};

const RESOURCE_CATEGORIES = [
  'Local Business',
  'Nonprofit & Civic',
  'Utilities & Emergency',
  'Healthcare & Senior Services',
  'Schools & Youth',
  'Parks & Recreation',
  'Dining & Hospitality',
  'Other',
];

const EMPTY_BOARD = {
  board_name: 'Planning Commission',
  seat_name: '',
  member_name: '',
  email: '',
  term_start: '',
  term_end: '',
  is_vacant: false,
  is_public: true,
  sort_order: 0,
  notes: '',
};

const EMPTY_LOCATION = {
  name: '',
  category: 'Park & Trail',
  description: '',
  address: '',
  hours: '',
  phone: '',
  email: '',
  website_url: '',
  amenities: '',
  ada_accessible: true,
  sort_order: 0,
  is_public: true,
};

const LOCATION_CATEGORIES = [
  'Park & Trail',
  'City Facility',
  'Recreation',
  'Public Safety',
  'Library & Culture',
  'Utility & Drop-off',
  'Other',
];

export default function DirectoryManagePage({ initialTab = '' }) {
  const [tab, setTab] = useUrlTab('directory-manage', DIRECTORY_TABS, 'contacts', initialTab);
  const [contacts, setContacts] = useState([]);
  const [faqs, setFaqs] = useState([]);
  const [resources, setResources] = useState([]);
  const [boards, setBoards] = useState([]);
  const [locations, setLocations] = useState([]);

  const [contactForm, setContactForm] = useState({ ...EMPTY_CONTACT });
  const [editContactId, setEditContactId] = useState(null);

  const [faqForm, setFaqForm] = useState({ ...EMPTY_FAQ });
  const [editFaqId, setEditFaqId] = useState(null);

  const [resourceForm, setResourceForm] = useState({ ...EMPTY_RESOURCE });
  const [editResourceId, setEditResourceId] = useState(null);

  const [boardForm, setBoardForm] = useState({ ...EMPTY_BOARD });
  const [editBoardId, setEditBoardId] = useState(null);

  const [locForm, setLocForm] = useState({ ...EMPTY_LOCATION });
  const [editLocId, setEditLocId] = useState(null);

  const [busy, setBusy] = useState(false);
  const showToast = useToast();

  const loadAll = useCallback(async () => {
    const [cRows, fRows, rRows, bRows, lRows] = await Promise.all([
      api('/api/directory/contacts'),
      api('/api/directory/faqs'),
      api('/api/directory/resources'),
      api('/api/directory/boards'),
      api('/api/directory/locations'),
    ]);
    setContacts(Array.isArray(cRows) ? cRows : []);
    setFaqs(Array.isArray(fRows) ? fRows : []);
    setResources(Array.isArray(rRows) ? rRows : []);
    setBoards(Array.isArray(bRows) ? bRows : []);
    setLocations(Array.isArray(lRows) ? lRows : []);
  }, []);

  useEffect(() => {
    loadAll().catch((e) => showToast(e.message, 'error'));
  }, [loadAll, showToast]);

  useEffect(() => {
    const onAiAction = () => loadAll().catch(() => {});
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadAll]);

  const saveContact = async (e) => {
    e.preventDefault();
    if (!contactForm.name.trim()) return;
    setBusy(true);
    try {
      const payload = {
        ...contactForm,
        name: contactForm.name.trim(),
        title_role: contactForm.title_role.trim(),
        department: contactForm.department.trim(),
        email: contactForm.email.trim(),
        phone: contactForm.phone.trim(),
        office_hours: contactForm.office_hours.trim(),
        notes: contactForm.notes.trim(),
        sort_order: Number(contactForm.sort_order) || 0,
      };
      if (editContactId) {
        await api(`/api/directory/contacts/${editContactId}`, { method: 'PATCH', body: JSON.stringify(payload) });
        showToast('Contact updated', 'ok');
      } else {
        await api('/api/directory/contacts', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Contact added', 'ok');
      }
      setContactForm({ ...EMPTY_CONTACT });
      setEditContactId(null);
      await loadAll();
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const saveFaq = async (e) => {
    e.preventDefault();
    if (!faqForm.question.trim()) return;
    setBusy(true);
    try {
      const payload = {
        ...faqForm,
        question: faqForm.question.trim(),
        answer: faqForm.answer.trim(),
        category: faqForm.category.trim() || 'General',
        sort_order: Number(faqForm.sort_order) || 0,
      };
      if (editFaqId) {
        await api(`/api/directory/faqs/${editFaqId}`, { method: 'PATCH', body: JSON.stringify(payload) });
        showToast('FAQ updated', 'ok');
      } else {
        await api('/api/directory/faqs', { method: 'POST', body: JSON.stringify(payload) });
        showToast('FAQ added', 'ok');
      }
      setFaqForm({ ...EMPTY_FAQ });
      setEditFaqId(null);
      await loadAll();
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const saveResource = async (e) => {
    e.preventDefault();
    if (!resourceForm.name.trim()) return;
    setBusy(true);
    try {
      const payload = {
        ...resourceForm,
        name: resourceForm.name.trim(),
        category: resourceForm.category.trim() || 'Local Business',
        description: resourceForm.description.trim(),
        address: resourceForm.address.trim(),
        phone: resourceForm.phone.trim(),
        email: resourceForm.email.trim(),
        website_url: resourceForm.website_url.trim(),
        hours: resourceForm.hours.trim(),
        sort_order: Number(resourceForm.sort_order) || 0,
      };
      if (editResourceId) {
        await api(`/api/directory/resources/${editResourceId}`, { method: 'PATCH', body: JSON.stringify(payload) });
        showToast('Resource updated', 'ok');
      } else {
        await api('/api/directory/resources', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Resource added', 'ok');
      }
      setResourceForm({ ...EMPTY_RESOURCE });
      setEditResourceId(null);
      await loadAll();
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section id="section-directory-manage">
      <div className="between" style={{ marginBottom: '1rem' }}>
        <h1 style={{ margin: 0 }}>Directory, Local Resources &amp; FAQs</h1>
        <a href="/directory" target="_blank" rel="noreferrer" className="btn sm">View Public Directory<span className="sr-only"> (opens in new tab)</span></a>
      </div>

      <div className="tabs" role="tablist" aria-label="Directory management sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'contacts'} tabIndex={tab === 'contacts' ? 0 : -1} type="button" className={`btn sm${tab === 'contacts' ? ' active' : ''}`} onClick={() => setTab('contacts')}>
          Staff &amp; Council ({contacts.length})
        </button>
        <button role="tab" aria-selected={tab === 'resources'} tabIndex={tab === 'resources' ? 0 : -1} type="button" className={`btn sm${tab === 'resources' ? ' active' : ''}`} onClick={() => setTab('resources')}>
          Local Business &amp; Resources ({resources.length})
        </button>
        <button role="tab" aria-selected={tab === 'boards'} tabIndex={tab === 'boards' ? 0 : -1} type="button" className={`btn sm${tab === 'boards' ? ' active' : ''}`} onClick={() => setTab('boards')}>
          Boards &amp; Commissions ({boards.length})
        </button>
        <button role="tab" aria-selected={tab === 'locations'} tabIndex={tab === 'locations' ? 0 : -1} type="button" className={`btn sm${tab === 'locations' ? ' active' : ''}`} onClick={() => setTab('locations')}>
          Locations &amp; Parks ({locations.length})
        </button>
        <button role="tab" aria-selected={tab === 'faqs'} tabIndex={tab === 'faqs' ? 0 : -1} type="button" className={`btn sm${tab === 'faqs' ? ' active' : ''}`} onClick={() => setTab('faqs')}>
          Self-Service FAQs ({faqs.length})
        </button>
      </div>

      {tab === 'contacts' && (
        <>
          <div className="card">
            <h2>{editContactId ? 'Edit Directory Entry' : 'Add Staff Member or Council Official'}</h2>
            <form onSubmit={saveContact}>
              <div className="row" style={{ marginBottom: '.75rem' }}>
                <div className="field" style={{ flex: 1, minWidth: 180 }}>
                  <label htmlFor="dir-name">Name *</label>
                  <input id="dir-name" required value={contactForm.name} onChange={(e) => setContactForm((f) => ({ ...f, name: e.target.value }))} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 180 }}>
                  <label htmlFor="dir-role">Title / Role</label>
                  <input id="dir-role" placeholder="e.g. Mayor, City Clerk, Building Official" value={contactForm.title_role} onChange={(e) => setContactForm((f) => ({ ...f, title_role: e.target.value }))} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 160 }}>
                  <label htmlFor="dir-dept">Department</label>
                  <input id="dir-dept" placeholder="e.g. City Council, Administration" value={contactForm.department} onChange={(e) => setContactForm((f) => ({ ...f, department: e.target.value }))} />
                </div>
              </div>
              <div className="row" style={{ marginBottom: '.75rem' }}>
                <div className="field" style={{ flex: 1, minWidth: 180 }}>
                  <label htmlFor="dir-email">Email</label>
                  <input id="dir-email" type="email" autoComplete="email" value={contactForm.email} onChange={(e) => setContactForm((f) => ({ ...f, email: e.target.value }))} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 150 }}>
                  <label htmlFor="dir-phone">Phone</label>
                  <input id="dir-phone" value={contactForm.phone} onChange={(e) => setContactForm((f) => ({ ...f, phone: e.target.value }))} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 160 }}>
                  <label htmlFor="dir-hours">Office Hours (optional)</label>
                  <input id="dir-hours" placeholder="e.g. Mon–Thu 8am–4pm" value={contactForm.office_hours} onChange={(e) => setContactForm((f) => ({ ...f, office_hours: e.target.value }))} />
                </div>
                <div className="field" style={{ width: 90 }}>
                  <label htmlFor="dir-sort">Order</label>
                  <input id="dir-sort" type="number" value={contactForm.sort_order} onChange={(e) => setContactForm((f) => ({ ...f, sort_order: e.target.value }))} />
                </div>
              </div>
              <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                  <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={contactForm.is_elected} onChange={(e) => setContactForm((f) => ({ ...f, is_elected: e.target.checked }))} />
                  <span>Elected Official (City Council / Mayor)</span>
                </label>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                  <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={contactForm.is_public} onChange={(e) => setContactForm((f) => ({ ...f, is_public: e.target.checked }))} />
                  <span>Visible on Public Portal</span>
                </label>
              </div>
              <div className="actions">
                <button type="submit" className="btn primary" disabled={busy}>
                  {busy ? 'Saving…' : (editContactId ? 'Save Contact' : 'Add Contact')}
                </button>
                {editContactId && (
                  <button type="button" className="btn" onClick={() => { setEditContactId(null); setContactForm({ ...EMPTY_CONTACT }); }}>
                    Cancel
                  </button>
                )}
              </div>
            </form>
          </div>

          <div className="card">
            <h2>Directory Entries ({contacts.length})</h2>
            {contacts.length === 0 ? (
              <p className="muted">No directory entries yet.</p>
            ) : (
              <div role="region" aria-label="Directory Entries" tabIndex={0} style={{ overflowX: 'auto' }}>
              <table aria-label="Directory Entries">
                <thead>
                  <tr><th scope="col">Name &amp; Role</th><th scope="col">Department</th><th scope="col">Contact</th><th scope="col">Visibility</th><th scope="col" style={{ width: 150 }}>Actions</th></tr>
                </thead>
                <tbody>
                  {contacts.map((c) => (
                    <tr key={c.id}>
                      <td>
                        <strong>{c.name}</strong>
                        {c.is_elected && <span className="badge draft" style={{ marginLeft: '.4rem' }}>Council / Elected</span>}
                        {c.title_role && <div className="muted" style={{ fontSize: '.82rem' }}>{c.title_role}</div>}
                      </td>
                      <td>{c.department || '—'}</td>
                      <td style={{ fontSize: '.84rem' }}>
                        {c.email && <div>{c.email}</div>}
                        {c.phone && <div>{c.phone}</div>}
                      </td>
                      <td><span className={`badge ${c.is_public ? 'active' : 'disabled'}`}>{c.is_public ? 'Public' : 'Hidden'}</span></td>
                      <td>
                        <div className="actions">
                          <button type="button" className="btn sm" aria-label={`Edit contact ${c.name}`} onClick={() => { setEditContactId(c.id); setContactForm({ ...c }); }}>Edit</button>
                          <button
                            type="button"
                            className="btn sm danger"
                            aria-label={`Remove contact ${c.name}`}
                            onClick={async () => {
                              if (!(await confirmAction(`Remove "${c.name}"?`))) return;
                              await api(`/api/directory/contacts/${c.id}`, { method: 'DELETE' });
                              await loadAll();
                            }}
                          >
                            Remove
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            )}
          </div>
        </>
      )}

      {tab === 'resources' && (
        <>
          <div className="card">
            <h2>{editResourceId ? 'Edit Local Business / Community Resource' : 'Add Local Business or Community Resource'}</h2>
            <form onSubmit={saveResource}>
              <div className="row" style={{ marginBottom: '.75rem' }}>
                <div className="field" style={{ flex: 2, minWidth: 200 }}>
                  <label htmlFor="res-name">Business or Organization Name *</label>
                  <input id="res-name" required placeholder="e.g. Lakeview Hardware & Supply" value={resourceForm.name} onChange={(e) => setResourceForm((f) => ({ ...f, name: e.target.value }))} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 180 }}>
                  <label htmlFor="res-cat">Category</label>
                  <select id="res-cat" value={resourceForm.category} onChange={(e) => setResourceForm((f) => ({ ...f, category: e.target.value }))}>
                    {RESOURCE_CATEGORIES.map((cat) => (
                      <option key={cat} value={cat}>{cat}</option>
                    ))}
                  </select>
                </div>
                <div className="field" style={{ width: 90 }}>
                  <label htmlFor="res-sort">Order</label>
                  <input id="res-sort" type="number" value={resourceForm.sort_order} onChange={(e) => setResourceForm((f) => ({ ...f, sort_order: e.target.value }))} />
                </div>
              </div>
              <div className="field" style={{ marginBottom: '.75rem' }}>
                <label htmlFor="res-desc">Description</label>
                <textarea id="res-desc" rows={2} placeholder="Services offered, who they serve, or helpful notes..." value={resourceForm.description} onChange={(e) => setResourceForm((f) => ({ ...f, description: e.target.value }))} />
              </div>
              <div className="row" style={{ marginBottom: '.75rem' }}>
                <div className="field" style={{ flex: 1, minWidth: 180 }}>
                  <label htmlFor="res-addr">Street Address</label>
                  <input id="res-addr" placeholder="e.g. 214 Main Street" value={resourceForm.address} onChange={(e) => setResourceForm((f) => ({ ...f, address: e.target.value }))} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 150 }}>
                  <label htmlFor="res-phone">Phone</label>
                  <input id="res-phone" value={resourceForm.phone} onChange={(e) => setResourceForm((f) => ({ ...f, phone: e.target.value }))} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 170 }}>
                  <label htmlFor="res-email">Email</label>
                  <input id="res-email" type="email" autoComplete="email" value={resourceForm.email} onChange={(e) => setResourceForm((f) => ({ ...f, email: e.target.value }))} />
                </div>
              </div>
              <div className="row" style={{ marginBottom: '.75rem' }}>
                <div className="field" style={{ flex: 1, minWidth: 200 }}>
                  <label htmlFor="res-url">Website URL (https://...)</label>
                  <input id="res-url" placeholder="https://example.com" value={resourceForm.website_url} onChange={(e) => setResourceForm((f) => ({ ...f, website_url: e.target.value }))} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 180 }}>
                  <label htmlFor="res-hours">Hours</label>
                  <input id="res-hours" placeholder="e.g. Mon–Sat 8am–6pm" value={resourceForm.hours} onChange={(e) => setResourceForm((f) => ({ ...f, hours: e.target.value }))} />
                </div>
              </div>
              <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                  <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={resourceForm.is_featured} onChange={(e) => setResourceForm((f) => ({ ...f, is_featured: e.target.checked }))} />
                  <span>Featured on Public Portal</span>
                </label>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                  <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={resourceForm.is_public} onChange={(e) => setResourceForm((f) => ({ ...f, is_public: e.target.checked }))} />
                  <span>Visible on Public Portal</span>
                </label>
              </div>
              <div className="actions">
                <button type="submit" className="btn primary" disabled={busy}>
                  {busy ? 'Saving…' : (editResourceId ? 'Save Resource' : 'Add Resource')}
                </button>
                {editResourceId && (
                  <button type="button" className="btn" onClick={() => { setEditResourceId(null); setResourceForm({ ...EMPTY_RESOURCE }); }}>
                    Cancel
                  </button>
                )}
              </div>
            </form>
          </div>

          <div className="card">
            <h2>Local Businesses &amp; Community Resources ({resources.length})</h2>
            {resources.length === 0 ? (
              <p className="muted">No local businesses or community resources added yet.</p>
            ) : (
              <div role="region" aria-label="Local Businesses & Community Resources" tabIndex={0} style={{ overflowX: 'auto' }}>
              <table aria-label="Local Businesses & Community Resources">
                <thead>
                  <tr><th scope="col">Name &amp; Details</th><th scope="col">Category</th><th scope="col">Contact</th><th scope="col">Visibility</th><th scope="col" style={{ width: 150 }}>Actions</th></tr>
                </thead>
                <tbody>
                  {resources.map((r) => (
                    <tr key={r.id}>
                      <td>
                        <strong>{r.name}</strong>
                        {r.is_featured && <span className="badge draft" style={{ marginLeft: '.4rem' }}>Featured</span>}
                        {r.description && <div className="muted" style={{ fontSize: '.82rem' }}>{r.description}</div>}
                        {r.address && <div className="muted" style={{ fontSize: '.8rem' }}>{r.address}</div>}
                      </td>
                      <td><span className="badge draft">{r.category}</span></td>
                      <td style={{ fontSize: '.84rem' }}>
                        {r.phone && <div>{r.phone}</div>}
                        {r.email && <div>{r.email}</div>}
                        {safeHttpUrl(r.website_url) && <div><a href={safeHttpUrl(r.website_url)} target="_blank" rel="noreferrer">Website<span className="sr-only"> (opens in new tab)</span></a></div>}
                      </td>
                      <td><span className={`badge ${r.is_public ? 'active' : 'disabled'}`}>{r.is_public ? 'Public' : 'Hidden'}</span></td>
                      <td>
                        <div className="actions">
                          <button type="button" className="btn sm" aria-label={`Edit resource ${r.name}`} onClick={() => { setEditResourceId(r.id); setResourceForm({ ...r }); }}>Edit</button>
                          <button
                            type="button"
                            className="btn sm danger"
                            aria-label={`Remove resource ${r.name}`}
                            onClick={async () => {
                              if (!(await confirmAction(`Remove "${r.name}"?`))) return;
                              await api(`/api/directory/resources/${r.id}`, { method: 'DELETE' });
                              await loadAll();
                            }}
                          >
                            Remove
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            )}
          </div>
        </>
      )}

      {tab === 'boards' && (
        <>
          <div className="card">
            <h2>{editBoardId ? 'Edit Board / Commission Seat' : 'Add Board or Commission Member'}</h2>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                if (!boardForm.board_name.trim()) return;
                setBusy(true);
                try {
                  const payload = { ...boardForm, sort_order: Number(boardForm.sort_order) || 0 };
                  if (editBoardId) {
                    await api(`/api/directory/boards/${editBoardId}`, { method: 'PATCH', body: JSON.stringify(payload) });
                    showToast('Board seat updated', 'ok');
                  } else {
                    await api('/api/directory/boards', { method: 'POST', body: JSON.stringify(payload) });
                    showToast('Board seat added', 'ok');
                  }
                  setBoardForm({ ...EMPTY_BOARD });
                  setEditBoardId(null);
                  await loadAll();
                } catch (err) {
                  showToast(err.message, 'error');
                } finally {
                  setBusy(false);
                }
              }}
            >
              <div className="row" style={{ marginBottom: '.75rem' }}>
                <div className="field" style={{ flex: 1, minWidth: 180 }}>
                  <label htmlFor="directorymanagepage-board-commission">Board / Commission *</label>
                  <input id="directorymanagepage-board-commission" required placeholder="e.g. Planning Commission" value={boardForm.board_name} onChange={(e) => setBoardForm((f) => ({ ...f, board_name: e.target.value }))} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 160 }}>
                  <label htmlFor="directorymanagepage-seat-role">Seat / Role</label>
                  <input id="directorymanagepage-seat-role" placeholder="e.g. Chair — Seat 1" value={boardForm.seat_name} onChange={(e) => setBoardForm((f) => ({ ...f, seat_name: e.target.value }))} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 180 }}>
                  <label htmlFor="directorymanagepage-member-name">Member Name</label>
                  <input id="directorymanagepage-member-name" placeholder="Leave blank if vacant" value={boardForm.member_name} onChange={(e) => setBoardForm((f) => ({ ...f, member_name: e.target.value }))} />
                </div>
              </div>
              <div className="row" style={{ marginBottom: '.75rem' }}>
                <div className="field" style={{ flex: 1, minWidth: 170 }}>
                  <label htmlFor="directorymanagepage-email">Email</label>
                  <input id="directorymanagepage-email" type="email" autoComplete="email" value={boardForm.email} onChange={(e) => setBoardForm((f) => ({ ...f, email: e.target.value }))} />
                </div>
                <div className="field" style={{ width: 145 }}>
                  <label htmlFor="directorymanagepage-term-start">Term Start</label>
                  <input id="directorymanagepage-term-start" type="date" value={boardForm.term_start} onChange={(e) => setBoardForm((f) => ({ ...f, term_start: e.target.value }))} />
                </div>
                <div className="field" style={{ width: 145 }}>
                  <label htmlFor="directorymanagepage-term-end">Term End</label>
                  <input id="directorymanagepage-term-end" type="date" value={boardForm.term_end} onChange={(e) => setBoardForm((f) => ({ ...f, term_end: e.target.value }))} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 160 }}>
                  <label htmlFor="directorymanagepage-notes">Notes</label>
                  <input id="directorymanagepage-notes" value={boardForm.notes} onChange={(e) => setBoardForm((f) => ({ ...f, notes: e.target.value }))} />
                </div>
              </div>
              <div style={{ display: 'flex', gap: '1.25rem', marginBottom: '.85rem', flexWrap: 'wrap' }}>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                  <input type="checkbox" style={{ width: 'auto' }} checked={boardForm.is_vacant} onChange={(e) => setBoardForm((f) => ({ ...f, is_vacant: e.target.checked }))} />
                  <span>Vacant Seat (Seeking Applicants)</span>
                </label>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                  <input type="checkbox" style={{ width: 'auto' }} checked={boardForm.is_public} onChange={(e) => setBoardForm((f) => ({ ...f, is_public: e.target.checked }))} />
                  <span>Visible on Public Portal</span>
                </label>
              </div>
              <div className="actions">
                <button type="submit" className="btn primary" disabled={busy}>{editBoardId ? 'Save Seat' : 'Add Seat'}</button>
                {editBoardId && <button type="button" className="btn" onClick={() => { setEditBoardId(null); setBoardForm({ ...EMPTY_BOARD }); }}>Cancel</button>}
              </div>
            </form>
          </div>
          <div className="card">
            <h2>Boards &amp; Commissions Roster ({boards.length})</h2>
            <div role="region" aria-label="Boards & Commissions Roster" tabIndex={0} style={{ overflowX: 'auto' }}>
            <table aria-label="Boards & Commissions Roster">
              <thead><tr><th scope="col">Board &amp; Seat</th><th scope="col">Member</th><th scope="col">Term</th><th scope="col">Actions</th></tr></thead>
              <tbody>
                {boards.map((b) => (
                  <tr key={b.id}>
                    <td><strong>{b.board_name}</strong><div className="muted" style={{ fontSize: '.82rem' }}>{b.seat_name || 'Member'}</div></td>
                    <td>{b.is_vacant ? <span className="badge draft">Vacant Seat</span> : (b.member_name || '—')}</td>
                    <td style={{ fontSize: '.83rem' }}>{b.term_start || '—'} &rarr; {b.term_end || '—'}</td>
                    <td>
                      <div className="actions">
                        <button type="button" className="btn sm" aria-label={`Edit ${b.board_name} seat ${b.seat_name || b.member_name || 'member'}`} onClick={() => { setEditBoardId(b.id); setBoardForm({ ...b }); }}>Edit</button>
                        <button type="button" className="btn sm danger" aria-label={`Remove ${b.board_name} seat ${b.seat_name || b.member_name || 'member'}`} onClick={async () => { await api(`/api/directory/boards/${b.id}`, { method: 'DELETE' }); await loadAll(); }}>Remove</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          </div>
        </>
      )}

      {tab === 'faqs' && (
        <>
          <div className="card">
            <h2>{editFaqId ? 'Edit FAQ' : 'Add Frequently Asked Question'}</h2>
            <form onSubmit={saveFaq}>
              <div className="row" style={{ marginBottom: '.75rem' }}>
                <div className="field" style={{ flex: 2, minWidth: 220 }}>
                  <label htmlFor="faq-q">Question *</label>
                  <input id="faq-q" required placeholder="e.g. When is brush pickup or garbage day?" value={faqForm.question} onChange={(e) => setFaqForm((f) => ({ ...f, question: e.target.value }))} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 160 }}>
                  <label htmlFor="faq-cat">Category</label>
                  <input id="faq-cat" placeholder="e.g. General, Permits, Utilities" value={faqForm.category} onChange={(e) => setFaqForm((f) => ({ ...f, category: e.target.value }))} />
                </div>
                <div className="field" style={{ width: 90 }}>
                  <label htmlFor="faq-sort">Order</label>
                  <input id="faq-sort" type="number" value={faqForm.sort_order} onChange={(e) => setFaqForm((f) => ({ ...f, sort_order: e.target.value }))} />
                </div>
              </div>
              <div className="field" style={{ marginBottom: '.75rem' }}>
                <label htmlFor="faq-a">Answer</label>
                <textarea id="faq-a" rows={3} placeholder="Clear answer for residents..." value={faqForm.answer} onChange={(e) => setFaqForm((f) => ({ ...f, answer: e.target.value }))} />
              </div>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem', marginBottom: '.85rem' }}>
                <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={faqForm.is_public} onChange={(e) => setFaqForm((f) => ({ ...f, is_public: e.target.checked }))} />
                <span>Visible on Public Portal</span>
              </label>
              <div className="actions">
                <button type="submit" className="btn primary" disabled={busy}>
                  {busy ? 'Saving…' : (editFaqId ? 'Save FAQ' : 'Add FAQ')}
                </button>
                {editFaqId && (
                  <button type="button" className="btn" onClick={() => { setEditFaqId(null); setFaqForm({ ...EMPTY_FAQ }); }}>
                    Cancel
                  </button>
                )}
              </div>
            </form>
          </div>

          <div className="card">
            <h2>FAQs ({faqs.length})</h2>
            {faqs.length === 0 ? (
              <p className="muted">No FAQs added yet.</p>
            ) : (
              <div role="region" aria-label="FAQs" tabIndex={0} style={{ overflowX: 'auto' }}>
              <table aria-label="FAQs">
                <thead>
                  <tr><th scope="col">Question</th><th scope="col">Category</th><th scope="col">Visibility</th><th scope="col" style={{ width: 150 }}>Actions</th></tr>
                </thead>
                <tbody>
                  {faqs.map((fq) => (
                    <tr key={fq.id}>
                      <td>
                        <strong>{fq.question}</strong>
                        {fq.answer && <div className="muted" style={{ fontSize: '.82rem' }}>{fq.answer}</div>}
                      </td>
                      <td><span className="badge draft">{fq.category}</span></td>
                      <td><span className={`badge ${fq.is_public ? 'active' : 'disabled'}`}>{fq.is_public ? 'Public' : 'Hidden'}</span></td>
                      <td>
                        <div className="actions">
                          <button type="button" className="btn sm" aria-label={`Edit FAQ ${fq.question}`} onClick={() => { setEditFaqId(fq.id); setFaqForm({ ...fq }); }}>Edit</button>
                          <button
                            type="button"
                            className="btn sm danger"
                            aria-label={`Delete FAQ ${fq.question}`}
                            onClick={async () => {
                              if (!(await confirmAction(`Delete FAQ "${fq.question}"?`))) return;
                              await api(`/api/directory/faqs/${fq.id}`, { method: 'DELETE' });
                              await loadAll();
                            }}
                          >
                            Delete
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            )}
          </div>
        </>
      )}

      {tab === 'locations' && (
        <>
          <div className="card">
            <h2>{editLocId ? 'Edit Location / Park' : 'Add City Location, Park, or Trail'}</h2>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                if (!locForm.name.trim()) return;
                setBusy(true);
                try {
                  const payload = {
                    ...locForm,
                    name: locForm.name.trim(),
                    address: locForm.address.trim(),
                    hours: locForm.hours.trim(),
                    phone: locForm.phone.trim(),
                    email: locForm.email.trim(),
                    website_url: locForm.website_url.trim(),
                    amenities: locForm.amenities.trim(),
                    description: locForm.description.trim(),
                    sort_order: Number(locForm.sort_order) || 0,
                  };
                  if (editLocId) {
                    await api(`/api/directory/locations/${editLocId}`, { method: 'PATCH', body: JSON.stringify(payload) });
                    showToast('Location updated', 'ok');
                  } else {
                    await api('/api/directory/locations', { method: 'POST', body: JSON.stringify(payload) });
                    showToast('Location added', 'ok');
                  }
                  setLocForm({ ...EMPTY_LOCATION });
                  setEditLocId(null);
                  await loadAll();
                } catch (err) {
                  showToast(err.message, 'error');
                } finally {
                  setBusy(false);
                }
              }}
            >
              <div className="row" style={{ marginBottom: '.75rem' }}>
                <div className="field" style={{ flex: 2, minWidth: 200 }}>
                  <label htmlFor="loc-name">Location Name *</label>
                  <input id="loc-name" required placeholder="e.g. Lakeside Park & Trailhead" value={locForm.name} onChange={(e) => setLocForm((f) => ({ ...f, name: e.target.value }))} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 160 }}>
                  <label htmlFor="loc-cat">Category</label>
                  <select id="loc-cat" value={locForm.category} onChange={(e) => setLocForm((f) => ({ ...f, category: e.target.value }))}>
                    {LOCATION_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                </div>
                <div className="field" style={{ width: 90 }}>
                  <label htmlFor="loc-sort">Order</label>
                  <input id="loc-sort" type="number" value={locForm.sort_order} onChange={(e) => setLocForm((f) => ({ ...f, sort_order: e.target.value }))} />
                </div>
              </div>
              <div className="row" style={{ marginBottom: '.75rem' }}>
                <div className="field" style={{ flex: 2, minWidth: 200 }}>
                  <label htmlFor="loc-addr">Address</label>
                  <input id="loc-addr" placeholder="e.g. 450 Lakeshore Drive" value={locForm.address} onChange={(e) => setLocForm((f) => ({ ...f, address: e.target.value }))} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 180 }}>
                  <label htmlFor="loc-hours">Hours</label>
                  <input id="loc-hours" placeholder="e.g. Daily 6am–10pm" value={locForm.hours} onChange={(e) => setLocForm((f) => ({ ...f, hours: e.target.value }))} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 150 }}>
                  <label htmlFor="loc-phone">Phone</label>
                  <input id="loc-phone" value={locForm.phone} onChange={(e) => setLocForm((f) => ({ ...f, phone: e.target.value }))} />
                </div>
              </div>
              <div className="field" style={{ marginBottom: '.75rem' }}>
                <label htmlFor="loc-amenities">Amenities (comma-separated)</label>
                <input id="loc-amenities" placeholder="e.g. Playground, Boat Launch, Restrooms, Paved ADA Trail" value={locForm.amenities} onChange={(e) => setLocForm((f) => ({ ...f, amenities: e.target.value }))} />
              </div>
              <div className="field" style={{ marginBottom: '.75rem' }}>
                <label htmlFor="loc-desc">Description</label>
                <textarea id="loc-desc" rows={2} value={locForm.description} onChange={(e) => setLocForm((f) => ({ ...f, description: e.target.value }))} />
              </div>
              <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                  <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={locForm.ada_accessible} onChange={(e) => setLocForm((f) => ({ ...f, ada_accessible: e.target.checked }))} />
                  <span>ADA Accessible</span>
                </label>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                  <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={locForm.is_public} onChange={(e) => setLocForm((f) => ({ ...f, is_public: e.target.checked }))} />
                  <span>Visible on Public Portal</span>
                </label>
              </div>
              <div className="actions">
                <button type="submit" className="btn primary" disabled={busy}>
                  {busy ? 'Saving…' : (editLocId ? 'Save Location' : 'Add Location')}
                </button>
                {editLocId && (
                  <button type="button" className="btn" onClick={() => { setEditLocId(null); setLocForm({ ...EMPTY_LOCATION }); }}>
                    Cancel
                  </button>
                )}
              </div>
            </form>
          </div>

          <div className="card">
            <h2>Locations &amp; Parks ({locations.length})</h2>
            {locations.length === 0 ? (
              <p className="muted">No locations yet.</p>
            ) : (
              <div role="region" aria-label="Locations & Parks" tabIndex={0} style={{ overflowX: 'auto' }}>
              <table aria-label="Locations & Parks">
                <thead>
                  <tr><th scope="col">Location</th><th scope="col">Category</th><th scope="col">Address &amp; Hours</th><th scope="col">Visibility</th><th scope="col" style={{ width: 150 }}>Actions</th></tr>
                </thead>
                <tbody>
                  {locations.map((loc) => (
                    <tr key={loc.id}>
                      <td>
                        <strong>{loc.name}</strong>
                        {loc.ada_accessible && <> <span className="badge active">ADA</span></>}
                        {loc.amenities && <div className="muted" style={{ fontSize: '.8rem' }}>{loc.amenities}</div>}
                      </td>
                      <td><span className="badge draft">{loc.category}</span></td>
                      <td>
                        <div>{loc.address || '—'}</div>
                        {loc.hours && <div className="muted" style={{ fontSize: '.8rem' }}>{loc.hours}</div>}
                      </td>
                      <td><span className={`badge ${loc.is_public ? 'active' : 'disabled'}`}>{loc.is_public ? 'Public' : 'Hidden'}</span></td>
                      <td>
                        <div className="actions">
                          <button type="button" className="btn sm" aria-label={`Edit location ${loc.name}`} onClick={() => { setEditLocId(loc.id); setLocForm({ ...loc }); }}>Edit</button>
                          <button
                            type="button"
                            className="btn sm danger"
                            aria-label={`Delete location ${loc.name}`}
                            onClick={async () => {
                              if (!(await confirmAction(`Delete location "${loc.name}"?`))) return;
                              await api(`/api/directory/locations/${loc.id}`, { method: 'DELETE' });
                              await loadAll();
                            }}
                          >
                            Delete
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            )}
          </div>
        </>
      )}
    </section>
  );
}
