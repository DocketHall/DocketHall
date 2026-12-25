/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import type { UtilitySettings } from '../types.js';

export default function LateFeeRules({ settings, setSettings }: {
  settings: UtilitySettings;
  setSettings: (settings: UtilitySettings) => void;
}) {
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
            value={settings.late_fee_mode || 'percent'}
            onChange={(e) => setSettings({ ...settings, late_fee_mode: e.target.value })}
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
            value={settings.late_penalty_pct ?? 5}
            onChange={(e) => setSettings({ ...settings, late_penalty_pct: e.target.value })}
          />
        </label>
        <label>
          Flat Late Fee ($)
          <input
            type="number"
            step="0.01"
            value={settings.late_fee_flat ?? 15}
            onChange={(e) => setSettings({ ...settings, late_fee_flat: e.target.value })}
          />
        </label>
        <label>
          Grace Period (Days)
          <input
            type="number"
            value={settings.late_fee_grace_days ?? 5}
            onChange={(e) => setSettings({ ...settings, late_fee_grace_days: e.target.value })}
          />
        </label>
        <label>
          Tax Cert Minimum Balance ($)
          <input
            type="number"
            step="0.01"
            value={settings.tax_cert_min_balance ?? 50}
            onChange={(e) => setSettings({ ...settings, tax_cert_min_balance: e.target.value })}
          />
        </label>
        <label>
          Tax Cert Admin Fee ($)
          <input
            type="number"
            step="0.01"
            value={settings.tax_cert_admin_fee ?? 25}
            onChange={(e) => setSettings({ ...settings, tax_cert_admin_fee: e.target.value })}
          />
        </label>
        <label>
          Certification Cutoff Month (1–12)
          <input
            type="number"
            min="1"
            max="12"
            value={settings.tax_cert_cutoff_month ?? 11}
            onChange={(e) => setSettings({ ...settings, tax_cert_cutoff_month: e.target.value })}
          />
        </label>
        <label>
          County Auditor / Treasurer Name
          <input
            value={settings.tax_cert_county_name || ''}
            onChange={(e) => setSettings({ ...settings, tax_cert_county_name: e.target.value })}
            placeholder="e.g. Example County Auditor"
          />
        </label>
      </div>
    </div>
  );
}
