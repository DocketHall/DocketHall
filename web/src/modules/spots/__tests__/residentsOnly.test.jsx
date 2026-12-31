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

import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import SpotsPublicSection from '../SpotsPublicSection.jsx';
import SpotPeriodsPanel from '../SpotPeriodsPanel.jsx';
import { periodPayload } from '../periodForm.js';
import { serveUploadKind } from '../../../test/uploadKinds.js';

const PERIOD = {
  id: 7, name: '2031 season', on_sale: true, price_cents: 4000, hold_minutes: 10, fields: [], waiver_text: '', pay_later_days: 0,
  sales_open_at: '2030-03-01T08:00', starts_at: '2031-04-01T00:00', ends_at: '2031-10-31T23:59', maps: [{ id: 3, name: 'Harbor' }],
  residents_only: true, household_limit: 2,
};
const LAYOUT = { id: 3, name: 'Harbor', description: '', groups: [{ id: 1, label: 'North', pos_row: 1, pos_col: 1, spots: [{ id: 11, label: '1', row: 1, col: 1, price_cents: 4000, state: 'open' }] }] };
const person = (verification) => ({ id: 1, email: 'pat@example.com', addresses: [{ id: 5, verification }] });

function show(me, period = PERIOD) {
  vi.stubGlobal('fetch', vi.fn((url) => Promise.resolve({
    ok: true, status: 200, json: () => Promise.resolve(url.endsWith('/public') ? { periods: [period] } : LAYOUT),
  })));
  render(<SpotsPublicSection me={me} stripeEnabled />);
}

afterEach(() => { vi.unstubAllGlobals(); sessionStorage.clear(); });

it.each([
  ['someone who is not signed in', null, /Sign in or create an account/],
  ['someone who never asked', person({ state: 'none', waiting: false, is_resident: false }), /Ask the city to verify your address/],
  ['someone who is waiting', person({ state: 'none', waiting: true, is_resident: false }), /The city is checking your address/],
])('sells nothing to %s, and says what to do', async (_, me, said) => {
  show(me);
  expect(await screen.findByText('These spots are for residents only.')).toBeInTheDocument();
  expect(document.body).toHaveTextContent(said);
  expect(screen.getByText(/Each household can have 2 spots/)).toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole('button', { name: 'Spot 1 open, North' })).toBeDisabled());
  expect(screen.queryByText(/Online payment is not available/)).not.toBeInTheDocument();
});

it('names the document that is needed before anything is held', async () => {
  serveUploadKind('spot_application');
  show(null, { ...PERIOD, residents_only: false, attachment_required: true, attachment_label: 'Proof of residency' });
  expect(await screen.findByText('Have this ready before you hold a spot:')).toBeInTheDocument();
  expect(document.body).toHaveTextContent('Proof of residency (PDF or PNG, 8 MB or smaller)');
  expect(screen.queryByRole('button', { name: /hold for/i })).not.toBeInTheDocument();
});

it('sells to a resident', async () => {
  show(person({ state: 'verified', waiting: false, is_resident: true }));
  fireEvent.click(await screen.findByRole('button', { name: 'Spot 1 open, North' }));
  expect(screen.getByRole('button', { name: 'Continue and hold for 10 minutes' })).toBeInTheDocument();
});

it('offers a household limit only for residents-only sales, and drops it with them', () => {
  render(<SpotPeriodsPanel maps={[]} periods={[]} onChange={vi.fn()} />);
  expect(screen.queryByLabelText(/^Most spots for one household/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByLabelText(/^Residents only/));
  expect(screen.getByLabelText(/^Most spots for one household/)).toHaveValue(0);
  const form = { name: 'Season', price: '40', fields: [], map_ids: [3], household_limit: '2' };
  expect(periodPayload({ ...form, residents_only: true })).toMatchObject({ residents_only: true, household_limit: 2 });
  expect(periodPayload({ ...form, residents_only: false })).toMatchObject({ residents_only: false, household_limit: 0 });
});
