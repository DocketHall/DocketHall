/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import type { FixedCharge, RateValues, UtilitySettings } from '../types.js';

export const UTILITY_TABS = ['accounts', 'batch', 'delinquency', 'rates', 'ledger'];

export const EMPTY_SETTINGS: UtilitySettings = {
  utility_name: '',
  utility_address_line1: '',
  utility_address_line2: '',
  billing_phone: '',
  water_emergency_phone: '',
  sewer_emergency_phone: '',
  payable_to: '',
  remit_to_name: '',
  remit_to_address_line1: '',
  remit_to_address_line2: '',
  promo_notice: '',
  late_penalty_pct: 5,
  late_fee_mode: 'percent',
  late_fee_flat: 15,
  late_fee_grace_days: 5,
  tax_cert_min_balance: 50,
  tax_cert_cutoff_month: 11,
  tax_cert_admin_fee: 25,
  tax_cert_county_name: '',
  water_rate_per_unit: 0,
  water_unit_divisor: 1000,
  water_min_charge: 0,
  water_tiers: [],
  sewer_rate_per_unit: 0,
  sewer_unit_divisor: 1000,
  sewer_min_charge: 0,
  fixed_charges: [],
  water_zero_ok: false,
  sewer_zero_ok: false,
  gl_account_code: '4000-UTIL',
  outside_rates: null, // null until the city enters them
};

// Object.keys says string[]; these are EMPTY_SETTINGS' own keys.
const SETTING_KEYS = Object.keys(EMPTY_SETTINGS) as (keyof UtilitySettings)[];
export const NUMERIC_SETTINGS = SETTING_KEYS.filter((k) => typeof EMPTY_SETTINGS[k] === 'number');
export const BILLS_LIMIT = 200;

/** Settings in the form the API takes: number inputs hold text while being edited. */
export function settingsPayload(settings: UtilitySettings) {
  const payload = Object.fromEntries<unknown>(SETTING_KEYS.map((k) => [k, settings[k]]));
  for (const key of NUMERIC_SETTINGS) {
    payload[key] = Number(settings[key] || (key.endsWith('_divisor') ? EMPTY_SETTINGS[key] : 0));
  }
  payload.fixed_charges = chargesPayload(settings.fixed_charges);
  payload.outside_rates = settings.outside_rates && outsidePayload(settings.outside_rates);
  return payload;
}

function chargesPayload(charges?: FixedCharge[]) {
  return (charges || [])
    .filter((fc) => String(fc.label || '').trim())
    .map((fc) => ({ label: String(fc.label).trim(), amount: Number(fc.amount || 0) }));
}

// The pattern picks out keys that RateValues has too.
const RATE_NUMBERS = NUMERIC_SETTINGS.filter((k) => /^(water|sewer)_(rate_per_unit|unit_divisor|min_charge)$/.test(k)) as (keyof RateValues & keyof UtilitySettings)[];

function outsidePayload(rates: Partial<RateValues>) {
  return {
    ...Object.fromEntries(RATE_NUMBERS.map((k) => [k, Number(rates[k] || (k.endsWith('_divisor') ? EMPTY_SETTINGS[k] : 0))])),
    water_tiers: rates.water_tiers || [],
    fixed_charges: chargesPayload(rates.fixed_charges),
    water_zero_ok: Boolean(rates.water_zero_ok),
    sewer_zero_ok: Boolean(rates.sewer_zero_ok),
  };
}

/** A second set of rates to fill in: no amounts, measured in the same units as the first. */
export function blankOutsideRates(settings: Pick<UtilitySettings, 'water_unit_divisor' | 'sewer_unit_divisor'>): Outside {
  // outsidePayload builds its numbers from a list of keys, which its type cannot name.
  return outsideFields({
    ...outsidePayload({}) as Required<RateValues>,
    water_unit_divisor: settings.water_unit_divisor,
    sewer_unit_divisor: settings.sewer_unit_divisor,
  });
}

type Outside = { [K in keyof RateValues as `outside_${K}`]-?: Required<RateValues>[K] };

const outsideFields = (rates: RateValues) => (
  Object.fromEntries(Object.entries(rates).map(([key, value]) => [`outside_${key}`, value])) as Outside
);

/** The settings as the form holds them: side by side, with the outside rates named apart. */
export type RatesFields = Omit<UtilitySettings, 'outside_rates'> & Outside & { outside_entered: boolean };

export function settingsToForm(settings: UtilitySettings): RatesFields {
  const { outside_rates: outside, ...own } = Object.fromEntries(SETTING_KEYS.map((k) => [k, settings[k]])) as unknown as UtilitySettings;
  return { ...own, ...blankOutsideRates(settings), ...outsideFields(outside || {}), outside_entered: Boolean(outside) };
}

export function formToSettings({ outside_entered: entered, ...fields }: RatesFields): UtilitySettings {
  const all = Object.entries(fields);
  const own = all.filter(([key]) => !key.startsWith('outside_'));
  const outside = all.filter(([key]) => key.startsWith('outside_')).map(([key, value]) => [key.slice('outside_'.length), value] as const);
  return { ...Object.fromEntries(own), outside_rates: entered ? Object.fromEntries(outside) : null } as unknown as UtilitySettings;
}

/** The server's complaints about the outside rates, renamed to match that card's field names. */
export function outsideRateErrors(detail: { loc: string[]; msg: string }[]) {
  return detail.map((item) => {
    const [where, field, key = 'water_rate_per_unit', ...rest] = item.loc || [];
    return field === 'outside_rates' ? { ...item, loc: [where, `outside_${key}`, ...rest] } : item;
  });
}
