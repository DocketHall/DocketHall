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
import type { ContractorCheck } from '../detailTypes.js';
import type { ApplicationForm } from './application.js';
import type { Labels } from './applicationLabels.js';

export default function ManualContractorFields({ form, isReq, labels, canPick, contractorCheck, onLicenseLeft }: {
  form: ApplicationForm; isReq: (field: string) => boolean; labels: Labels;
  /** The city has a list to choose from. */
  canPick: boolean;
  contractorCheck: ContractorCheck | null; onLicenseLeft: (license: string) => void;
}) {
  return (
    <>
      {canPick && (
        <div>
          <button
            type="button"
            className="link-btn"
            onClick={() => {
              form.set('manual_contractor', false);
              form.set('contractor_id', '');
              form.set('contractor_name', '');
              form.set('contractor_license', '');
            }}
          >
            &larr; Pick from registered contractors
          </button>
        </div>
      )}
      <div className="field-row">
        <Field label={isReq('contractor_name') ? labels.contractor_name : `${labels.contractor_name} (if applicable)`} required={isReq('contractor_name')}>
          <input id="perm-contractor" maxLength={500} {...form.register('contractor_name')} />
        </Field>
        <Field label={labels.contractor_license} required={isReq('contractor_license')}>
          <input
            id="perm-license"
            maxLength={500}
            placeholder="e.g. MN-GC-40821"
            {...form.register('contractor_license', { onBlur: (e) => onLicenseLeft(e.target.value) })}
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
