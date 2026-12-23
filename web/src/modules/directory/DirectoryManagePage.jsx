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

import React, { useMemo, useCallback, useEffect, useRef, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { handleTabListKeyDown } from '../../core/a11y.js';
import { api, formatDateOnly } from '../../core/api.js';
import CreatePanel from '../../core/CreatePanel.jsx';
import { changedFields, formPayload } from '../../core/formFields.js';
import { safeHttpUrl } from '../../core/safeUrl.js';
import { useToast } from '../../core/toast.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import { useFeature } from '../../core/features.js';
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from '../records/shared/useKeepFocus.js';
import FormError from '../../core/FormError.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import RowActions from '../../core/RowActions.jsx';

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
  latitude: '',
  longitude: '',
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

// Categories outside the usual list (imported or added another way) must stay selectable.
const withCurrent = (options, current) => (!current || options.includes(current) ? options : [current, ...options]);

const toCoordinate = (text) => (text === '' ? null : Number(text));

function locationPayload(values) {
  const payload = formPayload(EMPTY_LOCATION, values);
  return { ...payload, latitude: toCoordinate(payload.latitude), longitude: toCoordinate(payload.longitude) };
}

export default function DirectoryManagePage({ initialTab = '' }) {
  const keepRef = useKeepFocus();
  const resourcesOn = useFeature('communications', 'resources');
  const tabs = useMemo(() => DIRECTORY_TABS.filter((t) => t !== 'resources' || resourcesOn), [resourcesOn]);
  const [tab, setTab] = useUrlTab('directory-manage', tabs, 'contacts', initialTab);
  const [contacts, setContacts] = useState([]);
  const [faqs, setFaqs] = useState([]);
  const [resources, setResources] = useState([]);
  const [boards, setBoards] = useState([]);
  const [locations, setLocations] = useState([]);

  const [contactForm, setContactForm] = useState({ ...EMPTY_CONTACT });
  const [editContactId, setEditContactId] = useState(null);
  const contactHeadingRef = useViewFocus(editContactId);
  const [contactError, setContactError] = useState(null);
  useEffect(() => { setContactError(null); }, [editContactId]);

  const [faqForm, setFaqForm] = useState({ ...EMPTY_FAQ });
  const [editFaqId, setEditFaqId] = useState(null);
  const faqHeadingRef = useViewFocus(editFaqId);
  const [faqError, setFaqError] = useState(null);
  useEffect(() => { setFaqError(null); }, [editFaqId]);

  const [resourceForm, setResourceForm] = useState({ ...EMPTY_RESOURCE });
  const [editResourceId, setEditResourceId] = useState(null);
  const resourceHeadingRef = useViewFocus(editResourceId);
  const [resourceError, setResourceError] = useState(null);
  useEffect(() => { setResourceError(null); }, [editResourceId]);

  const [boardForm, setBoardForm] = useState({ ...EMPTY_BOARD });
  const [editBoardId, setEditBoardId] = useState(null);
  const boardHeadingRef = useViewFocus(editBoardId);
  const [boardError, setBoardError] = useState(null);
  useEffect(() => { setBoardError(null); }, [editBoardId]);

  const [locForm, setLocForm] = useState({ ...EMPTY_LOCATION });
  const [editLocId, setEditLocId] = useState(null);
  const locHeadingRef = useViewFocus(editLocId);
  const [locationError, setLocationError] = useState(null);
  useEffect(() => { setLocationError(null); }, [editLocId]);

  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState('');
  // The records as they were opened, so that saving sends only what was changed.
  const openedRef = useRef({});
  const showToast = useToast();

  const loadAll = useCallback(async () => {
    const lists = [
      ['Staff & Council', '/api/directory/contacts', setContacts],
      ['FAQs', '/api/directory/faqs', setFaqs],
      ...(resourcesOn ? [['Local Business & Resources', '/api/directory/resources', setResources]] : []),
      ['Boards & Commissions', '/api/directory/boards', setBoards],
      ['Locations & Parks', '/api/directory/locations', setLocations],
    ];
    const results = await Promise.allSettled(lists.map(([, path]) => api(path)));
    const failed = [];
    results.forEach((res, i) => {
      const [label, , setRows] = lists[i];
      if (res.status === 'fulfilled') setRows(Array.isArray(res.value) ? res.value : []);
      else failed.push(`${label} (${res.reason?.message || 'server error'})`);
    });
    setLoadError(failed.join(', '));
  }, [resourcesOn]);

  useEffect(() => { loadAll(); }, [loadAll]);

  useEffect(() => {
    const onAiAction = () => loadAll().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadAll]);

  const openContact = (row) => { openedRef.current.contact = row; setEditContactId(row.id); setContactForm({ ...row }); };
  useEditAddress('contact', {
    rows: contacts, editingId: editContactId, open: openContact,
    close: () => { setEditContactId(null); setContactForm({ ...EMPTY_CONTACT }); },
  });
  const openResource = (row) => { openedRef.current.resource = row; setEditResourceId(row.id); setResourceForm({ ...row }); };
  useEditAddress('resource', {
    rows: resources, editingId: editResourceId, open: openResource,
    close: () => { setEditResourceId(null); setResourceForm({ ...EMPTY_RESOURCE }); },
  });
  const openBoard = (row) => { openedRef.current.board = row; setEditBoardId(row.id); setBoardForm({ ...row }); };
  useEditAddress('board', {
    rows: boards, editingId: editBoardId, open: openBoard,
    close: () => { setEditBoardId(null); setBoardForm({ ...EMPTY_BOARD }); },
  });
  const openFaq = (row) => { openedRef.current.faq = row; setEditFaqId(row.id); setFaqForm({ ...row }); };
  useEditAddress('faq', {
    rows: faqs, editingId: editFaqId, open: openFaq,
    close: () => { setEditFaqId(null); setFaqForm({ ...EMPTY_FAQ }); },
  });
  const openLocation = (row) => { openedRef.current.location = row; setEditLocId(row.id); setLocForm({ ...row }); };
  useEditAddress('location', {
    rows: locations, editingId: editLocId, open: openLocation,
    close: () => { setEditLocId(null); setLocForm({ ...EMPTY_LOCATION }); },
  });

  const saveContact = async (e) => {
    e.preventDefault();
    setContactError(null);
    if (!contactForm.name.trim()) return;
    setBusy(true);
    try {
      const payload = formPayload(EMPTY_CONTACT, contactForm);
      if (editContactId) {
        await api(`/api/directory/contacts/${editContactId}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, formPayload(EMPTY_CONTACT, openedRef.current.contact))) });
        showToast('Contact updated', 'ok');
      } else {
        await api('/api/directory/contacts', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Contact added', 'ok');
      }
      setContactForm({ ...EMPTY_CONTACT });
      setEditContactId(null);
      await loadAll();
    } catch (err) {
      setContactError(err);
    } finally {
      setBusy(false);
    }
  };

  const saveFaq = async (e) => {
    e.preventDefault();
    setFaqError(null);
    if (!faqForm.question.trim()) return;
    setBusy(true);
    try {
      const payload = formPayload(EMPTY_FAQ, faqForm);
      payload.category = payload.category || 'General';
      if (editFaqId) {
        await api(`/api/directory/faqs/${editFaqId}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, formPayload(EMPTY_FAQ, openedRef.current.faq))) });
        showToast('FAQ updated', 'ok');
      } else {
        await api('/api/directory/faqs', { method: 'POST', body: JSON.stringify(payload) });
        showToast('FAQ added', 'ok');
      }
      setFaqForm({ ...EMPTY_FAQ });
      setEditFaqId(null);
      await loadAll();
    } catch (err) {
      setFaqError(err);
    } finally {
      setBusy(false);
    }
  };

  const saveResource = async (e) => {
    e.preventDefault();
    setResourceError(null);
    if (!resourceForm.name.trim()) return;
    setBusy(true);
    try {
      const payload = formPayload(EMPTY_RESOURCE, resourceForm);
      payload.category = payload.category || 'Local Business';
      if (editResourceId) {
        await api(`/api/directory/resources/${editResourceId}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, formPayload(EMPTY_RESOURCE, openedRef.current.resource))) });
        showToast('Resource updated', 'ok');
      } else {
        await api('/api/directory/resources', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Resource added', 'ok');
      }
      setResourceForm({ ...EMPTY_RESOURCE });
      setEditResourceId(null);
      await loadAll();
    } catch (err) {
      setResourceError(err);
    } finally {
      setBusy(false);
    }
  };

  usePageTitle({ contacts: 'Directory', resources: 'Local Resources', boards: 'Boards and Commissions', locations: 'Locations and Parks', faqs: 'FAQs' }[tab]);

  return (
    <section ref={keepRef} id="section-directory-manage">
      <div className="between" style={{ marginBottom: '1rem' }}>
        <h1 style={{ margin: 0 }}>{tab === 'boards' ? 'Boards & Commissions' : tab === 'faqs' ? 'Public FAQs' : 'Directory & Locations'}</h1>
        <a href="/directory" target="_blank" rel="noreferrer" className="btn sm">View Public Directory<span className="sr-only"> (opens in new tab)</span></a>
      </div>

      {loadError && (
        <div role="alert" className="error-msg">
          Could not load: {loadError}.{' '}
          <button type="button" className="btn sm" onClick={loadAll}>Try Again</button>
        </div>
      )}

      <div className="tabs" role="tablist" aria-label="Directory management sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'contacts'} tabIndex={tab === 'contacts' ? 0 : -1} type="button" className={`btn sm${tab === 'contacts' ? ' active' : ''}`} onClick={() => setTab('contacts')}>
          Staff &amp; Council ({contacts.length})
        </button>
        {resourcesOn && (
          <button role="tab" aria-selected={tab === 'resources'} tabIndex={tab === 'resources' ? 0 : -1} type="button" className={`btn sm${tab === 'resources' ? ' active' : ''}`} onClick={() => setTab('resources')}>
            Local Business &amp; Resources ({resources.length})
          </button>
        )}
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
      )}

      {tab === 'resources' && (
        <>
          <CreatePanel label="+ Add Business or Resource" editing={Boolean(editResourceId)} savedCount={resources.length}>
            <div className="card">
              <h2 ref={resourceHeadingRef} tabIndex={-1}>{editResourceId ? 'Edit Local Business / Community Resource' : 'Add Local Business or Community Resource'}</h2>
              <form onSubmit={saveResource}>
                <FormError error={resourceError} fields={{ name: 'res-name', category: 'res-cat', sort_order: 'res-sort', description: 'res-desc', address: 'res-addr', phone: 'res-phone', email: 'res-email', website_url: 'res-url', hours: 'res-hours' }} />
                <div className="row" style={{ marginBottom: '.75rem' }}>
                  <div className="field" style={{ flex: 2, minWidth: 200 }}>
                    <label htmlFor="res-name">Business or Organization Name (required)</label>
                    <input id="res-name" required placeholder="e.g. Lakeview Hardware & Supply" value={resourceForm.name} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, name: value })); }} />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 180 }}>
                    <label htmlFor="res-cat">Category</label>
                    <select id="res-cat" value={resourceForm.category} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, category: value })); }}>
                      {withCurrent(RESOURCE_CATEGORIES, resourceForm.category).map((cat) => (
                        <option key={cat} value={cat}>{cat}</option>
                      ))}
                    </select>
                  </div>
                  <div className="field" style={{ width: 90 }}>
                    <label htmlFor="res-sort">Order</label>
                    <input id="res-sort" type="number" value={resourceForm.sort_order} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, sort_order: value })); }} />
                  </div>
                </div>
                <div className="field" style={{ marginBottom: '.75rem' }}>
                  <label htmlFor="res-desc">Description</label>
                  <textarea id="res-desc" rows={2} placeholder="Services offered, who they serve, or helpful notes..." value={resourceForm.description} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, description: value })); }} />
                </div>
                <div className="row" style={{ marginBottom: '.75rem' }}>
                  <div className="field" style={{ flex: 1, minWidth: 180 }}>
                    <label htmlFor="res-addr">Street Address</label>
                    <input id="res-addr" placeholder="e.g. 214 Main Street" value={resourceForm.address} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, address: value })); }} />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 150 }}>
                    <label htmlFor="res-phone">Phone</label>
                    <input id="res-phone" value={resourceForm.phone} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, phone: value })); }} />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 170 }}>
                    <label htmlFor="res-email">Email</label>
                    <input id="res-email" type="email" autoComplete="email" value={resourceForm.email} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, email: value })); }} />
                  </div>
                </div>
                <div className="row" style={{ marginBottom: '.75rem' }}>
                  <div className="field" style={{ flex: 1, minWidth: 200 }}>
                    <label htmlFor="res-url">Website URL (https://...)</label>
                    <input id="res-url" placeholder="https://example.com" value={resourceForm.website_url} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, website_url: value })); }} />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 180 }}>
                    <label htmlFor="res-hours">Hours</label>
                    <input id="res-hours" placeholder="e.g. Mon–Sat 8am–6pm" value={resourceForm.hours} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, hours: value })); }} />
                  </div>
                </div>
                <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
                  <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                    <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={resourceForm.is_featured} onChange={(e) => { const { checked } = e.target; setResourceForm((f) => ({ ...f, is_featured: checked })); }} />
                    <span>Featured on Public Portal</span>
                  </label>
                  <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                    <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={resourceForm.is_public} onChange={(e) => { const { checked } = e.target; setResourceForm((f) => ({ ...f, is_public: checked })); }} />
                    <span>Visible on Public Portal</span>
                  </label>
                </div>
                <div className="actions">
                  <BusyButton type="submit" className="btn primary" busy={busy}>
                    {busy ? 'Saving…' : (editResourceId ? 'Save Resource' : 'Add Resource')}
                  </BusyButton>
                  {editResourceId && (
                    <button type="button" className="btn" onClick={() => { setEditResourceId(null); setResourceForm({ ...EMPTY_RESOURCE }); }}>
                      Cancel
                    </button>
                  )}
                </div>
              </form>
            </div>
          </CreatePanel>

          <div className="card">
            <h2>Local Businesses &amp; Community Resources ({resources.length})</h2>
            {loadError && resources.length === 0 ? null : resources.length === 0 ? (
              <EmptyState>No local businesses or community resources added yet.</EmptyState>
            ) : (
              <div role="region" aria-label="Local Businesses & Community Resources" tabIndex={0} style={{ overflowX: 'auto' }}>
              <DataTable aria-label="Local Businesses & Community Resources">
                <thead>
                  <tr><th scope="col">Name &amp; Details</th><th scope="col">Category</th><th scope="col">Contact</th><th scope="col">Visibility</th><th scope="col" style={{ width: 150 }}>Actions</th></tr>
                </thead>
                <tbody>
                  {resources.map((r) => (
                    <tr key={r.id}>
                      <td>
                        <strong>{r.name}</strong>
                        {r.is_featured && <span className="badge neutral" style={{ marginLeft: '.4rem' }}>Featured</span>}
                        {r.description && <div className="muted" style={{ fontSize: '.82rem' }}>{r.description}</div>}
                        {r.address && <div className="muted" style={{ fontSize: '.8rem' }}>{r.address}</div>}
                      </td>
                      <td><span className="badge neutral">{r.category}</span></td>
                      <td style={{ fontSize: '.84rem' }}>
                        {r.phone && <div>{r.phone}</div>}
                        {r.email && <div>{r.email}</div>}
                        {safeHttpUrl(r.website_url) && <div><a href={safeHttpUrl(r.website_url)} target="_blank" rel="noreferrer">Website<span className="sr-only"> (opens in new tab)</span></a></div>}
                      </td>
                      <td><span className={`badge ${r.is_public ? 'active' : 'disabled'}`}>{r.is_public ? 'Public' : 'Hidden'}</span></td>
                      <td>
                        <RowActions label={`More actions for resource ${r.name}`}>
                          <button type="button" className="btn sm" aria-label={`Edit resource ${r.name}`} onClick={() => openResource(r)}>Edit</button>
                          <button
                            type="button"
                            className="btn sm danger"
                            aria-label={`Delete resource ${r.name}`}
                            onClick={async () => {
                              if (!(await confirmAction(`Delete "${r.name}"?`))) return;
                              await api(`/api/directory/resources/${r.id}`, { method: 'DELETE' });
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
      )}

      {tab === 'boards' && (
        <>
          <CreatePanel label="+ Add Board Member" editing={Boolean(editBoardId)} savedCount={boards.length}>
            <div className="card">
              <h2 ref={boardHeadingRef} tabIndex={-1}>{editBoardId ? 'Edit Board / Commission Seat' : 'Add Board or Commission Member'}</h2>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  setBoardError(null);
                  if (!boardForm.board_name.trim()) return;
                  setBusy(true);
                  try {
                    const payload = formPayload(EMPTY_BOARD, boardForm);
                    if (editBoardId) {
                      await api(`/api/directory/boards/${editBoardId}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, formPayload(EMPTY_BOARD, openedRef.current.board))) });
                      showToast('Board seat updated', 'ok');
                    } else {
                      await api('/api/directory/boards', { method: 'POST', body: JSON.stringify(payload) });
                      showToast('Board seat added', 'ok');
                    }
                    setBoardForm({ ...EMPTY_BOARD });
                    setEditBoardId(null);
                    await loadAll();
                  } catch (err) {
                    setBoardError(err);
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                <FormError error={boardError} fields={{ board_name: 'directorymanagepage-board-commission', seat_name: 'directorymanagepage-seat-role', member_name: 'directorymanagepage-member-name', email: 'directorymanagepage-email', term_start: 'directorymanagepage-term-start', term_end: 'directorymanagepage-term-end', notes: 'directorymanagepage-notes', sort_order: 'directorymanagepage-order' }} />
                <div className="row" style={{ marginBottom: '.75rem' }}>
                  <div className="field" style={{ flex: 1, minWidth: 180 }}>
                    <label htmlFor="directorymanagepage-board-commission">Board / Commission (required)</label>
                    <input id="directorymanagepage-board-commission" required placeholder="e.g. Planning Commission" value={boardForm.board_name} onChange={(e) => { const { value } = e.target; setBoardForm((f) => ({ ...f, board_name: value })); }} />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 160 }}>
                    <label htmlFor="directorymanagepage-seat-role">Seat / Role</label>
                    <input id="directorymanagepage-seat-role" placeholder="e.g. Chair — Seat 1" value={boardForm.seat_name} onChange={(e) => { const { value } = e.target; setBoardForm((f) => ({ ...f, seat_name: value })); }} />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 180 }}>
                    <label htmlFor="directorymanagepage-member-name">Member Name</label>
                    <input id="directorymanagepage-member-name" placeholder="Leave blank if vacant" value={boardForm.member_name} onChange={(e) => { const { value } = e.target; setBoardForm((f) => ({ ...f, member_name: value })); }} />
                  </div>
                </div>
                <div className="row" style={{ marginBottom: '.75rem' }}>
                  <div className="field" style={{ flex: 1, minWidth: 170 }}>
                    <label htmlFor="directorymanagepage-email">Email</label>
                    <input id="directorymanagepage-email" type="email" autoComplete="email" value={boardForm.email} onChange={(e) => { const { value } = e.target; setBoardForm((f) => ({ ...f, email: value })); }} />
                  </div>
                  <div className="field" style={{ width: 145 }}>
                    <label htmlFor="directorymanagepage-term-start">Term Start</label>
                    <input id="directorymanagepage-term-start" type="date" value={boardForm.term_start} onChange={(e) => { const { value } = e.target; setBoardForm((f) => ({ ...f, term_start: value })); }} />
                  </div>
                  <div className="field" style={{ width: 145 }}>
                    <label htmlFor="directorymanagepage-term-end">Term End</label>
                    <input id="directorymanagepage-term-end" type="date" value={boardForm.term_end} onChange={(e) => { const { value } = e.target; setBoardForm((f) => ({ ...f, term_end: value })); }} />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 160 }}>
                    <label htmlFor="directorymanagepage-notes">Notes</label>
                    <input id="directorymanagepage-notes" value={boardForm.notes} onChange={(e) => { const { value } = e.target; setBoardForm((f) => ({ ...f, notes: value })); }} />
                  </div>
                  <div className="field" style={{ width: 90 }}>
                    <label htmlFor="directorymanagepage-order">Order</label>
                    <input id="directorymanagepage-order" type="number" value={boardForm.sort_order} onChange={(e) => { const { value } = e.target; setBoardForm((f) => ({ ...f, sort_order: value })); }} />
                  </div>
                </div>
                <div style={{ display: 'flex', gap: '1.25rem', marginBottom: '.85rem', flexWrap: 'wrap' }}>
                  <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                    <input type="checkbox" style={{ width: 'auto' }} checked={boardForm.is_vacant} onChange={(e) => { const { checked } = e.target; setBoardForm((f) => ({ ...f, is_vacant: checked })); }} />
                    <span>Vacant Seat (Seeking Applicants)</span>
                  </label>
                  <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                    <input type="checkbox" style={{ width: 'auto' }} checked={boardForm.is_public} onChange={(e) => { const { checked } = e.target; setBoardForm((f) => ({ ...f, is_public: checked })); }} />
                    <span>Visible on Public Portal</span>
                  </label>
                </div>
                <div className="actions">
                  <BusyButton type="submit" className="btn primary" busy={busy}>{editBoardId ? 'Save Seat' : 'Add Seat'}</BusyButton>
                  {editBoardId && <button type="button" className="btn" onClick={() => { setEditBoardId(null); setBoardForm({ ...EMPTY_BOARD }); }}>Cancel</button>}
                </div>
              </form>
            </div>
          </CreatePanel>
          <div className="card">
            <h2>Boards &amp; Commissions Roster ({boards.length})</h2>
            <div role="region" aria-label="Boards & Commissions Roster" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Boards & Commissions Roster">
              <thead><tr><th scope="col">Board &amp; Seat</th><th scope="col">Member</th><th scope="col">Term</th><th scope="col">Actions</th></tr></thead>
              <tbody>
                {boards.map((b) => (
                  <tr key={b.id}>
                    <td><strong>{b.board_name}</strong><div className="muted" style={{ fontSize: '.82rem' }}>{b.seat_name || 'Member'}</div></td>
                    <td>{b.is_vacant ? <span className="badge draft">Vacant Seat</span> : (b.member_name || '—')}</td>
                    <td style={{ fontSize: '.83rem' }}>{formatDateOnly(b.term_start, '—')} &rarr; {formatDateOnly(b.term_end, '—')}</td>
                    <td>
                      <RowActions label={`More actions for ${b.board_name} seat ${b.seat_name || b.member_name || 'member'}`}>
                        <button type="button" className="btn sm" aria-label={`Edit ${b.board_name} seat ${b.seat_name || b.member_name || 'member'}`} onClick={() => openBoard(b)}>Edit</button>
                        <button type="button" className="btn sm danger" aria-label={`Delete ${b.board_name} seat ${b.seat_name || b.member_name || 'member'}`} onClick={async () => { if (!(await confirmAction(`Delete ${b.board_name} seat "${b.seat_name || b.member_name || 'member'}"?`))) return; await api(`/api/directory/boards/${b.id}`, { method: 'DELETE' }); await loadAll(); }}>Delete</button>
                      </RowActions>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            </div>
          </div>
        </>
      )}

      {tab === 'faqs' && (
        <>
          <CreatePanel label="+ Add FAQ" editing={Boolean(editFaqId)} savedCount={faqs.length}>
            <div className="card">
              <h2 ref={faqHeadingRef} tabIndex={-1}>{editFaqId ? 'Edit FAQ' : 'Add Frequently Asked Question'}</h2>
              <form onSubmit={saveFaq}>
                <FormError error={faqError} fields={{ question: 'faq-q', category: 'faq-cat', sort_order: 'faq-sort', answer: 'faq-a' }} />
                <div className="row" style={{ marginBottom: '.75rem' }}>
                  <div className="field" style={{ flex: 2, minWidth: 220 }}>
                    <label htmlFor="faq-q">Question (required)</label>
                    <input id="faq-q" required placeholder="e.g. When is brush pickup or garbage day?" value={faqForm.question} onChange={(e) => { const { value } = e.target; setFaqForm((f) => ({ ...f, question: value })); }} />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 160 }}>
                    <label htmlFor="faq-cat">Category</label>
                    <input id="faq-cat" placeholder="e.g. General, Permits, Utilities" value={faqForm.category} onChange={(e) => { const { value } = e.target; setFaqForm((f) => ({ ...f, category: value })); }} />
                  </div>
                  <div className="field" style={{ width: 90 }}>
                    <label htmlFor="faq-sort">Order</label>
                    <input id="faq-sort" type="number" value={faqForm.sort_order} onChange={(e) => { const { value } = e.target; setFaqForm((f) => ({ ...f, sort_order: value })); }} />
                  </div>
                </div>
                <div className="field" style={{ marginBottom: '.75rem' }}>
                  <label htmlFor="faq-a">Answer</label>
                  <textarea id="faq-a" rows={3} placeholder="Clear answer for residents..." value={faqForm.answer} onChange={(e) => { const { value } = e.target; setFaqForm((f) => ({ ...f, answer: value })); }} />
                </div>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem', marginBottom: '.85rem' }}>
                  <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={faqForm.is_public} onChange={(e) => { const { checked } = e.target; setFaqForm((f) => ({ ...f, is_public: checked })); }} />
                  <span>Visible on Public Portal</span>
                </label>
                <div className="actions">
                  <BusyButton type="submit" className="btn primary" busy={busy}>
                    {busy ? 'Saving…' : (editFaqId ? 'Save FAQ' : 'Add FAQ')}
                  </BusyButton>
                  {editFaqId && (
                    <button type="button" className="btn" onClick={() => { setEditFaqId(null); setFaqForm({ ...EMPTY_FAQ }); }}>
                      Cancel
                    </button>
                  )}
                </div>
              </form>
            </div>
          </CreatePanel>

          <div className="card">
            <h2>FAQs ({faqs.length})</h2>
            {loadError && faqs.length === 0 ? null : faqs.length === 0 ? (
              <EmptyState>No FAQs added yet.</EmptyState>
            ) : (
              <div role="region" aria-label="FAQs" tabIndex={0} style={{ overflowX: 'auto' }}>
              <DataTable aria-label="FAQs">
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
                      <td><span className="badge neutral">{fq.category}</span></td>
                      <td><span className={`badge ${fq.is_public ? 'active' : 'disabled'}`}>{fq.is_public ? 'Public' : 'Hidden'}</span></td>
                      <td>
                        <RowActions label={`More actions for FAQ ${fq.question}`}>
                          <button type="button" className="btn sm" aria-label={`Edit FAQ ${fq.question}`} onClick={() => openFaq(fq)}>Edit</button>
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
      )}

      {tab === 'locations' && (
        <>
          <CreatePanel label="+ Add Location" editing={Boolean(editLocId)} savedCount={locations.length}>
            <div className="card">
              <h2 ref={locHeadingRef} tabIndex={-1}>{editLocId ? 'Edit Location / Park' : 'Add City Location, Park, or Trail'}</h2>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  setLocationError(null);
                  if (!locForm.name.trim()) return;
                  setBusy(true);
                  try {
                    const payload = locationPayload(locForm);
                    if (editLocId) {
                      await api(`/api/directory/locations/${editLocId}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, locationPayload(openedRef.current.location))) });
                      showToast('Location updated', 'ok');
                    } else {
                      await api('/api/directory/locations', { method: 'POST', body: JSON.stringify(payload) });
                      showToast('Location added', 'ok');
                    }
                    setLocForm({ ...EMPTY_LOCATION });
                    setEditLocId(null);
                    await loadAll();
                  } catch (err) {
                    setLocationError(err);
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                <FormError error={locationError} fields={{ name: 'loc-name', category: 'loc-cat', sort_order: 'loc-sort', address: 'loc-addr', hours: 'loc-hours', phone: 'loc-phone', email: 'loc-email', website_url: 'loc-url', latitude: 'loc-lat', longitude: 'loc-lng', amenities: 'loc-amenities', description: 'loc-desc' }} />
                <div className="row" style={{ marginBottom: '.75rem' }}>
                  <div className="field" style={{ flex: 2, minWidth: 200 }}>
                    <label htmlFor="loc-name">Location Name (required)</label>
                    <input id="loc-name" required placeholder="e.g. Lakeside Park & Trailhead" value={locForm.name} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, name: value })); }} />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 160 }}>
                    <label htmlFor="loc-cat">Category</label>
                    <select id="loc-cat" value={locForm.category} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, category: value })); }}>
                      {withCurrent(LOCATION_CATEGORIES, locForm.category).map((c) => <option key={c} value={c}>{c}</option>)}
                    </select>
                  </div>
                  <div className="field" style={{ width: 90 }}>
                    <label htmlFor="loc-sort">Order</label>
                    <input id="loc-sort" type="number" value={locForm.sort_order} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, sort_order: value })); }} />
                  </div>
                </div>
                <div className="row" style={{ marginBottom: '.75rem' }}>
                  <div className="field" style={{ flex: 2, minWidth: 200 }}>
                    <label htmlFor="loc-addr">Address</label>
                    <input id="loc-addr" placeholder="e.g. 450 Lakeshore Drive" value={locForm.address} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, address: value })); }} />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 180 }}>
                    <label htmlFor="loc-hours">Hours</label>
                    <input id="loc-hours" placeholder="e.g. Daily 6am–10pm" value={locForm.hours} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, hours: value })); }} />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 150 }}>
                    <label htmlFor="loc-phone">Phone</label>
                    <input id="loc-phone" value={locForm.phone} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, phone: value })); }} />
                  </div>
                </div>
                <div className="row" style={{ marginBottom: '.75rem' }}>
                  <div className="field" style={{ flex: 1, minWidth: 180 }}>
                    <label htmlFor="loc-email">Email</label>
                    <input id="loc-email" type="email" autoComplete="email" value={locForm.email} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, email: value })); }} />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 200 }}>
                    <label htmlFor="loc-url">Website URL (https://...)</label>
                    <input id="loc-url" placeholder="https://example.com" value={locForm.website_url} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, website_url: value })); }} />
                  </div>
                  <div className="field" style={{ width: 130 }}>
                    <label htmlFor="loc-lat">Latitude</label>
                    <input id="loc-lat" type="number" step="any" min={-90} max={90} value={locForm.latitude ?? ''} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, latitude: value })); }} />
                  </div>
                  <div className="field" style={{ width: 130 }}>
                    <label htmlFor="loc-lng">Longitude</label>
                    <input id="loc-lng" type="number" step="any" min={-180} max={180} value={locForm.longitude ?? ''} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, longitude: value })); }} />
                  </div>
                </div>
                <div className="field" style={{ marginBottom: '.75rem' }}>
                  <label htmlFor="loc-amenities">Amenities (comma-separated)</label>
                  <input id="loc-amenities" placeholder="e.g. Playground, Boat Launch, Restrooms, Paved ADA Trail" value={locForm.amenities} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, amenities: value })); }} />
                </div>
                <div className="field" style={{ marginBottom: '.75rem' }}>
                  <label htmlFor="loc-desc">Description</label>
                  <textarea id="loc-desc" rows={2} value={locForm.description} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, description: value })); }} />
                </div>
                <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
                  <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                    <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={locForm.ada_accessible} onChange={(e) => { const { checked } = e.target; setLocForm((f) => ({ ...f, ada_accessible: checked })); }} />
                    <span>ADA Accessible</span>
                  </label>
                  <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                    <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={locForm.is_public} onChange={(e) => { const { checked } = e.target; setLocForm((f) => ({ ...f, is_public: checked })); }} />
                    <span>Visible on Public Portal</span>
                  </label>
                </div>
                <div className="actions">
                  <BusyButton type="submit" className="btn primary" busy={busy}>
                    {busy ? 'Saving…' : (editLocId ? 'Save Location' : 'Add Location')}
                  </BusyButton>
                  {editLocId && (
                    <button type="button" className="btn" onClick={() => { setEditLocId(null); setLocForm({ ...EMPTY_LOCATION }); }}>
                      Cancel
                    </button>
                  )}
                </div>
              </form>
            </div>
          </CreatePanel>

          <div className="card">
            <h2>Locations &amp; Parks ({locations.length})</h2>
            {loadError && locations.length === 0 ? null : locations.length === 0 ? (
              <EmptyState>No locations yet.</EmptyState>
            ) : (
              <div role="region" aria-label="Locations & Parks" tabIndex={0} style={{ overflowX: 'auto' }}>
              <DataTable aria-label="Locations & Parks">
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
                      <td><span className="badge neutral">{loc.category}</span></td>
                      <td>
                        <div>{loc.address || '—'}</div>
                        {loc.hours && <div className="muted" style={{ fontSize: '.8rem' }}>{loc.hours}</div>}
                      </td>
                      <td><span className={`badge ${loc.is_public ? 'active' : 'disabled'}`}>{loc.is_public ? 'Public' : 'Hidden'}</span></td>
                      <td>
                        <RowActions label={`More actions for location ${loc.name}`}>
                          <button type="button" className="btn sm" aria-label={`Edit location ${loc.name}`} onClick={() => openLocation(loc)}>Edit</button>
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
      )}
    </section>
  );
}
