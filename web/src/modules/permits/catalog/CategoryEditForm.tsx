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

import FormError from '../../../core/FormError.jsx';
import Field from '../../../core/Field.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import { PERMIT_FIELD_OPTIONS } from './constants.js';
import type { PermitCategory } from './usePermitCategory.js';
import WordOptions from '../../../core/WordOptions.jsx';

export default function CategoryEditForm({ vm }: { vm: PermitCategory }) {
  const { savingCat, saveCat, categoryError, catName, setCatName, catKind, setCatKind, catExp, setCatExp, catDesc, setCatDesc, catPricingMode, setCatPricingMode, catBaseFee, setCatBaseFee, catSurcharge, setCatSurcharge, catAutoIssue, setCatAutoIssue, catRequiresAsBuilt, setCatRequiresAsBuilt, catAsBuiltRole, setCatAsBuiltRole, catAsBuiltReqText, setCatAsBuiltReqText, catDays, setCatDays, catDaysExtended, setCatDaysExtended, permitType, catReqFields, setCatReqFields, setEditingCat } = vm;
  return (
    <form onSubmit={saveCat} className="stack">
      <FormError error={categoryError} />
      <div className="row">
        <Field label="Category Name" className="field-wide" required>
          <input id="permitcatalogadminpage-category-name" name="name" value={catName} onChange={(e) => setCatName(e.target.value)} />
        </Field>
        <div className="field field-grow">
          <label htmlFor="permitcatalogadminpage-form-style">Form Style</label>
          <select id="permitcatalogadminpage-form-style" name="kind" value={catKind} onChange={(e) => setCatKind(e.target.value)}>
            <option value="construction">Zoning / Construction</option>
            <option value="annual_license">Annual License / Permit</option>
          </select>
        </div>
        <div className="field field-grow">
          <label htmlFor="permitcatalogadminpage-auto-expiration">Auto-Expiration</label>
          <select id="permitcatalogadminpage-auto-expiration" name="expiration_rule" value={catExp} onChange={(e) => setCatExp(e.target.value)}>
            <option value="none">No Auto-Expiration</option>
            <option value="calendar_year">Expires Dec 31</option>
            <option value="one_year">Expires +365 Days</option>
          </select>
        </div>
      </div>
      <div className="field">
        <label htmlFor="permitcatalogadminpage-description-optional">Description (optional)</label>
        <input id="permitcatalogadminpage-description-optional" name="description" value={catDesc} onChange={(e) => setCatDesc(e.target.value)} />
      </div>
      <div className="row entry-form">
        <div className="field field-grow">
          <label htmlFor="permitcatalogadminpage-pricing-mode">Pricing Mode</label>
          <select id="permitcatalogadminpage-pricing-mode" name="pricing_mode" value={catPricingMode} onChange={(e) => setCatPricingMode(e.target.value)}>
            <option value="quote_required">Quote Required ($0 at submission)</option>
            <option value="fixed_instant">Fixed Instant (seeded upfront)</option>
            <option value="base_plus_review">Base + Review (base upfront, extras later)</option>
            <option value="valuation">By Project Value (valuation brackets)</option>
          </select>
        </div>
        <div className="field field-short">
          <label htmlFor="permitcatalogadminpage-base-fee">Base Fee ($)</label>
          <input id="permitcatalogadminpage-base-fee" inputMode="decimal" placeholder="150.00" name="base_fee_cents" value={catBaseFee} onChange={(e) => setCatBaseFee(e.target.value)} />
        </div>
        <div className="field field-short">
          <label htmlFor="permitcatalogadminpage-state-surcharge">State Surcharge ($)</label>
          <input id="permitcatalogadminpage-state-surcharge" inputMode="decimal" placeholder="1.00" name="state_surcharge_cents" value={catSurcharge} onChange={(e) => setCatSurcharge(e.target.value)} />
        </div>
        <label className="check-label">
          <input type="checkbox" checked={catAutoIssue} onChange={(e) => setCatAutoIssue(e.target.checked)} />
          <span>Auto-issue on payment</span>
        </label>
      </div>
      <div className="row">
        <div className="field field-md">
          <label htmlFor="permitcatalogadminpage-decision-days">Days to Decide</label>
          <input id="permitcatalogadminpage-decision-days" name="decision_days" inputMode="numeric" maxLength={10} placeholder="60" aria-describedby="permitcatalogadminpage-decision-days-hint" value={catDays} onChange={(e) => setCatDays(e.target.value)} />
          <span id="permitcatalogadminpage-decision-days-hint" className="muted fine-print">Calendar days from a complete application. Leave blank for no deadline.</span>
        </div>
        <div className="field field-md">
          <label htmlFor="permitcatalogadminpage-decision-days-extended">Total Days if Extended</label>
          <input id="permitcatalogadminpage-decision-days-extended" name="decision_days_extended" inputMode="numeric" maxLength={10} placeholder="120" aria-describedby="permitcatalogadminpage-decision-days-extended-hint" value={catDaysExtended} onChange={(e) => setCatDaysExtended(e.target.value)} />
          <span id="permitcatalogadminpage-decision-days-extended-hint" className="muted fine-print">Counted from the same day. Leave blank if it cannot be extended.</span>
        </div>
      </div>
      <div className="panel box-pad-sm stack-md">
        <div className="row">
          <label className="check-label">
            <input type="checkbox" checked={catRequiresAsBuilt} onChange={(e) => setCatRequiresAsBuilt(e.target.checked)} />
            <span>Require approved As-Built drawing before closing</span>
          </label>
          {catRequiresAsBuilt && (
            <div className="field field-grow">
              <label htmlFor="permitcatalogadminpage-approver-role">Approver Role</label>
              <select id="permitcatalogadminpage-approver-role" value={catAsBuiltRole} onChange={(e) => setCatAsBuiltRole(e.target.value)}>
                <WordOptions kind="as_built_approver" />
              </select>
            </div>
          )}
        </div>
        {catRequiresAsBuilt && (
          <div className="field">
            <label htmlFor="permitcatalogadminpage-applicant-as-built-checklist">Applicant As-Built Checklist / Instructions</label>
            <input id="permitcatalogadminpage-applicant-as-built-checklist"
              placeholder="e.g. Submit final grade elevations, impervious surface totals, and culvert location"
              value={catAsBuiltReqText}
              onChange={(e) => setCatAsBuiltReqText(e.target.value)}
            />
          </div>
        )}
      </div>
      <div className="field">
        <span id={`required-fields-${permitType.id}`} className="field-label">Required Standard Fields</span>
        <div role="group" aria-labelledby={`required-fields-${permitType.id}`} className="card-grid panel box-pad-sm">
          {PERMIT_FIELD_OPTIONS.map(([fk, fl]) => {
            const checked = catReqFields.includes(fk);
            return (
              <label key={fk} className="check-label">
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={() => setCatReqFields(prev => (checked ? prev.filter(x => x !== fk) : [...prev, fk]))}
                />
                <span>{fl}</span>
              </label>
            );
          })}
        </div>
      </div>
      <div className="actions">
        <BusyButton type="submit" className="btn sm primary" busy={savingCat}>{savingCat ? 'Saving…' : 'Save Category Settings'}</BusyButton>
        <button type="button" className="btn sm" onClick={() => setEditingCat(false)}>Cancel</button>
      </div>
    </form>
  );
}
