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
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';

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

const EMPTY_PROFILE = {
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
};

export default function ContractorProfileCard({ userEmail = '' }) {
  const showToast = useToast();
  const [loading, setLoading] = useState(true);
  const [contractor, setContractor] = useState(null);
  const [form, setForm] = useState({ ...EMPTY_PROFILE, email: userEmail || '' });
  const [saving, setSaving] = useState(false);
  const [uploadingCoi, setUploadingCoi] = useState(false);

  const syncForm = useCallback((c) => {
    if (!c) {
      setForm({ ...EMPTY_PROFILE, email: userEmail || '' });
      return;
    }
    setForm({
      license_number: c.license_number || '',
      business_name: c.business_name || '',
      license_type: c.license_type || 'General Contractor',
      contact_name: c.contact_name || '',
      email: c.email || userEmail || '',
      phone: c.phone || '',
      address: c.address || '',
      license_expires_at: c.license_expires_at || '',
      insurance_carrier: c.insurance_carrier || '',
      insurance_policy_no: c.insurance_policy_no || '',
      insurance_expires_at: c.insurance_expires_at || '',
      bond_amount: c.bond_amount || '',
      bond_expires_at: c.bond_expires_at || '',
    });
  }, [userEmail]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api('/api/permits/contractors/mine');
      const c = res?.contractor || null;
      setContractor(c);
      syncForm(c);
    } catch (err) {
      showToast(err.message || 'Could not load contractor registration', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast, syncForm]);

  useEffect(() => {
    load();
  }, [load]);

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const res = contractor
        ? await api('/api/permits/contractors/mine', { method: 'PATCH', body: JSON.stringify(form) })
        : await api('/api/permits/contractors/mine', { method: 'POST', body: JSON.stringify(form) });
      const next = res?.contractor || null;
      setContractor(next);
      syncForm(next);
      showToast(
        contractor
          ? (next?.status === 'pending' ? 'Registration updated and sent for staff review' : 'Contact details updated')
          : 'Contractor registration submitted for staff review',
        'ok',
      );
    } catch (err) {
      showToast(err.message || 'Could not save contractor registration', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleCoiUpload = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file || !contractor) return;
    setUploadingCoi(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await api('/api/permits/contractors/mine/coi', { method: 'POST', body: fd });
      const next = res?.contractor || null;
      setContractor(next);
      syncForm(next);
      showToast('Certificate of Insurance uploaded and sent for staff verification', 'ok');
    } catch (err) {
      showToast(err.message || 'Failed to upload COI', 'error');
    } finally {
      setUploadingCoi(false);
    }
  };

  if (loading) {
    return (
      <div className="card">
        <h2 style={{ marginTop: 0 }}>My Contractor Registration</h2>
        <p className="muted">Loading contractor profile…</p>
      </div>
    );
  }

  return (
    <div className="card">
      <div className="between" style={{ marginBottom: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h2 style={{ margin: 0 }}>My Contractor Registration</h2>
          <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.86rem' }}>
            {contractor
              ? 'Keep your city contractor registration, license expiration, and Certificate of Insurance up to date.'
              : 'Register your contracting business once so applicants can select you on permits and staff can verify your COI.'}
          </p>
        </div>
        {contractor && (
          <span className={`badge ${contractor.status === 'active' ? 'active' : contractor.status === 'pending' ? 'draft' : 'disabled'}`}>
            {contractor.status}
          </span>
        )}
      </div>

      {contractor && contractor.status === 'pending' && (
        <div style={{ marginBottom: '.85rem', padding: '.55rem .75rem', borderRadius: '6px', background: '#fffbeb', border: '1px solid #f59e0b', fontSize: '.86rem', color: '#92400e' }}>
          Your registration or compliance update is pending staff review.
        </div>
      )}

      {contractor && contractor.issues?.length > 0 && (
        <div role="alert" style={{ marginBottom: '.85rem', padding: '.55rem .75rem', borderRadius: '6px', background: '#fef2f2', border: '1px solid #fecaca', fontSize: '.86rem', color: '#991b1b' }}>
          <strong>Compliance Notice:</strong> {contractor.issues.join('; ')}
        </div>
      )}

      <form onSubmit={handleSave}>
        <div className="row" style={{ marginBottom: '.65rem' }}>
          <div className="field" style={{ flex: 1, minWidth: '200px' }}>
            <label htmlFor="self-ctr-biz">Business Name *</label>
            <input
              id="self-ctr-biz"
              required
              value={form.business_name}
              onChange={(e) => setForm({ ...form, business_name: e.target.value })}
            />
          </div>
          <div className="field" style={{ flex: 1, minWidth: '180px' }}>
            <label htmlFor="self-ctr-lic">State License # *</label>
            <input
              id="self-ctr-lic"
              required
              value={form.license_number}
              onChange={(e) => setForm({ ...form, license_number: e.target.value })}
            />
          </div>
          <div className="field" style={{ flex: 1, minWidth: '180px' }}>
            <label htmlFor="self-ctr-type">Trade / License Type</label>
            <select
              id="self-ctr-type"
              value={form.license_type}
              onChange={(e) => setForm({ ...form, license_type: e.target.value })}
            >
              {LICENSE_TYPES.map((lt) => (
                <option key={lt} value={lt}>{lt}</option>
              ))}
            </select>
          </div>
        </div>

        <div className="row" style={{ marginBottom: '.65rem' }}>
          <div className="field" style={{ flex: 1, minWidth: '180px' }}>
            <label htmlFor="self-ctr-contact">Contact Name</label>
            <input
              id="self-ctr-contact"
              autoComplete="name"
              value={form.contact_name}
              onChange={(e) => setForm({ ...form, contact_name: e.target.value })}
            />
          </div>
          <div className="field" style={{ flex: 1, minWidth: '180px' }}>
            <label htmlFor="self-ctr-email">Business Email</label>
            <input
              id="self-ctr-email"
              type="email"
              autoComplete="email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
            />
          </div>
          <div className="field" style={{ flex: 1, minWidth: '150px' }}>
            <label htmlFor="self-ctr-phone">Phone</label>
            <input
              id="self-ctr-phone"
              type="tel"
              autoComplete="tel"
              value={form.phone}
              onChange={(e) => setForm({ ...form, phone: e.target.value })}
            />
          </div>
        </div>

        <div className="field" style={{ marginBottom: '.65rem' }}>
          <label htmlFor="self-ctr-addr">Business Address</label>
          <input
            id="self-ctr-addr"
            autoComplete="street-address"
            value={form.address}
            onChange={(e) => setForm({ ...form, address: e.target.value })}
          />
        </div>

        <div className="row" style={{ marginBottom: '.65rem' }}>
          <div className="field" style={{ flex: 1, minWidth: '160px' }}>
            <label htmlFor="self-ctr-lic-exp">License Expires</label>
            <input
              id="self-ctr-lic-exp"
              type="date"
              value={form.license_expires_at}
              onChange={(e) => setForm({ ...form, license_expires_at: e.target.value })}
            />
          </div>
          <div className="field" style={{ flex: 1, minWidth: '180px' }}>
            <label htmlFor="self-ctr-ins-carrier">Insurance Carrier</label>
            <input
              id="self-ctr-ins-carrier"
              value={form.insurance_carrier}
              onChange={(e) => setForm({ ...form, insurance_carrier: e.target.value })}
            />
          </div>
          <div className="field" style={{ flex: 1, minWidth: '160px' }}>
            <label htmlFor="self-ctr-ins-pol">Policy #</label>
            <input
              id="self-ctr-ins-pol"
              value={form.insurance_policy_no}
              onChange={(e) => setForm({ ...form, insurance_policy_no: e.target.value })}
            />
          </div>
          <div className="field" style={{ flex: 1, minWidth: '160px' }}>
            <label htmlFor="self-ctr-ins-exp">Insurance (COI) Expires</label>
            <input
              id="self-ctr-ins-exp"
              type="date"
              value={form.insurance_expires_at}
              onChange={(e) => setForm({ ...form, insurance_expires_at: e.target.value })}
            />
          </div>
        </div>

        <div className="row" style={{ marginBottom: '.85rem' }}>
          <div className="field" style={{ flex: 1, minWidth: '160px' }}>
            <label htmlFor="self-ctr-bond">Bond Amount</label>
            <input
              id="self-ctr-bond"
              placeholder="e.g. $25,000"
              value={form.bond_amount}
              onChange={(e) => setForm({ ...form, bond_amount: e.target.value })}
            />
          </div>
          <div className="field" style={{ flex: 1, minWidth: '160px' }}>
            <label htmlFor="self-ctr-bond-exp">Bond Expires</label>
            <input
              id="self-ctr-bond-exp"
              type="date"
              value={form.bond_expires_at}
              onChange={(e) => setForm({ ...form, bond_expires_at: e.target.value })}
            />
          </div>
        </div>

        <div className="actions">
          <button type="submit" className="btn primary" disabled={saving}>
            {saving ? 'Saving…' : (contractor ? 'Save Registration Updates' : 'Submit Contractor Registration')}
          </button>
          {contractor && (
            <label className="btn" style={{ cursor: uploadingCoi ? 'wait' : 'pointer', marginBottom: 0 }}>
              {uploadingCoi ? 'Uploading COI…' : (contractor.coi_on_file ? 'Upload New COI' : 'Upload COI')}
              <input
                type="file"
                accept=".pdf,.png,.jpg,.jpeg"
                className="sr-only"
                disabled={uploadingCoi}
                onChange={handleCoiUpload}
              />
            </label>
          )}
        </div>
      </form>

      {contractor?.coi_on_file && (
        <p className="muted" style={{ marginTop: '.65rem', marginBottom: 0, fontSize: '.84rem' }}>
          Current COI on file: <strong>{contractor.coi_filename}</strong>
        </p>
      )}
    </div>
  );
}
