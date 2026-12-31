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

/** A fee as the server wrote it, with the total when it adds a deposit. */
export function feeWithTotal(fee: { fee_text?: string; total_cents?: number }) {
  const text = fee.fee_text || '';
  return text.includes(' + ') ? `${text}, ${formatCents(fee.total_cents)} in all` : text;
}

/** The price of a day of something rented, such as "$50.00 per day", or "Free". */
export function dayPrice(fee: string | null | undefined, unit: string) {
  return /^(\$?0+(\.0+)?|free)?$/i.test(String(fee || '').trim()) ? 'Free' : `${fee}${unit}`;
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
