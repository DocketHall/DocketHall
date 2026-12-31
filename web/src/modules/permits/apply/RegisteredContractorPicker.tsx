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

import React from 'react';
import Field from '../../../core/Field.jsx';
import { api, formatDateOnly } from '../../../core/api.js';
import type { MutableRefObject } from 'react';
import type { ContractorCheck } from '../detailTypes.js';
import type { ApplicationForm } from './useApplicationFields.js';
import type { Labels } from './applicationLabels.js';
import type { ContractorCheckOut } from '../../../core/apiTypes/index.js';

function SelectedContractor({ id, name, license, check }: {
  id: string; name: string; license: string; check: ContractorCheck | null;
}) {
  if (!id) return null;
  // Only staff are sent the expiry date, so a missing one says nothing about a certificate.
  const expires = formatDateOnly(check?.contractor?.insurance_expires_at);
  const certificate = [expires && `COI Exp: ${expires}`, check?.contractor?.coi_on_file && 'COI on File']
    .filter(Boolean).join(' · ');
  return (
    <div
      className="surface small-text box-pad-sm gap-above-sm"
    >
      <div>
        <strong>{name}</strong> &middot; License <code>{license}</code>
      </div>
      {check?.matched && check.compliant && (
        <div className="help-text text-success">
          Verified Active{certificate && ` (${certificate})`}
        </div>
      )}
      {check?.matched && !check.compliant && (
        <div className="help-text text-warn strong">
          Compliance Warning (must be resolved before permit issuance): {check.issues.join('; ')}
        </div>
      )}
    </div>
  );
}

export default function RegisteredContractorPicker({ form, isReq, seqRef, contractorsOn }: {
  form: ApplicationForm; isReq: (field: string) => boolean; labels?: Labels; seqRef: MutableRefObject<number>; contractorsOn: boolean;
}) {
  const {
    contractorId, contractorName, contractorLicense, contractorCheck, registeredContractors,
    setContractorId, setContractorName, setContractorLicense, setContractorCheck, setManualContractor,
  } = form;

  const pick = async (val: string) => {
    setContractorId(val);
    setContractorCheck(null);
    if (!val) {
      seqRef.current += 1;
      setContractorName('');
      setContractorLicense('');
      setContractorCheck(null);
      return;
    }
    const match = registeredContractors.find((c) => String(c.id) === val);
    if (match) {
      setContractorName(match.business_name || '');
      setContractorLicense(match.license_number || '');
    }
    const seq = ++seqRef.current;
    const res = contractorsOn && await api<ContractorCheckOut>(`/api/permits/contractors/check?contractor_id=${encodeURIComponent(val)}`).catch(() => null);
    if (seq === seqRef.current) setContractorCheck(res || null);
  };

  return (
    <>
      <Field label="Select Registered Contractor" required={isReq('contractor_name') || isReq('contractor_license')}>
        <select id="perm-contractor-select" name="contractor_id" value={contractorId} onChange={(e) => pick(e.target.value)}>
          <option value="">— Choose a registered contractor —</option>
          {registeredContractors.map((c) => (
            <option key={c.id} value={String(c.id)} disabled={c.insurance_expired}>
              {c.business_name} ({c.license_number}){c.insurance_expired ? ' · Insurance expired' : c.coi_on_file ? ' · COI on File' : ''}
            </option>
          ))}
        </select>
      </Field>
      <div>
        <button
          type="button"
          className="link-btn"
          onClick={() => {
            setManualContractor(true);
            setContractorId('');
            setContractorCheck(null);
          }}
        >
          Contractor not listed? Enter manually
        </button>
      </div>
      <SelectedContractor id={contractorId} name={contractorName} license={contractorLicense} check={contractorCheck} />
    </>
  );
}
