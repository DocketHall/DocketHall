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

import { useState, type ChangeEvent } from 'react';
import { api } from '../../core/api.js';
import { amountError } from '../../core/amountFields.js';
import LoadError from '../../core/LoadError.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { useToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import { useAppForm } from '../../core/form.js';
import Form from '../../core/Form.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import ContractorProfileFields from './ContractorProfileFields.jsx';
import ContractorRegistrationStatus from './ContractorRegistrationStatus.jsx';
import type { ContractorProfileForm, ContractorRegistration } from './types.js';
import { FileButton } from '../../core/FileInput.jsx';
import { inSentence } from '../../core/words.js';
import type { MyContractorOut } from '../../core/apiTypes/index.js';

const MINE = '/api/permits/contractors/mine';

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

const FIELD_IDS = {
  business_name: 'self-ctr-biz',
  license_number: 'self-ctr-lic',
  license_type: 'self-ctr-type',
  contact_name: 'self-ctr-contact',
  email: 'self-ctr-email',
  phone: 'self-ctr-phone',
  address: 'self-ctr-addr',
  license_expires_at: 'self-ctr-lic-exp',
  insurance_carrier: 'self-ctr-ins-carrier',
  insurance_policy_no: 'self-ctr-ins-pol',
  insurance_expires_at: 'self-ctr-ins-exp',
  bond_amount: 'self-ctr-bond',
  bond_expires_at: 'self-ctr-bond-exp',
};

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
        <FileButton
          className="btn"
          kind="contractor_insurance"
          busy={uploadingCoi}
          onChange={onCoiUpload}
        >
          {uploadingCoi ? 'Uploading COI…' : (contractor.coi_on_file ? 'Upload New COI' : 'Upload COI')}
        </FileButton>
      )}
    </div>
  );
}

/** The registration of the signed-in contractor, or the form to register. Rendered once it is known which. */
function RegistrationForm({ contractor, userEmail, onAnswer }: {
  contractor: ContractorRegistration | null; userEmail: string; onAnswer: (answer: MyContractorOut) => void;
}) {
  const showToast = useToast();
  const form = useAppForm({
    // The form offers a trade and an email address where the registration has none.
    values: {
      ...Object.fromEntries((Object.entries(EMPTY_PROFILE) as [keyof ContractorProfileForm, string][]).map( // EMPTY_PROFILE's own keys
        ([k, empty]) => [k, contractor?.[k] || empty])),
      email: contractor?.email || userEmail || '',
    } as ContractorProfileForm, // fromEntries forgets the names; EMPTY_PROFILE has every one
    record: contractor?.id,
    send: async (values, { changes, opened }) => {
      const wrong = amountError({ bond_amount: values.bond_amount });
      if (wrong) throw wrong;
      if (!contractor) return api<MyContractorOut>(MINE, { method: 'POST', body: JSON.stringify(values) });
      const held = Object.fromEntries(Object.entries(opened).map(([name, value]) => [name, contractor[name as keyof ContractorProfileForm] ? value : '']));
      return api<MyContractorOut>(MINE, { method: 'PATCH', body: JSON.stringify(changes), opened: held });
    },
    done: (answer) => {
      onAnswer(answer);
      showToast(
        contractor
          ? (answer?.contractor?.status === 'pending' ? 'Registration updated and sent for staff review' : 'Contact details updated')
          : 'Contractor registration submitted for staff review. Next, upload your Certificate of Insurance.',
        'ok',
      );
    },
  });

  const [coiError, setCoiError] = useState<unknown>(null);
  const [uploadingCoi, setUploadingCoi] = useState(false);
  const handleCoiUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file || !contractor) return;
    setCoiError(null);
    setUploadingCoi(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await api<MyContractorOut>(`${MINE}/coi`, { method: 'POST', body: fd });
      onAnswer(res);
      showToast('Certificate of Insurance uploaded and sent for staff verification', 'ok');
    } catch (err) {
      setCoiError(err);
    } finally {
      setUploadingCoi(false);
    }
  };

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

      <Form of={form} fields={FIELD_IDS}>
        <fieldset className="form-section" disabled={locked} aria-describedby={locked ? 'self-ctr-locked' : undefined}>
          <legend className="sr-only">Registration details</legend>
          <ContractorProfileFields form={form} userEmail={userEmail} />
        </fieldset>

        {!locked && (
          <ProfileActions contractor={contractor} saving={form.busy} uploadingCoi={uploadingCoi} onCoiUpload={handleCoiUpload} />
        )}
      </Form>
      <FormError error={coiError} />

      {contractor?.coi_on_file && (
        <p className="muted small-text gap-above flush-bottom">
          Current COI on file: <strong>{contractor.coi_filename}</strong>
        </p>
      )}
    </div>
  );
}

export default function ContractorProfileCard({ userEmail = '' }: { userEmail?: string }) {
  const mine = useApi<MyContractorOut>(MINE, { fallback: 'Could not load contractor registration' });

  if (mine.loading) {
    return (
      <div className="card">
        <h2 className="flush-top">My Contractor Registration</h2>
        <LoadingSkeleton variant="table" label="Loading contractor profile…" />
      </div>
    );
  }

  // An empty form would ask somebody who is registered to register again.
  if (!mine.data) {
    return (
      <div className="card">
        <h2 className="flush-top">My Contractor Registration</h2>
        <LoadError message={mine.error} onRetry={mine.reload} />
      </div>
    );
  }

  return <RegistrationForm contractor={mine.data.contractor ?? null} userEmail={userEmail} onAnswer={(answer) => mine.change(() => answer)} />;
}
