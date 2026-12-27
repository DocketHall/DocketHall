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

// The browser's copy of `parse_fee_cents` in api/app/money.py, so that payment is offered only
// where the server will take it. Both are tested against tests/fixtures/fee_texts.json.
const NUM = '(?:[0-9]+(?:\\.[0-9]{1,2})?|\\.[0-9]{1,2})';
const END = '(?![0-9]|\\.[0-9])';
const DOLLAR = new RegExp(`\\$\\s*(${NUM})${END}`);
const LEADING = new RegExp(`^(${NUM})${END}`);
const LATER = new RegExp(`^(${NUM})(?:\\s*deposit)?$`, 'i');
const NEGATIVE = /(?:^\s*-\s*\$?\s*\.?[0-9]|-\s*\$\s*\.?[0-9])/;

/** The cents a fee text such as "$50.00 + $100.00 deposit" asks for; 0 when none. */
export function feeCents(text: string | null | undefined) {
  let total = 0;
  const segments = String(text || '').replace(/,/g, '').split('+');
  for (const [index, raw] of segments.entries()) {
    const segment = raw.trim();
    if (NEGATIVE.test(segment)) return 0;
    const match = segment.match(DOLLAR) || segment.match(index === 0 ? LEADING : LATER);
    if (match) total += Math.round(Number(match[1]) * 100);
  }
  return total;
}

const SHOWN = /^\$?\s*((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?|\.\d{1,2})(\s*(?:deposit|each|\/\s*[a-z]+|per [a-z]+))?$/i;

/**
 * A fee typed as "50 + 100 deposit" as people read it: "$50.00 + $100.00 deposit". Words such as "Free" stay as typed.
 * The browser's copy of `shown_fee`; both are tested against tests/fixtures/shown_fees.json.
 */
export function shownFee(text: string | null | undefined): string {
  const typed = String(text || '');
  const parts = typed.split('+').map((part) => {
    const match = part.trim().match(SHOWN);
    return match ? `${formatMoney(match[1].replace(/,/g, ''))}${match[2] || ''}` : part.trim();
  });
  return parts.length === 1 || parts.every(Boolean) ? parts.join(' + ') : typed;
}

/** A fee as it is written, with the total when it adds more than one amount, such as a deposit. */
export function feeWithTotal(text: string) {
  return text.includes('+') && feeCents(text) > 0 ? `${shownFee(text)}, ${formatMoney(feeCents(text) / 100)} in all` : shownFee(text);
}

/** The price of a day of something rented, such as "$50.00 per day", or "Free". */
export function dayPrice(fee: string | null | undefined, unit: string) {
  return /^(\$?0+(\.0+)?|free)?$/i.test(String(fee || '').trim()) ? 'Free' : `${shownFee(fee)}${unit}`;
}

/** True when a fee text asks for a payment. */
export function hasPayableFee(text: string | null | undefined) {
  return feeCents(text) > 0;
}

const ONE_AMOUNT = /^\$?\s*((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2}0*)?|\.\d{1,2}0*)$/;

/**
 * Whole cents of one typed or stored amount such as "$1,234.50": null when blank, NaN when it is anything else.
 * The browser's copy of `read_cents`; both are tested against tests/fixtures/amount_texts.json.
 */
export function readCents(text: unknown) {
  const clean = String(text ?? '').trim();
  if (!clean) return null;
  const match = ONE_AMOUNT.exec(clean);
  const cents = match ? Math.round(Number(match[1]!.replace(/,/g, '')) * 100) : NaN;
  return cents < 1e15 ? cents : NaN;
}

/** True for one dollar amount such as "$1,234.50", or nothing. */
export function isOneAmount(text: string | null | undefined) {
  return !Number.isNaN(readCents(text));
}

/** An amount somebody typed, such as "12000", as "$12,000.00". Other text, such as "$50 per hour", stays as written. */
export function moneyText(text: string | null | undefined) {
  const clean = String(text || '').trim();
  return clean && isOneAmount(clean) ? formatCents(readCents(clean)) : clean;
}

/** "1234.50" from 123450, as an amount field holds it. */
export function centsToAmount(cents: number) {
  return (cents / 100).toFixed(2);
}

/** "$1,234.50" from 123450. */
export function formatCents(cents: number | string | null | undefined) {
  return formatMoney((Number(cents) || 0) / 100);
}

/** "$1,234.50" from a dollar amount. */
export function formatMoney(amount: number | string | null | undefined) {
  const n = Number(amount) || 0;
  return `${n < 0 ? '-' : ''}$${Math.abs(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}
