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

export const FEE_CATEGORY_LABELS: Record<string, string> = {
  base_permit: 'Base Permit',
  state_surcharge: 'State Surcharge',
  admin: 'Admin',
  planner: 'Planner',
  engineer: 'Engineer',
  consultant: 'Consultant',
  other: 'Other',
};

/** Whole cents as the ledger writes them. */
export const formatLedgerCents = (c: number | string | null | undefined) => `$${((Number(c) || 0) / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

/** A payment can be what the permit was waiting for, so the message says when it was issued. */
export const paymentMessage = (before: { status: string }, after: { status: string }) =>
  before.status !== 'issued' && after.status === 'issued' ? 'Payment recorded. The permit was issued.' : 'Payment recorded';
