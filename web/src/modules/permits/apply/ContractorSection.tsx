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

import ManualContractorFields from './ManualContractorFields.jsx';
import RegisteredContractorPicker from './RegisteredContractorPicker.jsx';
import type { ContractorCheck, RegisteredContractor } from '../detailTypes.js';
import type { Application, ApplicationForm } from './application.js';
import type { Labels } from './applicationLabels.js';

function PerformedByToggle({ form, performedBy, defaultName }: { form: ApplicationForm; performedBy: string; defaultName: string }) {
  const byOwner = () => {
    const { owner_name, applicant_name } = form.getValues();
    form.set('performed_by', 'owner');
    form.set('owner_name', owner_name.trim() || applicant_name.trim() || defaultName);
    form.set('contractor_id', '');
    form.set('contractor_name', '');
    form.set('contractor_license', '');
  };
  return (
    <div className="actions" role="group" aria-labelledby="perm-performed-by">
      <button aria-pressed={performedBy === 'contractor'}
        type="button"
        className={`btn sm${performedBy === 'contractor' ? ' primary' : ''}`}
        onClick={() => form.set('performed_by', 'contractor')}
      >
        Performed by Contractor
      </button>
      <button aria-pressed={performedBy === 'owner'}
        type="button"
        className={`btn sm${performedBy === 'owner' ? ' primary' : ''}`}
        onClick={byOwner}
      >
        Owner / Self-Performed
      </button>
    </div>
  );
}

export default function ContractorSection({ form, answers, isReq, labels, defaultName, registeredContractors, contractorCheck, onLicenseLeft }: {
  form: ApplicationForm; answers: Application; isReq: (field: string) => boolean; labels: Labels; defaultName: string;
  registeredContractors: RegisteredContractor[]; contractorCheck: ContractorCheck | null; onLicenseLeft: (license: string) => void;
}) {
  const { performed_by: performedBy, manual_contractor: manual } = answers;
  return (
    <>
      {!isReq('contractor_name') && !isReq('contractor_license') && (
        <div className="field">
          <span className="field-label" id="perm-performed-by">Who will do the work?</span>
          <PerformedByToggle form={form} performedBy={performedBy} defaultName={defaultName} />
        </div>
      )}

      {performedBy === 'contractor' && (
        registeredContractors.length > 0 && !manual
          ? <RegisteredContractorPicker form={form} answers={answers} isReq={isReq} registeredContractors={registeredContractors} contractorCheck={contractorCheck} />
          : <ManualContractorFields form={form} isReq={isReq} labels={labels} canPick={registeredContractors.length > 0} contractorCheck={contractorCheck} onLicenseLeft={onLicenseLeft} />
      )}
    </>
  );
}
