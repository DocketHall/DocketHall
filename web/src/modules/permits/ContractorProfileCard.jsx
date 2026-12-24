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
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { useToast } from '../../core/toast.jsx';
import { useRecordForm } from '../../core/recordForm.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';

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
  const [saveError, setSaveError] = useState(null);
  const [loading, setLoading] = useState(true);
  const [contractor, setContractor] = useState(null);
  const [saving, setSaving] = useState(false);
  const [uploadingCoi, setUploadingCoi] = useState(false);

  const record = useRecordForm(contractor?.id ?? null, {
    ...Object.fromEntries(Object.entries(EMPTY_PROFILE).map(([k, empty]) => [k, contractor?.[k] || empty])),
    email: contractor?.email || userEmail || '',
  });
  const { form, setForm } = record;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api('/api/permits/contractors/mine');
      const c = res?.contractor || null;
      setContractor(c);
    } catch (err) {
      showToast(err.message || 'Could not load contractor registration', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    load();
  }, [load]);

  const handleSave = async (e) => {
    e.preventDefault();
    setSaveError(null);
    setSaving(true);
    try {
      const res = contractor
        ? await api('/api/permits/contractors/mine', { method: 'PATCH', body: JSON.stringify(record.changes()) })
        : await api('/api/permits/contractors/mine', { method: 'POST', body: JSON.stringify(form) });
      const next = res?.contractor || null;
      record.markSaved();
      setContractor(next);
      showToast(
        contractor
          ? (next?.status === 'pending' ? 'Registration updated and sent for staff review' : 'Contact details updated')
          : 'Contractor registration submitted for staff review',
        'ok',
      );
    } catch (err) {
      setSaveError(err);
    } finally {
      setSaving(false);
    }
  };

  const [coiError, setCoiError] = useState(null);
  const handleCoiUpload = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file || !contractor) return;
    setCoiError(null);
    setUploadingCoi(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await api('/api/permits/contractors/mine/coi', { method: 'POST', body: fd });
      const next = res?.contractor || null;
      setContractor(next);
      showToast('Certificate of Insurance uploaded and sent for staff verification', 'ok');
    } catch (err) {
      setCoiError(err);
    } finally {
      setUploadingCoi(false);
    }
  };

  if (loading) {
    return (
      <div className="card">
        <h2 style={{ marginTop: 0 }}>My Contractor Registration</h2>
        <LoadingSkeleton variant="table" label="Loading contractor profile…" />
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
        <div style={{ marginBottom: '.85rem', padding: '.55rem .75rem', borderRadius: '6px', background: 'var(--cd-amber-50)', border: '1px solid var(--cd-amber-500)', fontSize: '.86rem', color: 'var(--cd-amber-800)' }}>
          Your registration or compliance update is pending staff review.
        </div>
      )}

      {contractor && contractor.compliance_issues?.length > 0 && (
        <div role="alert" style={{ marginBottom: '.85rem', padding: '.55rem .75rem', borderRadius: '6px', background: 'var(--cd-red-50)', border: '1px solid var(--cd-red-200)', fontSize: '.86rem', color: 'var(--cd-red-800)' }}>
          <strong>Compliance Notice:</strong> {contractor.compliance_issues.join('; ')}
        </div>
      )}

      <form onSubmit={handleSave}>
        <FormError error={saveError} fields={{ business_name: 'self-ctr-biz', license_number: 'self-ctr-lic', license_type: 'self-ctr-type', contact_name: 'self-ctr-contact', email: 'self-ctr-email', phone: 'self-ctr-phone', address: 'self-ctr-addr', license_expires_at: 'self-ctr-lic-exp', insurance_carrier: 'self-ctr-ins-carrier', insurance_policy_no: 'self-ctr-ins-pol', insurance_expires_at: 'self-ctr-ins-exp', bond_amount: 'self-ctr-bond', bond_expires_at: 'self-ctr-bond-exp' }} />
        <div className="row" style={{ marginBottom: '.65rem' }}>
          <div className="field" style={{ flex: 1, minWidth: '200px' }}>
            <label htmlFor="self-ctr-biz">Business Name (required)</label>
            <input
              id="self-ctr-biz"
              required
              value={form.business_name}
              onChange={(e) => setForm({ ...form, business_name: e.target.value })}
            />
          </div>
          <div className="field" style={{ flex: 1, minWidth: '180px' }}>
            <label htmlFor="self-ctr-lic">State License # (required)</label>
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
              readOnly
              aria-describedby="self-ctr-email-hint"
              value={form.email}
            />
            <small id="self-ctr-email-hint" className="muted">
              Renewal reminders go here. Only the verified email address of your account can be used.
            </small>
            {userEmail && form.email.toLowerCase() !== userEmail.toLowerCase() && (
              <button type="button" className="btn sm" onClick={() => setForm({ ...form, email: userEmail })}>Use {userEmail}</button>
            )}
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
          <BusyButton type="submit" className="btn primary" busy={saving}>
            {saving ? 'Saving…' : (contractor ? 'Save Registration Updates' : 'Submit Contractor Registration')}
          </BusyButton>
          {contractor && (
            <label className="btn" style={{ cursor: uploadingCoi ? 'wait' : 'pointer', marginBottom: 0 }}>
              {uploadingCoi ? 'Uploading COI…' : (contractor.coi_on_file ? 'Upload New COI' : 'Upload COI')}
              <input
                type="file"
                accept=".pdf,.png,.jpg,.jpeg"
                className="sr-only"
                aria-disabled={uploadingCoi || undefined}
                onChange={(e) => { if (!uploadingCoi) handleCoiUpload(e); }}
              />
            </label>
          )}
        </div>
      </form>
      <FormError error={coiError} />

      {contractor?.coi_on_file && (
        <p className="muted" style={{ marginTop: '.65rem', marginBottom: 0, fontSize: '.84rem' }}>
          Current COI on file: <strong>{contractor.coi_filename}</strong>
        </p>
      )}
    </div>
  );
}
