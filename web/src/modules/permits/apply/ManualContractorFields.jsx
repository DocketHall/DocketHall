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
import { api } from '../../../core/api.js';

export default function ManualContractorFields({ form, isReq, seqRef, contractorsOn }) {
  const {
    contractorName, contractorLicense, contractorCheck, registeredContractors,
    setContractorId, setContractorName, setContractorLicense, setContractorCheck, setManualContractor,
  } = form;

  const checkLicense = async (value) => {
    const typed = value.trim();
    if (!typed) return;
    const seq = ++seqRef.current;
    const res = contractorsOn && await api(`/api/permits/contractors/check?license=${encodeURIComponent(typed)}`).catch(() => null);
    if (seq === seqRef.current) setContractorCheck(res);
  };

  return (
    <>
      {registeredContractors.length > 0 && (
        <div style={{ marginBottom: '.4rem' }}>
          <button
            type="button"
            className="link-btn"
            style={{ fontSize: '.82rem' }}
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
      <div className="row">
        <div className="field" style={{ flex: 1, minWidth: '200px' }}>
          <label htmlFor="perm-contractor">Contractor Name{isReq('contractor_name') ? ' (required)' : ' (if applicable)'}</label>
          <input id="perm-contractor" required={isReq('contractor_name')} value={contractorName} onChange={(e) => setContractorName(e.target.value)} />
        </div>
        <div className="field" style={{ flex: 1, minWidth: '180px' }}>
          <label htmlFor="perm-license">Contractor State License #{isReq('contractor_license') ? ' (required)' : ''}</label>
          <input
            id="perm-license"
            required={isReq('contractor_license')}
            placeholder="e.g. MN-GC-40821"
            value={contractorLicense}
            onChange={(e) => {
              seqRef.current += 1;
              setContractorCheck(null);
              setContractorLicense(e.target.value);
            }}
            onBlur={(e) => checkLicense(e.target.value)}
          />
        </div>
      </div>
      {contractorCheck?.matched && !contractorCheck.compliant && (
        <div role="status" style={{ fontSize: '.8rem', color: 'var(--cd-amber-800)', marginTop: 3, fontWeight: 600 }}>
          Compliance Warning (must be resolved before permit issuance): {contractorCheck.issues.join('; ')}
        </div>
      )}
    </>
  );
}
