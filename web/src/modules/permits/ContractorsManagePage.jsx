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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { formatStatusLabel } from '../../core/StatusBadge.jsx';
import { handleTabListKeyDown } from '../../core/a11y.js';
import { api, formatDateOnly } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import { changedRecordFields } from '../../core/recordForm.js';
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from '../records/shared/useKeepFocus.js';
import FormError from '../../core/FormError.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import RowActions from '../../core/RowActions.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';

const CONTRACTOR_TABS = ['directory', 'add'];

const LICENSE_TYPES = [
  'General Contractor',
  'Electrical',
  'Plumbing',
  'Mechanical / HVAC',
  'Excavation / Grading',
  'Roofing / Siding',
  'Tree & Landscaping',
  'Business License',
  'Other Trade',
];

const EMPTY_FORM = {
  license_number: '',
  business_name: '',
  license_type: 'General Contractor',
  contact_name: '',
  email: '',
  phone: '',
  address: '',
  license_expires_at: '',
  insurance_carrier: '',
  insurance_policy_no: '',
  insurance_expires_at: '',
  bond_amount: '',
  bond_expires_at: '',
  status: 'active',
  notes: '',
};

export default function ContractorsManagePage({ initialTab = '' }) {
  const keepRef = useKeepFocus();
  const [items, setItems] = useState([]);
  const [tab, setTab] = useUrlTab('contractors', CONTRACTOR_TABS, 'directory', initialTab);
  const [q, setQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [docCategory, setDocCategory] = useState('Certificate of Insurance');
  const [form, setForm] = useState({ ...EMPTY_FORM });
  const [editId, setEditId] = useState(null);
  const editHeadingRef = useViewFocus(editId);
  const [saveError, setSaveError] = useState(null);
  useEffect(() => { setSaveError(null); }, [editId]);
  const [original, setOriginal] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [busy, setBusy] = useState(false);
  const [openPermitsId, setOpenPermitsId] = useState(null);
  const [permitsByCid, setPermitsByCid] = useState({});
  const showToast = useToast();

  const [loaded, setLoaded] = useState(false);
  const loadSeqRef = useRef(0);
  const load = useCallback(async () => {
    const seq = ++loadSeqRef.current;
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (statusFilter) params.set('status', statusFilter);
    const qs = params.toString() ? `?${params.toString()}` : '';
    const rows = await fetchAllPages(`/api/permits/contractors${qs}`, { firstPageBare: true });
    if (seq !== loadSeqRef.current) return;
    setItems(Array.isArray(rows) ? rows : []);
    setLoaded(true);
  }, [q, statusFilter]);

  useEffect(() => {
    let active = true;
    load()
      .then(() => { if (active) setLoadError(''); })
      .catch((e) => { if (active) setLoadError(e.message || 'The list could not be loaded.'); });
    return () => { active = false; };
  }, [load]);

  useEffect(() => {
    const onAiAction = () => load().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [load]);

  const handleSave = async (e) => {
    e.preventDefault();
    setSaveError(null);
    if (!form.license_number.trim() || !form.business_name.trim()) return;
    setBusy(true);
    try {
      const payload = {
        ...form,
        license_number: form.license_number.trim(),
        business_name: form.business_name.trim(),
        contact_name: form.contact_name.trim(),
        email: form.email.trim(),
        phone: form.phone.trim(),
        address: form.address.trim(),
        insurance_carrier: form.insurance_carrier.trim(),
        insurance_policy_no: form.insurance_policy_no.trim(),
        bond_amount: form.bond_amount.trim(),
        notes: form.notes.trim(),
      };
      if (editId) {
        await api(`/api/permits/contractors/${editId}`, { method: 'PATCH', body: JSON.stringify(changedRecordFields(payload, original)) });
        showToast('Contractor license updated', 'ok');
      } else {
        await api('/api/permits/contractors', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Contractor license added', 'ok');
      }
      setForm({ ...EMPTY_FORM });
      setEditId(null);
      setTab('directory');
      await load();
    } catch (err) {
      setSaveError(err);
    } finally {
      setBusy(false);
    }
  };

  const compliantCount = items.filter((i) => i.compliant).length;
  const editingContractor = editId ? items.find((i) => i.id === editId) : null;

  const renderContractorDocs = (c, inputPrefix) => (
    <div style={{ marginTop: 4, display: 'flex', flexDirection: 'column', gap: '.25rem' }}>
      {(c.documents || []).map((d) => (
        <div
          key={d.id}
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '.3rem',
            flexWrap: 'wrap',
            opacity: d.is_superseded ? 0.6 : 1,
          }}
        >
          <span className="badge text">{d.doc_category || 'Certificate of Insurance'}</span>
          <span className="badge neutral">v{d.revision_round || 1}</span>
          {d.is_superseded && <span className="badge disabled">Superseded</span>}
          <a
            href={`/api/permits/contractors/${c.id}/documents/${d.id}/download`}
            target="_blank"
            rel="noreferrer"
            style={{ textDecoration: d.is_superseded ? 'line-through' : 'underline', fontSize: '.78rem' }}
          >
            {d.filename || d.title || 'Document'}
          <span className="sr-only"> (opens in new tab)</span></a>
          <button
            type="button"
            className="btn sm"
            aria-label={`${d.is_superseded ? 'Restore' : 'Supersede'} ${d.filename || d.title || 'document'}`}
            style={{ padding: '0 .35rem', fontSize: '.72rem' }}
            onClick={async () => {
              await api(`/api/permits/contractors/${c.id}/documents/${d.id}/supersede`, { method: 'PATCH' });
              await load();
            }}
          >
            {d.is_superseded ? 'Restore' : 'Supersede'}
          </button>
          <button
            type="button"
            className="btn sm danger"
            aria-label={`Remove document ${d.title || d.filename || ''}`}
            style={{ minWidth: 24, minHeight: 24, padding: '.2rem .45rem', fontSize: '.78rem' }}
            onClick={async () => {
              if (!(await confirmAction({ message: `Remove "${d.filename || d.title || 'this document'}" from ${c.business_name}? The file is deleted permanently.`, confirmLabel: 'Remove', danger: true }))) return;
              await api(`/api/permits/contractors/${c.id}/documents/${d.id}`, { method: 'DELETE' });
              showToast('Document removed', 'ok');
              await load();
            }}
          >
            ×
          </button>
        </div>
      ))}
      <div style={{ display: 'flex', alignItems: 'center', gap: '.3rem', flexWrap: 'wrap' }}>
        <select
          aria-label={`Document category for ${c.business_name}`}
          value={docCategory}
          onChange={(e) => setDocCategory(e.target.value)}
          style={{ width: 'auto', minHeight: 24, padding: '.2rem .45rem', fontSize: '.78rem' }}
        >
          <option value="Certificate of Insurance">Certificate of Insurance</option>
          <option value="State License">State License</option>
          <option value="Surety Bond">Surety Bond</option>
          <option value="W-9 / Application">W-9 / Application</option>
          <option value="Other">Other</option>
        </select>
        <input
          id={`${inputPrefix}-${c.id}`}
          type="file"
          hidden
          onChange={async (e) => {
            const file = e.target.files?.[0];
            if (!file) return;
            const fd = new FormData();
            fd.append('file', file);
            fd.append('doc_category', docCategory);
            fd.append('supersede_existing', 'true');
            try {
              await api(`/api/permits/contractors/${c.id}/documents`, { method: 'POST', body: fd });
              showToast(`${docCategory} uploaded`, 'ok');
              await load();
            } catch (err) {
              showToast(err.message || 'Document upload failed', 'error');
            } finally {
              e.target.value = '';
            }
          }}
        />
        <button
          type="button"
          className="btn sm"
          aria-label={`+ Upload / Replace Doc for ${c.business_name}`}
          style={{ padding: '.15rem .45rem', fontSize: '.74rem' }}
          onClick={() => document.getElementById(`${inputPrefix}-${c.id}`)?.click()}
        >
          + Upload / Replace Doc
        </button>
      </div>
    </div>
  );
  const nonCompliantCount = items.filter((i) => !i.compliant).length;
  const expiringCount = items.filter((i) => i.expiring_soon).length;

  usePageTitle(editId ? `Editing: ${form.business_name}` : { directory: 'Registered Contractors', add: 'Register Contractor' }[tab]);

  return (
    <section ref={keepRef} id="section-contractors">
      <div className="between" style={{ marginBottom: '1rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h1 style={{ margin: 0 }}>Contractors &amp; Licenses</h1>
          <p className="muted" style={{ margin: '.2rem 0 0' }}>
            Track contractor licenses, liability insurance, and surety bonds. A permit naming a non-compliant license is flagged when submitted and cannot be issued unless staff override the check.
          </p>
        </div>
        <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
          <span className="badge active">Compliant: {compliantCount}</span>
          {expiringCount > 0 && <span className="badge draft">Expiring &le; 30d: {expiringCount}</span>}
          {nonCompliantCount > 0 && <span className="badge disabled">Blocked / Non-Compliant: {nonCompliantCount}</span>}
          <button
            type="button"
            className="btn sm"
            onClick={async () => {
              try {
                const res = await api('/api/permits/contractors/send-reminders', { method: 'POST' });
                showToast(`Sent ${res.sent_count} reminder(s)${res.skipped_count ? ` (${res.skipped_count} missing email)` : ''}`, 'ok');
              } catch (err) {
                showToast(err.message, 'error');
              }
            }}
          >
            Send 30-Day Renewal Reminders
          </button>
        </div>
      </div>

      <div className="tabs" role="tablist" aria-label="Contractor management sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'directory'} tabIndex={tab === 'directory' ? 0 : -1} type="button" className={`btn sm${tab === 'directory' ? ' active' : ''}`} onClick={() => setTab('directory')}>
          Registered Directory ({items.length})
        </button>
        <button role="tab" aria-selected={tab === 'add'} tabIndex={tab === 'add' ? 0 : -1} type="button" className={`btn sm${tab === 'add' ? ' active' : ''}`} onClick={() => setTab('add')}>
          {editId ? 'Edit Contractor / Business' : '+ Register Contractor'}
        </button>
      </div>

      {tab === 'add' && (
      <div className="card">
        <h2 ref={editHeadingRef} tabIndex={-1}>{editId ? 'Edit Contractor / Business License' : 'Register Contractor or Business License'}</h2>
        <form onSubmit={handleSave}>
          <FormError error={saveError} fields={{ license_number: 'ctr-lic', business_name: 'ctr-biz', license_type: 'ctr-type', status: 'ctr-status', contact_name: 'ctr-contact', email: 'ctr-email', phone: 'ctr-phone', address: 'ctr-addr', license_expires_at: 'ctr-lic-exp', insurance_carrier: 'ctr-ins-co', insurance_policy_no: 'ctr-ins-pol', insurance_expires_at: 'ctr-ins-exp', bond_amount: 'ctr-bond-amt', bond_expires_at: 'ctr-bond-exp', notes: 'ctr-notes' }} />
          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 1, minWidth: 160 }}>
              <label htmlFor="ctr-lic">License Number (required)</label>
              <input id="ctr-lic" required placeholder="e.g. MN-GC-40821" value={form.license_number} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, license_number: value })); }} />
            </div>
            <div className="field" style={{ flex: 2, minWidth: 200 }}>
              <label htmlFor="ctr-biz">Business / Contractor Name (required)</label>
              <input id="ctr-biz" required placeholder="e.g. Northshore Builders LLC" value={form.business_name} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, business_name: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 160 }}>
              <label htmlFor="ctr-type">License Type</label>
              <select id="ctr-type" value={form.license_type} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, license_type: value })); }}>
                {LICENSE_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </div>
            <div className="field" style={{ flex: 1, minWidth: 130 }}>
              <label htmlFor="ctr-status">Status</label>
              <select id="ctr-status" value={form.status} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, status: value })); }}>
                <option value="active">Active</option>
                <option value="pending">Pending</option>
                <option value="suspended">Suspended</option>
                <option value="expired">Expired</option>
              </select>
            </div>
          </div>

          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 1, minWidth: 160 }}>
              <label htmlFor="ctr-contact">Primary Contact</label>
              <input id="ctr-contact" value={form.contact_name} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, contact_name: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 180 }}>
              <label htmlFor="ctr-email">Email</label>
              <input id="ctr-email" type="email" autoComplete="email" value={form.email} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, email: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 140 }}>
              <label htmlFor="ctr-phone">Phone</label>
              <input id="ctr-phone" value={form.phone} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, phone: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 180 }}>
              <label htmlFor="ctr-addr">Address</label>
              <input id="ctr-addr" value={form.address} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, address: value })); }} />
            </div>
          </div>

          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 1, minWidth: 150 }}>
              <label htmlFor="ctr-lic-exp">License Expiration</label>
              <input id="ctr-lic-exp" type="date" value={form.license_expires_at} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, license_expires_at: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 170 }}>
              <label htmlFor="ctr-ins-co">Insurance Carrier</label>
              <input id="ctr-ins-co" value={form.insurance_carrier} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, insurance_carrier: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 140 }}>
              <label htmlFor="ctr-ins-pol">Policy #</label>
              <input id="ctr-ins-pol" value={form.insurance_policy_no} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, insurance_policy_no: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 150 }}>
              <label htmlFor="ctr-ins-exp">COI / Insurance Exp.</label>
              <input id="ctr-ins-exp" type="date" value={form.insurance_expires_at} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, insurance_expires_at: value })); }} />
            </div>
          </div>

          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 1, minWidth: 140 }}>
              <label htmlFor="ctr-bond-amt">Bond Amount</label>
              <input id="ctr-bond-amt" placeholder="e.g. $50,000" value={form.bond_amount} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, bond_amount: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 150 }}>
              <label htmlFor="ctr-bond-exp">Bond Expiration</label>
              <input id="ctr-bond-exp" type="date" value={form.bond_expires_at} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, bond_expires_at: value })); }} />
            </div>
            <div className="field" style={{ flex: 2, minWidth: 220 }}>
              <label htmlFor="ctr-notes">Notes</label>
              <input id="ctr-notes" value={form.notes} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, notes: value })); }} />
            </div>
          </div>

          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={busy}>
              {busy ? 'Saving…' : (editId ? 'Save License' : 'Add Contractor License')}
            </BusyButton>
            {editId && (
              <button type="button" className="btn" onClick={() => { setEditId(null); setForm({ ...EMPTY_FORM }); setTab('directory'); }}>
                Cancel
              </button>
            )}
          </div>
        </form>
        {editingContractor && (
          <div style={{ marginTop: '1rem', paddingTop: '.85rem', borderTop: '1px solid #e2e8f0' }}>
            <h3 style={{ margin: '0 0 .45rem', fontSize: '.95rem' }}>Attached Documents &amp; Certificates</h3>
            {!(editingContractor.documents || []).length && (
              <p className="muted" style={{ margin: '0 0 .4rem', fontSize: '.84rem' }}>No documents uploaded yet.</p>
            )}
            {renderContractorDocs(editingContractor, 'edit-contractor-doc')}
          </div>
        )}
      </div>
      )}

      {tab === 'directory' && (
      <div className="card">
        <div className="between" style={{ marginBottom: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
          <h2 style={{ margin: 0 }}>Registered Contractors &amp; Businesses ({items.length})</h2>
          <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
            <input aria-label="Search license #, business, contact"
              placeholder="Search license #, business, contact…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              style={{ minWidth: 220 }}
            />
            <select aria-label="Status Filter" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="">All Statuses</option>
              <option value="active">Active</option>
              <option value="pending">Pending</option>
              <option value="suspended">Suspended</option>
              <option value="expired">Expired</option>
            </select>
          </div>
        </div>

        {loadError ? (
          <div className="error-msg" role="alert">
            {loadError}{' '}
            <button type="button" className="btn sm" onClick={() => load().then(() => setLoadError('')).catch((e) => setLoadError(e.message))}>Try Again</button>
          </div>
        ) : !loaded ? (
          <p role="status" className="muted">Loading…</p>
        ) : items.length === 0 ? (
          <EmptyState>No contractor or business licenses match your filter.</EmptyState>
        ) : (
          <div role="region" tabIndex={0} aria-label="Registered Contractors & Businesses" style={{ overflowX: 'auto' }}>
          <DataTable aria-label="Registered Contractors & Businesses">
            <thead>
              <tr>
                <th scope="col">License # &amp; Business</th>
                <th scope="col">Type</th>
                <th scope="col">Credentials &amp; Expirations</th>
                <th scope="col">Compliance Gate</th>
                <th scope="col" style={{ width: 140 }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {items.map((c) => (
                <React.Fragment key={c.id}>
                <tr>
                  <td>
                    <div><code>{c.license_number}</code> <strong>{c.business_name}</strong></div>
                    {(c.contact_name || c.phone || c.email) && (
                      <div className="muted" style={{ fontSize: '.82rem' }}>
                        {[c.contact_name, c.phone, c.email].filter(Boolean).join(' · ')}
                      </div>
                    )}
                  </td>
                  <td><span className="badge neutral">{c.license_type}</span></td>
                  <td style={{ fontSize: '.82rem' }}>
                    <div>License Exp: {formatDateOnly(c.license_expires_at, '—')}</div>
                    <div>COI Exp: {formatDateOnly(c.insurance_expires_at, '—')} {c.insurance_carrier ? `(${c.insurance_carrier})` : ''}</div>
                    {renderContractorDocs(c, 'contractor-coi')}
                    {c.bond_expires_at && <div>Bond Exp: {formatDateOnly(c.bond_expires_at)} {c.bond_amount ? `(${c.bond_amount})` : ''}</div>}
                  </td>
                  <td>
                    {c.compliant ? (
                      <span className="badge active">{c.expiring_soon ? 'Compliant (Expiring Soon)' : 'Compliant'}</span>
                    ) : (
                      <div>
                        <span className="badge disabled">Blocked</span>
                        <div style={{ fontSize: '.78rem', color: '#b91c1c', marginTop: 3 }}>
                          {c.compliance_issues.join('; ')}
                        </div>
                      </div>
                    )}
                  </td>
                  <td>
                    <RowActions label={`More actions for contractor ${c.business_name || c.license_number}`}>
                      <button
                        type="button"
                        className="btn sm"
                        aria-expanded={openPermitsId === c.id}
                        aria-label={openPermitsId === c.id ? `Hide Permits for ${c.business_name || c.license_number}` : `Permits for ${c.business_name || c.license_number}`}
                        onClick={async () => {
                          if (openPermitsId === c.id) {
                            setOpenPermitsId(null);
                            return;
                          }
                          setOpenPermitsId(c.id);
                          if (!permitsByCid[c.id]) {
                            try {
                              const rows = await api(`/api/permits/contractors/${c.id}/permits`);
                              setPermitsByCid(prev => ({ ...prev, [c.id]: Array.isArray(rows) ? rows : [] }));
                            } catch (err) {
                              setOpenPermitsId((open) => (open === c.id ? null : open)); // so pressing again tries again
                              showToast(err.message, 'error');
                            }
                          }
                        }}
                      >
                        {openPermitsId === c.id ? 'Hide Permits' : 'Permits'}
                      </button>
                      <button
                        type="button"
                        className="btn sm"
                        aria-label={`Edit contractor ${c.business_name || c.license_number}`}
                        onClick={() => {
                          setEditId(c.id);
                          setOriginal(c);
                          setTab('add');
                          setForm({
                            license_number: c.license_number || '',
                            business_name: c.business_name || '',
                            license_type: c.license_type || 'General Contractor',
                            contact_name: c.contact_name || '',
                            email: c.email || '',
                            phone: c.phone || '',
                            address: c.address || '',
                            license_expires_at: c.license_expires_at || '',
                            insurance_carrier: c.insurance_carrier || '',
                            insurance_policy_no: c.insurance_policy_no || '',
                            insurance_expires_at: c.insurance_expires_at || '',
                            bond_amount: c.bond_amount || '',
                            bond_expires_at: c.bond_expires_at || '',
                            status: c.status || 'active',
                            notes: c.notes || '',
                          });
                        }}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Delete contractor ${c.business_name || c.license_number}`}
                        onClick={async () => {
                          if (!(await confirmAction(`Delete license "${c.license_number}"?`))) return;
                          await api(`/api/permits/contractors/${c.id}`, { method: 'DELETE' });
                          await load();
                        }}
                      >
                        Delete
                      </button>
                    </RowActions>
                  </td>
                </tr>
                {openPermitsId === c.id && (
                  <tr>
                    <td colSpan={5} style={{ background: '#f8fafc', padding: '.6rem .85rem' }}>
                      <strong style={{ fontSize: '.84rem', display: 'block', marginBottom: '.35rem' }}>
                        Linked Permits for {c.business_name}
                      </strong>
                      {!permitsByCid[c.id] ? (
                        <span className="muted" role="status" style={{ fontSize: '.82rem' }}>Loading permits…</span>
                      ) : permitsByCid[c.id].length === 0 ? (
                        <span className="muted" style={{ fontSize: '.82rem' }}>No permits linked to this contractor registration yet.</span>
                      ) : (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.45rem' }}>
                          {permitsByCid[c.id].map(p => (
                            <a
                              key={p.id}
                              href={`/app/permits-review/${p.id}`}
                              className="btn sm"
                              style={{ fontSize: '.8rem' }}
                            >
                              {p.permit_number} · {p.property_address || p.permit_type_name} ({formatStatusLabel(p.status)})
                            </a>
                          ))}
                        </div>
                      )}
                    </td>
                  </tr>
                )}
                </React.Fragment>
              ))}
            </tbody>
          </DataTable>
          </div>
        )}
      </div>
      )}
    </section>
  );
}
