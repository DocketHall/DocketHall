/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import type { AppForm } from '../../../core/form.js';
import type { RatesFields } from './constants.js';

export default function LateFeeRules({ form }: { form: AppForm<RatesFields> }) {
  return (
    <div className="card stack">
      <h2 className="card-title">Late Fee &amp; Property Tax Certification Rules (City-Specific)</h2>
      <p className="muted flush">
        Configure how delinquent utility balances accrue late penalties and qualify for annual county property tax certification.
      </p>
      <div className="card-grid">
        <label>
          Late Fee Calculation Mode
          <select
            {...form.register('late_fee_mode')}
          >
            <option value="percent">Percentage of unpaid balance</option>
            <option value="flat">Flat dollar fee</option>
            <option value="both">Flat fee + percentage</option>
          </select>
        </label>
        <label>
          Late Penalty (%)
          <input
            type="number"
            step="0.01"
            {...form.register('late_penalty_pct')}
          />
        </label>
        <label>
          Flat Late Fee ($)
          <input
            type="number"
            step="0.01"
            {...form.register('late_fee_flat')}
          />
        </label>
        <label>
          Grace Period (Days)
          <input
            type="number"
            {...form.register('late_fee_grace_days')}
          />
        </label>
        <label>
          Tax Cert Minimum Balance ($)
          <input
            type="number"
            step="0.01"
            {...form.register('tax_cert_min_balance')}
          />
        </label>
        <label>
          Tax Cert Admin Fee ($)
          <input
            type="number"
            step="0.01"
            {...form.register('tax_cert_admin_fee')}
          />
        </label>
        <label>
          County Auditor / Treasurer Name
          <input
            {...form.register('tax_cert_county_name')}
            placeholder="e.g. Example County Auditor"
          />
        </label>
      </div>
    </div>
  );
}
