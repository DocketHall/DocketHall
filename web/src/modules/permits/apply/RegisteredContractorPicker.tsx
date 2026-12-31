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

import Field from '../../../core/Field.jsx';
import { formatDateOnly } from '../../../core/api.js';
import type { ContractorCheck, RegisteredContractor } from '../detailTypes.js';
import type { Application, ApplicationForm } from './application.js';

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

export default function RegisteredContractorPicker({ form, answers, isReq, registeredContractors, contractorCheck }: {
  form: ApplicationForm; answers: Application; isReq: (field: string) => boolean;
  registeredContractors: RegisteredContractor[]; contractorCheck: ContractorCheck | null;
}) {
  const pick = (id: string) => {
    form.set('contractor_id', id);
    const match = registeredContractors.find((c) => String(c.id) === id);
    if (id && !match) return;
    form.set('contractor_name', match?.business_name || '');
    form.set('contractor_license', match?.license_number || '');
  };

  return (
    <>
      <Field label="Select Registered Contractor" required={isReq('contractor_name') || isReq('contractor_license')}>
        <select id="perm-contractor-select" name="contractor_id" value={answers.contractor_id} onChange={(e) => pick(e.target.value)}>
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
            form.set('manual_contractor', true);
            form.set('contractor_id', '');
          }}
        >
          Contractor not listed? Enter manually
        </button>
      </div>
      <SelectedContractor id={answers.contractor_id} name={answers.contractor_name} license={answers.contractor_license} check={contractorCheck} />
    </>
  );
}
