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

function SelectedContractor({ id, name, license, check }) {
  if (!id) return null;
  return (
    <div
      className="u-mt-50 u-p-p55rem-p75rem u-border-1px-solid-border u-bg-slate-50 u-fs-85"
    >
      <div>
        <strong>{name}</strong> &middot; License <code>{license}</code>
      </div>
      {check?.matched && check.compliant && (
        <div className="u-fs-80 u-text-green-700 u-mt-3px">
          Verified Active (COI Exp: {formatDateOnly(check.contractor?.insurance_expires_at, 'On file')}
          {check.contractor?.coi_on_file ? ' · COI Document Linked' : ''})
        </div>
      )}
      {check?.matched && !check.compliant && (
        <div className="u-fs-80 u-text-amber-700 u-mt-3px u-fw-600">
          Compliance Warning (must be resolved before permit issuance): {check.issues.join('; ')}
        </div>
      )}
    </div>
  );
}

export default function RegisteredContractorPicker({ form, isReq, seqRef, contractorsOn }) {
  const {
    contractorId, contractorName, contractorLicense, contractorCheck, registeredContractors,
    setContractorId, setContractorName, setContractorLicense, setContractorCheck, setManualContractor,
  } = form;

  const pick = async (val) => {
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
    const res = contractorsOn && await api(`/api/permits/contractors/check?contractor_id=${encodeURIComponent(val)}`).catch(() => null);
    if (seq === seqRef.current) setContractorCheck(res);
  };

  return (
    <>
      <Field label="Select Registered Contractor" required={isReq('contractor_name') || isReq('contractor_license')}>
        <select id="perm-contractor-select" name="contractor_id" value={contractorId} onChange={(e) => pick(e.target.value)}>
          <option value="">— Choose a registered contractor —</option>
          {registeredContractors.map((c) => (
            <option key={c.id} value={String(c.id)}>
              {c.business_name} ({c.license_number}){c.coi_on_file ? ' · COI on File' : ''}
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
