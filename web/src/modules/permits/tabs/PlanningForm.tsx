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

import { useWatch } from 'react-hook-form';
import { api, missingError } from '../../../core/api.js';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import { openedParts } from '../../../core/openedText.js';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import DeadlineFields from './DeadlineFields.jsx';
import HearingFields from './HearingFields.jsx';
import { buildPlanForm } from './planForm.js';
import type { PermitDetail } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

const FIELD_IDS = {
  complete_date: 'permitplanningtab-application-complete-date-st',
  zoning_district: 'permitplanningtab-zoning-district',
  neighbor_notice_sent_date: 'permitplanningtab-abutting-neighbor-notice-sen',
  planning_commission_date: 'permitplanningtab-planning-commission-date',
  public_hearing_date: 'permitplanningtab-public-hearing-date',
  council_hearing_date: 'permitplanningtab-city-council-action-date',
  extension_notice_date: 'permitplanningtab-extension-notice-date',
  extended_60_days: 'permitplanningtab-extended',
  decision_days: 'permitplanningtab-decision-days',
  decision_days_extended: 'permitplanningtab-decision-days-extended',
  hearing_time: 'permitplanningtab-hearing-time',
  conditions_of_approval: 'permitplanningtab-conditions-of-approval-findi',
  name: 'permitplanningtab-owner-name',
  address: 'permitplanningtab-mailing-address',
  parcel_id: 'permitplanningtab-parcel-id',
};

/** The planning case, as staff fill it in. */
export default function PlanningForm({ permit, onUpdated }: { permit: PermitDetail; onUpdated: (permit: PermitDetail) => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: buildPlanForm(permit),
    record: permit.id,
    send: (_, { changes, opened }) => api<PermitDetailOut>(`/api/permits/${permit.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ planning_data: changes }),
      opened: openedParts('planning_data', changes, opened),
    }),
    done: (updated) => {
      onUpdated(updated);
      showToast('Planning & Zoning details saved', 'ok');
    },
  });
  const owners = useWatch({ control: form.control, name: 'abutting_owners' });
  // A neighbor goes on the list above, which is saved with the rest.
  const neighbor = useAppForm({
    values: { name: '', address: '', parcel_id: '' },
    record: permit.id,
    blankAfter: true,
    send: async (values) => {
      form.setError(null);
      if (!values.name.trim() && !values.address.trim()) {
        form.setError(missingError('name'));
        return NOT_SENT;
      }
      form.set('abutting_owners', [...form.getValues().abutting_owners, values]);
      return values;
    },
  });
  return (
    <Form of={form} fields={FIELD_IDS}>
      <div className="row form-row">
        <div className="field field-grow">
          <label htmlFor="permitplanningtab-application-complete-date-st">Application Complete Date (Starts the Days to Decide)</label>
          <input id="permitplanningtab-application-complete-date-st" type="date" {...form.register('complete_date')} />
        </div>
        <div className="field field-grow">
          <label htmlFor="permitplanningtab-zoning-district">Zoning District</label>
          <input id="permitplanningtab-zoning-district" placeholder="e.g. R-1 Shoreland Residential" {...form.register('zoning_district')} />
        </div>
        <div className="field field-grow">
          <label htmlFor="permitplanningtab-abutting-neighbor-notice-sen">Abutting Neighbor Notice Sent</label>
          <input id="permitplanningtab-abutting-neighbor-notice-sen" type="date" {...form.register('neighbor_notice_sent_date')} />
        </div>
      </div>

      <div className="row form-row">
        <div className="field field-grow">
          <label htmlFor="permitplanningtab-planning-commission-date">Planning Commission Date</label>
          <input id="permitplanningtab-planning-commission-date" type="date" {...form.register('planning_commission_date')} />
        </div>
        <div className="field field-grow">
          <label htmlFor="permitplanningtab-public-hearing-date">Public Hearing Date</label>
          <input id="permitplanningtab-public-hearing-date" type="date" {...form.register('public_hearing_date')} />
        </div>
        <div className="field field-grow">
          <label htmlFor="permitplanningtab-city-council-action-date">City Council Action Date</label>
          <input id="permitplanningtab-city-council-action-date" type="date" {...form.register('council_hearing_date')} />
        </div>
      </div>

      <HearingFields form={form} />

      <DeadlineFields form={form} clock={permit.statutory_clock} />

      <div className="field form-row">
        <label htmlFor="permitplanningtab-conditions-of-approval-findi">Conditions of Approval / Findings</label>
        <textarea id="permitplanningtab-conditions-of-approval-findi"
          rows={3}
          placeholder="Record conditions attached to Variance, CUP, or Site Plan approval..."
          {...form.register('conditions_of_approval')}
        />
      </div>

      <div className="subpanel">
        <div className="between card-heading">
          <h3 className="plain-heading">Abutting Property Owners ({owners.length})</h3>
          {(permit.planning_data?.abutting_owners || []).length > 0 && (
            <a className="btn sm" href={`/api/permits/${permit.id}/neighbor-notices-pdf`} target="_blank" rel="noreferrer">
              Download Neighbor Notice Letters PDF
            <span className="sr-only"> (opens in new tab)</span></a>
          )}
        </div>
        {owners.length > 0 && (
          <div className="stack-sm gap-below-sm">
            {owners.map((ow, idx) => (
              <div key={idx} className="between panel box-pad-sm">
                <span><strong>{ow.name || 'Owner'}</strong> · {ow.address} {ow.parcel_id ? `(${ow.parcel_id})` : ''}</span>
                <button
                  type="button"
                  className="btn sm danger"
                  aria-label={`Remove abutting owner ${ow.name || ow.address || idx + 1}`}
                  onClick={() => form.set('abutting_owners', owners.filter((_, j) => j !== idx))}
                >
                  ×
                </button>
              </div>
            ))}
          </div>
        )}
        <div className="row">
          <div className="field field-grow">
            <label htmlFor="permitplanningtab-owner-name">Owner Name</label>
            <input id="permitplanningtab-owner-name" placeholder="Neighbor name" {...neighbor.register('name')} />
          </div>
          <div className="field field-wide">
            <label htmlFor="permitplanningtab-mailing-address">Mailing Address</label>
            <input id="permitplanningtab-mailing-address" placeholder="Street, City, State ZIP" {...neighbor.register('address')} />
          </div>
          <div className="field field-grow">
            <label htmlFor="permitplanningtab-parcel-id">Parcel ID</label>
            <input id="permitplanningtab-parcel-id" placeholder="Optional" {...neighbor.register('parcel_id')} />
          </div>
          <button type="button" className="btn sm" onClick={() => neighbor.submit()}>+ Add Neighbor</button>
        </div>
      </div>

      <BusyButton type="submit" className="btn primary" busy={form.busy}>Save Planning &amp; Zoning</BusyButton>
    </Form>
  );
}
