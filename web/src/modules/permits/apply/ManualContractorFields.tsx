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
import { api } from '../../../core/api.js';
import type { MutableRefObject } from 'react';
import type { ApplicationForm } from './useApplicationFields.js';
import type { Labels } from './applicationLabels.js';
import type { ContractorCheckOut } from '../../../core/apiTypes/index.js';

export default function ManualContractorFields({ form, isReq, labels, seqRef, contractorsOn }: {
  form: ApplicationForm; isReq: (field: string) => boolean; labels: Labels; seqRef: MutableRefObject<number>; contractorsOn: boolean;
}) {
  const {
    contractorName, contractorLicense, contractorCheck, registeredContractors,
    setContractorId, setContractorName, setContractorLicense, setContractorCheck, setManualContractor,
  } = form;

  const checkLicense = async (value: string) => {
    const typed = value.trim();
    if (!typed) return;
    const seq = ++seqRef.current;
    const res = contractorsOn && await api<ContractorCheckOut>(`/api/permits/contractors/check?license=${encodeURIComponent(typed)}`).catch(() => null);
    if (seq === seqRef.current) setContractorCheck(res || null);
  };

  return (
    <>
      {registeredContractors.length > 0 && (
        <div>
          <button
            type="button"
            className="link-btn"
           
            onClick={() => {
              setManualContractor(false);
              setContractorId('');
              setContractorName('');
              setContractorLicense('');
              setContractorCheck(null);
            }}
          >
            &larr; Pick from registered contractors
          </button>
        </div>
      )}
      <div className="field-row">
        <Field label={isReq('contractor_name') ? labels.contractor_name : `${labels.contractor_name} (if applicable)`} required={isReq('contractor_name')}>
          <input id="perm-contractor" name="contractor_name" maxLength={500} value={contractorName} onChange={(e) => setContractorName(e.target.value)} />
        </Field>
        <Field label={labels.contractor_license} required={isReq('contractor_license')}>
          <input
            id="perm-license"
            name="contractor_license"
            maxLength={500}
            placeholder="e.g. MN-GC-40821"
            value={contractorLicense}
            onChange={(e) => {
              seqRef.current += 1;
              setContractorCheck(null);
              setContractorLicense(e.target.value);
            }}
            onBlur={(e) => checkLicense(e.target.value)}
          />
        </Field>
      </div>
      {contractorCheck?.matched && !contractorCheck.compliant && (
        <div role="status" className="help-text text-warn strong">
          Compliance Warning (must be resolved before permit issuance): {contractorCheck.issues.join('; ')}
        </div>
      )}
    </>
  );
}
