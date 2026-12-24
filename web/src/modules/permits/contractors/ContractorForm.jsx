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

import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { LICENSE_TYPES, EMPTY_FORM } from './constants.js';
import ContractorDocs from './ContractorDocs.jsx';

export default function ContractorForm({ vm }) {
  const { editHeadingRef, editId, handleSave, saveError, form, setForm, busy, setEditId, setTab, editingContractor } = vm;
  return (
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
            <input id="ctr-phone" type="tel" autoComplete="tel" maxLength={40} value={form.phone} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, phone: value })); }} />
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
          <div style={{ marginTop: '1rem', paddingTop: '.85rem', borderTop: '1px solid var(--cd-slate-200)' }}>
            <h3 style={{ margin: '0 0 .45rem', fontSize: '.95rem' }}>Attached Documents &amp; Certificates</h3>
            {!(editingContractor.documents || []).length && (
              <p className="muted" style={{ margin: '0 0 .4rem', fontSize: '.84rem' }}>No documents uploaded yet.</p>
            )}
            <ContractorDocs c={editingContractor} inputPrefix="edit-contractor-doc" vm={vm} />
          </div>
        )}
      </div>
  );
}
