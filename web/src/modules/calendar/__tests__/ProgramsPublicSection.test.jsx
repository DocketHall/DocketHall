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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import ProgramsPublicSection from '../ProgramsPublicSection.jsx';
import { reply, serveFetch } from '../../../test/fetch.js';

const LIST = 'GET /api/calendar/programs/public';
const REGISTER = 'POST /api/calendar/programs/7/register';
const CHECKOUT = 'POST /api/payments/checkout';
const SOCCER = {
  id: 7, title: 'Youth Soccer', category: 'Sports', status: 'open', fee_amount: '$25.00',
  capacity: 10, spots_remaining: 4, is_full: false, start_date: '2030-06-01',
};
const DONE = {
  id: 31, registration_number: 'REG-2030-0001', participant_name: 'Sam', program_title: 'Youth Soccer',
  status: 'confirmed', payment_status: 'unpaid', fee_amount: '$25.00',
};

async function register() {
  fireEvent.click(await screen.findByRole('button', { name: 'Register for Youth Soccer' }));
  fireEvent.change(screen.getByRole('textbox', { name: 'Participant Name *' }), { target: { value: 'Sam' } });
  fireEvent.change(screen.getByRole('textbox', { name: 'Contact Email *' }), { target: { value: 'pat@example.com' } });
  fireEvent.click(screen.getByRole('button', { name: 'Complete Registration' }));
}

beforeEach(() => sessionStorage.clear());
afterEach(() => vi.unstubAllGlobals());

describe('ProgramsPublicSection', () => {
  it('shows nothing when the city offers no programs', async () => {
    const calls = serveFetch({ [LIST]: () => reply([]) });
    const { container } = render(<ProgramsPublicSection />);
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(container).toBeEmptyDOMElement();
  });

  it('registers a participant and offers no online payment when the city takes none', async () => {
    const calls = serveFetch({ [LIST]: () => reply([SOCCER]), [REGISTER]: () => reply(DONE, 201) });
    render(<ProgramsPublicSection />);
    await register();
    expect(await screen.findByRole('status')).toHaveTextContent('REG-2030-0001: Sam is confirmed for Youth Soccer.');
    expect(JSON.parse(calls.find((c) => c.key === REGISTER).body)).toMatchObject({
      participant_name: 'Sam', contact_email: 'pat@example.com',
    });
    expect(screen.queryByRole('button', { name: /^Pay Registration Fee/ })).not.toBeInTheDocument();
  });

  it('starts checkout for the new registration and will not follow an unsafe address', async () => {
    const calls = serveFetch({
      [LIST]: () => reply([SOCCER]),
      [REGISTER]: () => reply(DONE, 201),
      [CHECKOUT]: () => reply({ checkout_url: 'javascript:alert(1)' }),
    });
    render(<ProgramsPublicSection stripeEnabled />);
    await register();
    fireEvent.click(await screen.findByRole('button', { name: 'Pay Registration Fee ($25.00)' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not start checkout');
    expect(JSON.parse(calls.find((c) => c.key === CHECKOUT).body)).toEqual({
      item_type: 'program_registration', item_id: 31, reference_number: 'REG-2030-0001',
    });
  });

  it('keeps the form filled in when registration is refused', async () => {
    serveFetch({ [LIST]: () => reply([SOCCER]), [REGISTER]: () => reply({ detail: 'Registration has closed' }, 409) });
    render(<ProgramsPublicSection />);
    await register();
    expect(await screen.findByRole('alert')).toHaveTextContent('Registration has closed');
    expect(screen.getByRole('textbox', { name: 'Participant Name *' })).toHaveValue('Sam');
  });

  it('looks up a registration by its number', async () => {
    serveFetch({
      [LIST]: () => reply([SOCCER]),
      'GET /api/calendar/programs/registrations/public-lookup?registration_number=REG-2030-0001':
        () => reply({ ...DONE, status: 'waitlisted' }),
    });
    render(<ProgramsPublicSection />);
    fireEvent.change(await screen.findByRole('textbox', { name: 'Registration number (required)' }), {
      target: { value: ' REG-2030-0001 ' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Check Status' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Waitlisted');
  });
});
