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

import React, { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from 'react';
import { api } from '../../core/api.js';
import { amountError } from '../../core/amountFields.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { useToast } from '../../core/toast.jsx';
import { useRecordForm } from '../../core/recordForm.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import ContractorProfileFields from './ContractorProfileFields.jsx';
import ContractorRegistrationStatus from './ContractorRegistrationStatus.jsx';
import type { ContractorProfileForm, ContractorRegistration } from './types.js';
import { UPLOAD_TYPES } from '../../core/uploadTypes.js';
import { inSentence } from '../../core/words.js';

const EMPTY_PROFILE: ContractorProfileForm = {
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

type MineResponse = { contractor?: ContractorRegistration | null } | null;

interface ActionsProps {
  contractor: ContractorRegistration | null;
  saving: boolean;
  uploadingCoi: boolean;
  onCoiUpload: (e: ChangeEvent<HTMLInputElement>) => void;
}

/** Saving the registration and sending a new certificate. */
function ProfileActions({ contractor, saving, uploadingCoi, onCoiUpload }: ActionsProps) {
  return (
    <div className="actions">
      <BusyButton type="submit" className="btn primary" busy={saving}>
        {saving ? 'Saving…' : (contractor ? 'Save Registration Updates' : 'Submit Contractor Registration')}
      </BusyButton>
      {contractor && (
        <label className="btn" style={{ cursor: uploadingCoi ? 'wait' : 'pointer', marginBottom: 0 }}>
          {uploadingCoi ? 'Uploading COI…' : (contractor.coi_on_file ? 'Upload New COI' : 'Upload COI')}
          <input
            type="file"
            accept={UPLOAD_TYPES.contractorInsurance}
            className="sr-only"
            aria-disabled={uploadingCoi || undefined}
            onChange={(e) => { if (!uploadingCoi) onCoiUpload(e); }}
          />
        </label>
      )}
    </div>
  );
}

export default function ContractorProfileCard({ userEmail = '' }: { userEmail?: string }) {
  const showToast = useToast();
  const [saveError, setSaveError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [contractor, setContractor] = useState<ContractorRegistration | null>(null);
  const [saving, setSaving] = useState(false);
  const [uploadingCoi, setUploadingCoi] = useState(false);

  const record = useRecordForm(contractor?.id ?? null, {
    ...Object.fromEntries((Object.entries(EMPTY_PROFILE) as [keyof ContractorProfileForm, string][]).map( // EMPTY_PROFILE's own keys
      ([k, empty]) => [k, contractor?.[k] || empty])),
    email: contractor?.email || userEmail || '',
  } as ContractorProfileForm); // fromEntries forgets the names; EMPTY_PROFILE has every one
  const { form, setForm } = record;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api<MineResponse>('/api/permits/contractors/mine');
      const c = res?.contractor || null;
      setContractor(c);
    } catch (err) {
      showToast((err as Error).message || 'Could not load contractor registration', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    load();
  }, [load]);

  // The form offers a trade and an email address where the registration has none.
  const openedProfile = () => Object.fromEntries(Object.entries(record.opened()).map(
    ([name, value]) => [name, contractor![name as keyof ContractorProfileForm] ? value : '']));

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    setSaveError(null);
    const wrong = amountError({ bond_amount: form.bond_amount });
    if (wrong) {
      setSaveError(wrong);
      return;
    }
    setSaving(true);
    try {
      const res = contractor
        ? await api<MineResponse>('/api/permits/contractors/mine', { method: 'PATCH', body: JSON.stringify(record.changes()), opened: openedProfile() })
        : await api<MineResponse>('/api/permits/contractors/mine', { method: 'POST', body: JSON.stringify(form) });
      const next = res?.contractor || null;
      record.markSaved();
      setContractor(next);
      showToast(
        contractor
          ? (next?.status === 'pending' ? 'Registration updated and sent for staff review' : 'Contact details updated')
          : 'Contractor registration submitted for staff review. Next, upload your Certificate of Insurance.',
        'ok',
      );
    } catch (err) {
      setSaveError(err);
    } finally {
      setSaving(false);
    }
  };

  const [coiError, setCoiError] = useState<unknown>(null);
  const handleCoiUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file || !contractor) return;
    setCoiError(null);
    setUploadingCoi(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await api<MineResponse>('/api/permits/contractors/mine/coi', { method: 'POST', body: fd });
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
        <h2 className="flush-top">My Contractor Registration</h2>
        <LoadingSkeleton variant="table" label="Loading contractor profile…" />
      </div>
    );
  }

  // The server refuses changes and uploads for these, so neither is offered.
  const locked = contractor?.status === 'suspended' || contractor?.status === 'revoked';

  return (
    <div className="card">
      <ContractorRegistrationStatus contractor={contractor} />
      {locked && (
        <p id="self-ctr-locked" className="box-warn box-pad-sm gap-below text-warn">
          Your registration is {inSentence('contractor_status', contractor.status)}, so it cannot be changed or given new documents online. Contact City Hall for reinstatement.
        </p>
      )}

      <form onSubmit={handleSave}>
        <FormError error={saveError} fields={{ business_name: 'self-ctr-biz', license_number: 'self-ctr-lic', license_type: 'self-ctr-type', contact_name: 'self-ctr-contact', email: 'self-ctr-email', phone: 'self-ctr-phone', address: 'self-ctr-addr', license_expires_at: 'self-ctr-lic-exp', insurance_carrier: 'self-ctr-ins-carrier', insurance_policy_no: 'self-ctr-ins-pol', insurance_expires_at: 'self-ctr-ins-exp', bond_amount: 'self-ctr-bond', bond_expires_at: 'self-ctr-bond-exp' }} />
        <fieldset className="form-section" disabled={locked} aria-describedby={locked ? 'self-ctr-locked' : undefined}>
          <legend className="sr-only">Registration details</legend>
          <ContractorProfileFields form={form} setForm={setForm} userEmail={userEmail} />
        </fieldset>

        {!locked && (
          <ProfileActions contractor={contractor} saving={saving} uploadingCoi={uploadingCoi} onCoiUpload={handleCoiUpload} />
        )}
      </form>
      <FormError error={coiError} />

      {contractor?.coi_on_file && (
        <p className="muted small-text gap-above flush-bottom">
          Current COI on file: <strong>{contractor.coi_filename}</strong>
        </p>
      )}
    </div>
  );
}
