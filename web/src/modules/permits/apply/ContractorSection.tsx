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
import type { MutableRefObject } from 'react';
import type { ApplicationForm } from './useApplicationFields.js';
import type { Labels } from './applicationLabels.js';

function PerformedByToggle({ form, defaultName }: { form: ApplicationForm; defaultName: string }) {
  const {
    performedBy, applicantName,
    setPerformedBy, setOwnerName, setContractorId, setContractorName, setContractorLicense, setContractorCheck,
  } = form;
  return (
    <div className="actions" role="group" aria-labelledby="perm-performed-by">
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

export default function ContractorSection({ form, isReq, labels, defaultName, seqRef, contractorsOn }: {
  form: ApplicationForm; isReq: (field: string) => boolean; labels: Labels; defaultName: string;
  seqRef: MutableRefObject<number>; contractorsOn: boolean;
}) {
  const { performedBy, registeredContractors, manualContractor } = form;
  const fields = { form, isReq, labels, seqRef, contractorsOn };
  return (
    <>
      {!isReq('contractor_name') && !isReq('contractor_license') && (
        <div className="field">
          <span className="field-label" id="perm-performed-by">Who will do the work?</span>
          <PerformedByToggle form={form} defaultName={defaultName} />
        </div>
      )}

      {performedBy === 'contractor' && (
        registeredContractors.length > 0 && !manualContractor
          ? <RegisteredContractorPicker {...fields} />
          : <ManualContractorFields {...fields} />
      )}
    </>
  );
}
