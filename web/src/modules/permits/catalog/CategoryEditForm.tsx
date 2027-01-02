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
import { amountError } from '../../../core/amountFields.js';
import { api } from '../../../core/api.js';
import Form from '../../../core/Form.jsx';
import Field from '../../../core/Field.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import { useAppForm } from '../../../core/form.js';
import { changedFields } from '../../../core/formFields.js';
import { refresh } from '../../../core/loaded.js';
import { centsToAmount, readCents } from '../../../core/money.js';
import WordOptions from '../../../core/WordOptions.jsx';
import { linesOf } from './lines.js';
import { PERMIT_FIELD_OPTIONS } from './constants.js';
import type { PermitType, ShowToast } from '../detailTypes.js';

/** The settings of a category as the form shows them, with money and days as typed. */
const formOf = (type: PermitType) => ({
  name: type.name || '',
  description: type.description || '',
  kind: type.kind || 'construction',
  expiration_rule: type.expiration_rule || 'none',
  required_fields: Array.isArray(type.required_fields) ? type.required_fields : [],
  pricing_mode: type.pricing_mode || 'quote_required',
  base_fee_cents: type.base_fee_cents != null ? centsToAmount(type.base_fee_cents) : '',
  state_surcharge_cents: centsToAmount(type.state_surcharge_cents || 0),
  auto_issue_on_payment: Boolean(type.auto_issue_on_payment),
  requires_as_built: Boolean(type.requires_as_built),
  as_built_criteria: (type.as_built_criteria || []).join('\n'),
  as_built_requirements_text: type.as_built_requirements_text || '',
  as_built_approver_role: type.as_built_approver_role || 'city_engineer',
  contractor_registration: type.contractor_registration || 'not_needed',
  decision_days: String(type.decision_days ?? ''),
  decision_days_extended: String(type.decision_days_extended ?? ''),
});
type CategoryForm = ReturnType<typeof formOf>;

/** A number of days as typed. The server explains what is not a whole number. */
const readDays = (typed: string) => {
  const text = typed.trim();
  if (!text) return null;
  return /^\d+$/.test(text) ? Number(text) : text;
};

const payloadOf = (form: CategoryForm) => ({
  ...form,
  name: form.name.trim(),
  description: form.description.trim(),
  as_built_criteria: linesOf(form.as_built_criteria),
  as_built_requirements_text: form.as_built_requirements_text.trim(),
  base_fee_cents: readCents(form.base_fee_cents),
  state_surcharge_cents: readCents(form.state_surcharge_cents) || 0,
  decision_days: readDays(form.decision_days),
  decision_days_extended: readDays(form.decision_days_extended),
});

