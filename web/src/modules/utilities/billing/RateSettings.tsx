/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import { useEffect, useId, useRef } from 'react';
import { blankOutsideRates } from './constants.js';
import type { ReactNode, Ref } from 'react';
import type { RateValues, UtilitySettings } from '../types.js';

/** One whole set of rates. `prefix` keeps the field names of the two sets apart. */
function RateCard<R extends RateValues>({ title, intro = null, prefix = '', rates, onChange, headingRef = undefined, children = null }: {
  title: string;
  intro?: ReactNode;
  prefix?: string;
  rates: R;
  onChange: (rates: R) => void;
  headingRef?: Ref<HTMLHeadingElement>;
  children?: ReactNode;
}) {
  const titleId = useId();
  return (
    <div className="card stack" role="group" aria-labelledby={titleId}>
      <h2 id={titleId} ref={headingRef} tabIndex={headingRef ? -1 : undefined} className="card-title">{title}</h2>
      {intro}
      <div className="card-grid">
        <label className="field"><span>Water Rate ($ per divisor)</span><input name={`${prefix}water_rate_per_unit`} type="number" step="0.0001" value={rates.water_rate_per_unit} onChange={(e) => onChange({ ...rates, water_rate_per_unit: e.target.value })} /></label>
        <label className="field"><span>Water Unit Divisor</span><input name={`${prefix}water_unit_divisor`} type="number" step="1" value={rates.water_unit_divisor} onChange={(e) => onChange({ ...rates, water_unit_divisor: e.target.value })} /></label>
        <label className="field"><span>Water Minimum Charge ($)</span><input name={`${prefix}water_min_charge`} type="number" step="0.01" value={rates.water_min_charge} onChange={(e) => onChange({ ...rates, water_min_charge: e.target.value })} /></label>
        <label className="field"><span>Sewer Rate ($ per divisor)</span><input name={`${prefix}sewer_rate_per_unit`} type="number" step="0.0001" value={rates.sewer_rate_per_unit} onChange={(e) => onChange({ ...rates, sewer_rate_per_unit: e.target.value })} /></label>
        <label className="field"><span>Sewer Unit Divisor</span><input name={`${prefix}sewer_unit_divisor`} type="number" step="1" value={rates.sewer_unit_divisor} onChange={(e) => onChange({ ...rates, sewer_unit_divisor: e.target.value })} /></label>
        <label className="field"><span>Sewer Min Charge ($)</span><input name={`${prefix}sewer_min_charge`} type="number" step="0.01" value={rates.sewer_min_charge} onChange={(e) => onChange({ ...rates, sewer_min_charge: e.target.value })} /></label>
        {children}
      </div>
      <div className="stack-sm">
        <p className="flush">Usage with a rate and a minimum of $0 stops the billing, so that nobody is billed too little by mistake.</p>
        <label className="check-option"><input type="checkbox" name={`${prefix}water_zero_ok`} checked={Boolean(rates.water_zero_ok)} onChange={(e) => onChange({ ...rates, water_zero_ok: e.target.checked })} /> A $0 water charge is correct</label>
        <label className="check-option"><input type="checkbox" name={`${prefix}sewer_zero_ok`} checked={Boolean(rates.sewer_zero_ok)} onChange={(e) => onChange({ ...rates, sewer_zero_ok: e.target.checked })} /> A $0 sewer charge is correct</label>
      </div>

      <div>
        <div className="between gap-below-sm">
          <h3 className="plain-heading">Fixed Charges &amp; Surcharges</h3>
          <button
            type="button"
            className="btn sm"
            onClick={() => onChange({ ...rates, fixed_charges: [...(rates.fixed_charges || []), { label: '', amount: 0 }] })}
          >
            + Add Charge
          </button>
        </div>
        {(rates.fixed_charges || []).map((fc, idx) => (
          <div key={idx} className="actions gap-below-sm">
            <label className="labelled-field field-main">
              <span>Charge Description</span>
              <input aria-label="Charge Description (e.g. STATE SURCHARGE)"
                placeholder="Charge Description (e.g. STATE SURCHARGE)"
                value={fc.label}
                onChange={(e) => {
                  const next = [...(rates.fixed_charges || [])];
                  next[idx] = { ...next[idx], label: e.target.value };
                  onChange({ ...rates, fixed_charges: next });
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
                  const next = [...(rates.fixed_charges || [])];
                  next[idx] = { ...next[idx], amount: e.target.value };
                  onChange({ ...rates, fixed_charges: next });
                }}
              />
            </label>
            <button
              type="button"
              className="btn sm"
              aria-label={`Remove fixed charge ${fc.label || idx + 1}`}
              onClick={() => onChange({ ...rates, fixed_charges: rates.fixed_charges?.filter((_, i) => i !== idx) })}
            >
              Remove
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}

function OutsideRates({ settings, setSettings }: {
  settings: UtilitySettings;
  setSettings: (settings: UtilitySettings) => void;
}) {
  const headingRef = useRef<HTMLHeadingElement | null>(null);
  const switched = useRef(false);
  const entered = Boolean(settings.outside_rates);
  const change = (rates: RateValues | null) => setSettings({ ...settings, outside_rates: rates });
  const switchTo = (rates: RateValues | null) => {
    switched.current = true;
    change(rates);
  };
  // The button that was pressed is gone, so focus goes to the card's heading.
  useEffect(() => {
    if (switched.current) headingRef.current?.focus();
    switched.current = false;
  }, [entered]);
  if (!entered) {
    return (
      <div className="card">
        <h2 ref={headingRef} tabIndex={-1}>Rates Outside the City</h2>
        <p>
          No separate rates are entered. Until they are, accounts marked <strong>Outside the city</strong> cannot
          be billed from meter readings. They are never billed at the regular rates instead.
        </p>
        <button type="button" className="btn" onClick={() => switchTo(blankOutsideRates(settings))}>+ Enter Outside Rates</button>
      </div>
    );
  }
  return (
    <RateCard
      title="Rates Outside the City"
      intro={(
        <div className="between">
          <p className="muted">Accounts marked Outside the city are charged only these rates. Fill in every one that applies, including fixed charges.</p>
          <button type="button" className="btn sm" onClick={() => switchTo(null)}>Remove Outside Rates</button>
        </div>
      )}
      prefix="outside_"
      headingRef={headingRef}
      rates={settings.outside_rates!} // `entered` says they are there
      onChange={change}
    />
  );
}

export default function RateSettings({ settings, setSettings }: {
  settings: UtilitySettings;
  setSettings: (settings: UtilitySettings) => void;
}) {
  return (
    <>
      <RateCard title="Water & Sewer Rates" rates={settings} onChange={setSettings}>
        <label className="field"><span>Default GL Account</span><input name="gl_account_code" value={settings.gl_account_code} onChange={(e) => setSettings({ ...settings, gl_account_code: e.target.value })} /></label>
      </RateCard>
      <OutsideRates settings={settings} setSettings={setSettings} />
    </>
  );
}
