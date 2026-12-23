/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

export default function RateSettings({ settings, setSettings }) {
  return (
    <div className="card" style={{ padding: '1rem', display: 'grid', gap: '.75rem' }}>
      <h2 style={{ margin: 0 }}>Water & Sewer Rates</h2>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '.75rem' }}>
        <label className="field"><span>Water Rate ($ per divisor)</span><input name="water_rate_per_unit" type="number" step="0.0001" value={settings.water_rate_per_unit} onChange={(e) => setSettings({ ...settings, water_rate_per_unit: e.target.value })} /></label>
        <label className="field"><span>Water Unit Divisor</span><input name="water_unit_divisor" type="number" step="1" value={settings.water_unit_divisor} onChange={(e) => setSettings({ ...settings, water_unit_divisor: e.target.value })} /></label>
        <label className="field"><span>Water Minimum Charge ($)</span><input name="water_min_charge" type="number" step="0.01" value={settings.water_min_charge} onChange={(e) => setSettings({ ...settings, water_min_charge: e.target.value })} /></label>
        <label className="field"><span>Sewer Rate ($ per divisor)</span><input name="sewer_rate_per_unit" type="number" step="0.0001" value={settings.sewer_rate_per_unit} onChange={(e) => setSettings({ ...settings, sewer_rate_per_unit: e.target.value })} /></label>
        <label className="field"><span>Sewer Unit Divisor</span><input name="sewer_unit_divisor" type="number" step="1" value={settings.sewer_unit_divisor} onChange={(e) => setSettings({ ...settings, sewer_unit_divisor: e.target.value })} /></label>
        <label className="field"><span>Sewer Min Charge ($)</span><input name="sewer_min_charge" type="number" step="0.01" value={settings.sewer_min_charge} onChange={(e) => setSettings({ ...settings, sewer_min_charge: e.target.value })} /></label>
        <label className="field"><span>Default GL Account</span><input name="gl_account_code" value={settings.gl_account_code} onChange={(e) => setSettings({ ...settings, gl_account_code: e.target.value })} /></label>
      </div>

      <div>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '.4rem' }}>
          <strong>Fixed Charges & Surcharges</strong>
          <button
            type="button"
            className="btn sm"
            onClick={() => setSettings({ ...settings, fixed_charges: [...(settings.fixed_charges || []), { label: '', amount: 0 }] })}
          >
            + Add Charge
          </button>
        </div>
        {(settings.fixed_charges || []).map((fc, idx) => (
          <div key={idx} style={{ display: 'flex', gap: '.5rem', marginBottom: '.4rem' }}>
            <label className="labelled-field" style={{ flex: '2 1 min(220px, 100%)' }}>
              <span>Charge Description</span>
              <input aria-label="Charge Description (e.g. STATE SURCHARGE)"
                placeholder="Charge Description (e.g. STATE SURCHARGE)"
                value={fc.label}
                onChange={(e) => {
                  const next = [...settings.fixed_charges];
                  next[idx] = { ...next[idx], label: e.target.value };
                  setSettings({ ...settings, fixed_charges: next });
                }}
              />
            </label>
            <label className="labelled-field">
              <span>Amount</span>
              <input aria-label="Amount"
                type="number"
                step="0.01"
                placeholder="Amount"
                value={fc.amount}
                onChange={(e) => {
                  const next = [...settings.fixed_charges];
                  next[idx] = { ...next[idx], amount: e.target.value };
                  setSettings({ ...settings, fixed_charges: next });
                }}
              />
            </label>
            <button
              type="button"
              className="btn sm"
              aria-label={`Remove fixed charge ${fc.label || idx + 1}`}
              onClick={() => setSettings({ ...settings, fixed_charges: settings.fixed_charges.filter((_, i) => i !== idx) })}
            >
              Remove
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