export default function CategoryEditForm({ permitType, showToast, onClose }: { permitType: PermitType; showToast: ShowToast; onClose: () => void }) {
  const form = useAppForm({
    values: formOf(permitType),
    send: async (values, { opened }) => {
      const wrong = amountError({ base_fee_cents: values.base_fee_cents, state_surcharge_cents: values.state_surcharge_cents });
      if (wrong) throw wrong;
      const was = payloadOf(opened);
      await api(`/api/permits/admin/types/${permitType.id}`, { method: 'PATCH', body: JSON.stringify(changedFields(payloadOf(values), was)), opened: was });
    },
    done: async (_, values) => {
      onClose();
      await refresh('/api/permits');
      showToast(`Saved "${values.name.trim()}"`, 'ok');
    },
  });
  const requiresAsBuilt = useWatch({ control: form.control, name: 'requires_as_built' });
  return (
    <Form of={form} className="stack">
      <div className="row">
        <Field label="Category Name" className="field-wide" required>
          <input id="permitcatalogadminpage-category-name" {...form.register('name')} />
        </Field>
        <div className="field field-grow">
          <label htmlFor="permitcatalogadminpage-form-style">Form Style</label>
          <select id="permitcatalogadminpage-form-style" {...form.register('kind')}>
            <option value="construction">Zoning / Construction</option>
            <option value="annual_license">Annual License / Permit</option>
          </select>
        </div>
        <div className="field field-grow">
          <label htmlFor="permitcatalogadminpage-auto-expiration">Auto-Expiration</label>
          <select id="permitcatalogadminpage-auto-expiration" {...form.register('expiration_rule')}>
            <option value="none">No Auto-Expiration</option>
            <option value="calendar_year">Expires Dec 31</option>
            <option value="one_year">Expires +365 Days</option>
          </select>
        </div>
      </div>
      <div className="field">
        <label htmlFor="permitcatalogadminpage-description-optional">Description (optional)</label>
        <input id="permitcatalogadminpage-description-optional" {...form.register('description')} />
      </div>
      <div className="row entry-form">
        <div className="field field-grow">
          <label htmlFor="permitcatalogadminpage-pricing-mode">Pricing Mode</label>
          <select id="permitcatalogadminpage-pricing-mode" {...form.register('pricing_mode')}>
            <option value="quote_required">Quote Required ($0 at submission)</option>
            <option value="fixed_instant">Fixed Instant (seeded upfront)</option>
            <option value="base_plus_review">Base + Review (base upfront, extras later)</option>
            <option value="valuation">By Project Value (valuation brackets)</option>
          </select>
        </div>
        <div className="field field-short">
          <label htmlFor="permitcatalogadminpage-base-fee">Base Fee ($)</label>
          <input id="permitcatalogadminpage-base-fee" inputMode="decimal" placeholder="150.00" {...form.register('base_fee_cents')} />
        </div>
        <div className="field field-short">
          <label htmlFor="permitcatalogadminpage-state-surcharge">State Surcharge ($)</label>
          <input id="permitcatalogadminpage-state-surcharge" inputMode="decimal" placeholder="1.00" {...form.register('state_surcharge_cents')} />
        </div>
        <label className="check-label">
          <input type="checkbox" {...form.register('auto_issue_on_payment')} />
          <span>Auto-issue on payment</span>
        </label>
      </div>
      <div className="row align-top">
        <div className="field field-md">
          <label htmlFor="permitcatalogadminpage-decision-days">Days to Decide</label>
          <input id="permitcatalogadminpage-decision-days" inputMode="numeric" maxLength={10} placeholder="e.g. 60" aria-describedby="permitcatalogadminpage-decision-days-hint" {...form.register('decision_days')} />
          <span id="permitcatalogadminpage-decision-days-hint" className="muted fine-print">From a complete application. Blank is no deadline.</span>
        </div>
        <div className="field field-md">
          <label htmlFor="permitcatalogadminpage-decision-days-extended">Total Days if Extended</label>
          <input id="permitcatalogadminpage-decision-days-extended" inputMode="numeric" maxLength={10} placeholder="e.g. 120" aria-describedby="permitcatalogadminpage-decision-days-extended-hint" {...form.register('decision_days_extended')} />
          <span id="permitcatalogadminpage-decision-days-extended-hint" className="muted fine-print">From the same day. Blank is no extension.</span>
        </div>
        <Field label="Contractor Registration" className="field-md" hint={<span className="fine-print">Whether the contractor must be registered with the city.</span>}>
          <select {...form.register('contractor_registration')}>
            <option value="not_needed">Not needed</option>
            <option value="warn">Warn staff</option>
            <option value="required">Required before issue</option>
          </select>
        </Field>
      </div>
      <div className="panel box-pad-sm stack-md">
        <div className="row">
          <label className="check-label">
            <input type="checkbox" {...form.register('requires_as_built')} />
            <span>Require approved As-Built drawing before closing</span>
          </label>
          {requiresAsBuilt && (
            <div className="field field-grow">
              <label htmlFor="permitcatalogadminpage-approver-role">Approver Role</label>
              <select id="permitcatalogadminpage-approver-role" {...form.register('as_built_approver_role')}>
                <WordOptions kind="as_built_approver" />
              </select>
            </div>
          )}
        </div>
        {requiresAsBuilt && (
          <Field label="Only When the Project Meets One of These" hint="One on each line, such as a new foundation. Staff decide it on each permit. Blank: every permit needs the drawing.">
            <textarea id="as_built_criteria" rows={3} {...form.register('as_built_criteria')} />
          </Field>
        )}
        {requiresAsBuilt && (
          <div className="field">
            <label htmlFor="permitcatalogadminpage-applicant-as-built-checklist">Applicant As-Built Checklist / Instructions</label>
            <input id="permitcatalogadminpage-applicant-as-built-checklist"
              placeholder="e.g. Submit final grade elevations, impervious surface totals, and culvert location"
              {...form.register('as_built_requirements_text')}
            />
          </div>
        )}
      </div>
      <div className="field">
        <span id={`required-fields-${permitType.id}`} className="field-label">Required Standard Fields</span>
        <div role="group" aria-labelledby={`required-fields-${permitType.id}`} className="card-grid panel box-pad-sm">
          {PERMIT_FIELD_OPTIONS.map(([key, label]) => (
            <label key={key} className="check-label">
              <input type="checkbox" value={key} {...form.register('required_fields')} />
              <span>{label}</span>
            </label>
          ))}
        </div>
      </div>
      <div className="actions">
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>{form.busy ? 'Saving…' : 'Save Category Settings'}</BusyButton>
        <button type="button" className="btn sm" onClick={onClose}>Cancel</button>
      </div>
    </Form>
  );
}
