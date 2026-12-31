/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import { useEffect, useId, useRef } from 'react';
import { useWatch } from 'react-hook-form';
import { blankOutsideRates } from './constants.js';
import type { ReactNode, Ref } from 'react';
import type { AppForm } from '../../../core/form.js';
import type { FixedCharge } from '../types.js';
import type { RatesFields } from './constants.js';

/** One whole set of rates. `prefix` keeps the field names of the two sets apart. */
function RateCard({ form, title, intro = null, prefix = '', headingRef = undefined, children = null }: {
  form: AppForm<RatesFields>;
  title: string;
  intro?: ReactNode;
  prefix?: '' | 'outside_';
  headingRef?: Ref<HTMLHeadingElement>;
  children?: ReactNode;
}) {
  const titleId = useId();
  return (
    <div className="card stack" role="group" aria-labelledby={titleId}>
      <h2 id={titleId} ref={headingRef} tabIndex={headingRef ? -1 : undefined} className="card-title">{title}</h2>
      {intro}
      <div className="card-grid">
        <label className="field"><span>Water Rate ($ per divisor)</span><input type="number" step="0.0001" {...form.register(`${prefix}water_rate_per_unit`)} /></label>
        <label className="field"><span>Water Unit Divisor</span><input type="number" step="1" {...form.register(`${prefix}water_unit_divisor`)} /></label>
        <label className="field"><span>Water Minimum Charge ($)</span><input type="number" step="0.01" {...form.register(`${prefix}water_min_charge`)} /></label>
        <label className="field"><span>Sewer Rate ($ per divisor)</span><input type="number" step="0.0001" {...form.register(`${prefix}sewer_rate_per_unit`)} /></label>
        <label className="field"><span>Sewer Unit Divisor</span><input type="number" step="1" {...form.register(`${prefix}sewer_unit_divisor`)} /></label>
        <label className="field"><span>Sewer Min Charge ($)</span><input type="number" step="0.01" {...form.register(`${prefix}sewer_min_charge`)} /></label>
        {children}
      </div>
      <div className="stack-sm">
        <p className="flush">Usage with a rate and a minimum of $0 stops the billing, so that nobody is billed too little by mistake.</p>
        <label className="check-option"><input type="checkbox" {...form.register(`${prefix}water_zero_ok`)} /> A $0 water charge is correct</label>
        <label className="check-option"><input type="checkbox" {...form.register(`${prefix}sewer_zero_ok`)} /> A $0 sewer charge is correct</label>
      </div>

      <FixedCharges form={form} name={`${prefix}fixed_charges`} />
    </div>
  );
}

function FixedCharges({ form, name }: { form: AppForm<RatesFields>; name: 'fixed_charges' | 'outside_fixed_charges' }) {
  const charges = useWatch({ control: form.control, name });
  const change = (at: number, changed: Partial<Record<keyof FixedCharge, string>>) => (
    // An amount is text while it is typed; settingsPayload makes it a number.
    form.set(name, charges.map((charge, i) => (i === at ? { ...charge, ...changed } : charge)))
  );
  return (
    <div>
      <div className="between gap-below-sm">
        <h3 className="plain-heading">Fixed Charges &amp; Surcharges</h3>
        <button type="button" className="btn sm" onClick={() => form.set(name, [...charges, { label: '', amount: 0 }])}>
          + Add Charge
        </button>
      </div>
      {charges.map((fc, idx) => (
        <div key={idx} className="actions gap-below-sm">
          <label className="labelled-field field-main">
            <span>Charge Description</span>
            <input aria-label="Charge Description (e.g. STATE SURCHARGE)"
              placeholder="Charge Description (e.g. STATE SURCHARGE)"
              value={fc.label}
              onChange={(e) => change(idx, { label: e.target.value })}
            />
          </label>
          <label className="labelled-field">
            <span>Amount</span>
            <input aria-label="Amount"
              type="number"
              step="0.01"
              placeholder="Amount"
              value={fc.amount}
              onChange={(e) => change(idx, { amount: e.target.value })}
            />
          </label>
          <button
            type="button"
            className="btn sm"
            aria-label={`Remove fixed charge ${fc.label || idx + 1}`}
            onClick={() => form.set(name, charges.filter((_, i) => i !== idx))}
          >
            Remove
          </button>
        </div>
      ))}
    </div>
  );
}

function OutsideRates({ form }: { form: AppForm<RatesFields> }) {
  const headingRef = useRef<HTMLHeadingElement | null>(null);
  const switched = useRef(false);
  const entered = useWatch({ control: form.control, name: 'outside_entered' });
  /** The rates start blank each time, and none are left behind. */
  const switchTo = (next: boolean) => {
    switched.current = true;
    const blank = blankOutsideRates(form.getValues());
    for (const name of Object.keys(blank) as (keyof typeof blank)[]) form.set(name, blank[name]);
    form.set('outside_entered', next);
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
        <button type="button" className="btn" onClick={() => switchTo(true)}>+ Enter Outside Rates</button>
      </div>
    );
  }
  return (
    <RateCard
      form={form}
      title="Rates Outside the City"
      intro={(
        <div className="between">
          <p className="muted">Accounts marked Outside the city are charged only these rates. Fill in every one that applies, including fixed charges.</p>
          <button type="button" className="btn sm" onClick={() => switchTo(false)}>Remove Outside Rates</button>
        </div>
      )}
      prefix="outside_"
      headingRef={headingRef}
    />
  );
}

export default function RateSettings({ form }: { form: AppForm<RatesFields> }) {
  return (
    <>
      <RateCard form={form} title="Water & Sewer Rates">
        <label className="field"><span>Default GL Account</span><input {...form.register('gl_account_code')} /></label>
      </RateCard>
      <OutsideRates form={form} />
    </>
  );
}
