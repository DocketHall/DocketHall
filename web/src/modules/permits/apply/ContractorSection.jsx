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
import ManualContractorFields from './ManualContractorFields.jsx';
import RegisteredContractorPicker from './RegisteredContractorPicker.jsx';

function PerformedByToggle({ form, defaultName }) {
  const {
    performedBy, applicantName,
    setPerformedBy, setOwnerName, setContractorId, setContractorName, setContractorLicense, setContractorCheck,
  } = form;
  return (
    <div className="actions" role="group" aria-label="Work performed by" style={{ marginBottom: '.65rem' }}>
      <button aria-pressed={performedBy === 'contractor'}
        type="button"
        className={`btn sm${performedBy === 'contractor' ? ' primary' : ''}`}
        onClick={() => setPerformedBy('contractor')}
      >
        Performed by Contractor
      </button>
      <button aria-pressed={performedBy === 'owner'}
        type="button"
        className={`btn sm${performedBy === 'owner' ? ' primary' : ''}`}
        onClick={() => {
          setPerformedBy('owner');
          setOwnerName(prev => prev.trim() || applicantName.trim() || defaultName);
          setContractorId('');
          setContractorName('');
          setContractorLicense('');
          setContractorCheck(null);
        }}
      >
        Owner / Self-Performed
      </button>
    </div>
  );
}

export default function ContractorSection({ form, isReq, defaultName, seqRef, contractorsOn }) {
  const { performedBy, registeredContractors, manualContractor } = form;
  const fields = { form, isReq, seqRef, contractorsOn };
  return (
    <>
      {!isReq('contractor_name') && !isReq('contractor_license') && (
        <PerformedByToggle form={form} defaultName={defaultName} />
      )}

      {performedBy === 'contractor' && (
        <div style={{ marginBottom: '.75rem' }}>
          {registeredContractors.length > 0 && !manualContractor
            ? <RegisteredContractorPicker {...fields} />
            : <ManualContractorFields {...fields} />}
        </div>
      )}
    </>
  );
}
