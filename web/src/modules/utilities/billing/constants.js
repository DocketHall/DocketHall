/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

export const UTILITY_TABS = ['accounts', 'batch', 'delinquency', 'rates', 'ledger'];

export const EMPTY_SETTINGS = {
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
  late_penalty_pct: /** @type {number | string} */ (5),
  late_fee_mode: 'percent',
  late_fee_flat: /** @type {number | string} */ (15),
  late_fee_grace_days: /** @type {number | string} */ (5),
  tax_cert_min_balance: /** @type {number | string} */ (50),
  tax_cert_cutoff_month: /** @type {number | string} */ (11),
  tax_cert_admin_fee: /** @type {number | string} */ (25),
  tax_cert_county_name: '',
  water_rate_per_unit: /** @type {number | string} */ (0),
  water_unit_divisor: /** @type {number | string} */ (1000),
  water_min_charge: /** @type {number | string} */ (0),
  water_tiers: /** @type {unknown[]} */ ([]),
  sewer_rate_per_unit: /** @type {number | string} */ (0),
  sewer_unit_divisor: /** @type {number | string} */ (1000),
  sewer_min_charge: /** @type {number | string} */ (0),
  fixed_charges: /** @type {Array<{ label: string, amount: number | string }>} */ ([]),
  gl_account_code: '4000-UTIL',
  outside_rates: /** @type {Record<string, any> | null} */ (null), // null until the city enters them
};

export const NUMERIC_SETTINGS = Object.keys(EMPTY_SETTINGS).filter((k) => typeof EMPTY_SETTINGS[k] === 'number');
export const BILLS_LIMIT = 200;

/** Settings in the form the API takes: number inputs hold text while being edited. */
export function settingsPayload(settings) {
  const payload = Object.fromEntries(Object.keys(EMPTY_SETTINGS).map((k) => [k, settings[k]]));
  for (const key of NUMERIC_SETTINGS) {
    payload[key] = Number(settings[key] || (key.endsWith('_divisor') ? EMPTY_SETTINGS[key] : 0));
  }
  payload.fixed_charges = chargesPayload(settings.fixed_charges);
  payload.outside_rates = settings.outside_rates && outsidePayload(settings.outside_rates);
  return payload;
}

function chargesPayload(charges) {
  return (charges || [])
    .filter((fc) => String(fc.label || '').trim())
    .map((fc) => ({ label: String(fc.label).trim(), amount: Number(fc.amount || 0) }));
}

const RATE_NUMBERS = NUMERIC_SETTINGS.filter((k) => /^(water|sewer)_(rate_per_unit|unit_divisor|min_charge)$/.test(k));

function outsidePayload(rates) {
  return {
    ...Object.fromEntries(RATE_NUMBERS.map((k) => [k, Number(rates[k] || (k.endsWith('_divisor') ? EMPTY_SETTINGS[k] : 0))])),
    water_tiers: rates.water_tiers || [],
    fixed_charges: chargesPayload(rates.fixed_charges),
  };
}

/** A second set of rates to fill in: no amounts, measured in the same units as the first. */
export function blankOutsideRates(settings) {
  return {
    ...outsidePayload({}),
    water_unit_divisor: settings.water_unit_divisor,
    sewer_unit_divisor: settings.sewer_unit_divisor,
  };
}

/** The server's complaints about the outside rates, renamed to match that card's field names. */
export function outsideRateErrors(detail) {
  return detail.map((item) => {
    const [where, field, key = 'water_rate_per_unit', ...rest] = item.loc || [];
    return field === 'outside_rates' ? { ...item, loc: [where, `outside_${key}`, ...rest] } : item;
  });
}
