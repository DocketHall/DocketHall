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
import { forgetKnownContact } from '../../../core/contactPrefill.js';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import ProgramsPublicSection from '../ProgramsPublicSection.jsx';
import { reply, serveFetch } from '../../../test/fetch.js';
import { refuseWithoutContact } from '../../../test/contact.js';
import { CONTACT_NEEDED } from '../../../core/contactLimits.js';

const LIST = 'GET /api/calendar/programs/public';
const REGISTER = 'POST /api/calendar/programs/7/register';
const CHECKOUT = 'POST /api/payments/checkout';
const SOCCER = {
  id: 7, title: 'Youth Soccer', category: 'Sports', status: 'open', fee_text: '$25.00',
  capacity: 10, spots_remaining: 4, is_full: false, start_date: '2030-06-01',
};
const DONE = {
  id: 31, registration_number: 'REG-2030-0001', participant_name: 'Sam', program_title: 'Youth Soccer',
  status: 'confirmed', payment_status: 'unpaid', fee_text: '$25.00', total_cents: 2500,
};
/** What anyone with the number is told, which names nobody. */
const { participant_name: _name, ...FOUND } = DONE;

async function register() {
  fireEvent.click(await screen.findByRole('button', { name: 'Register for Youth Soccer' }));
  fireEvent.change(screen.getByRole('textbox', { name: 'Participant Name' }), { target: { value: 'Sam' } });
  fireEvent.change(screen.getByRole('textbox', { name: 'Contact Email' }), { target: { value: 'pat@example.com' } });
  fireEvent.click(screen.getByRole('button', { name: 'Complete Registration' }));
}

beforeEach(() => { sessionStorage.clear(); forgetKnownContact(); });
afterEach(() => vi.unstubAllGlobals());

/** The confirmation has the focus, and it and what follows say this. */
const expectSent = async (text) => {
  const heading = await screen.findByRole('heading', { name: /^REG-2030-0001: / });
  // The focus moves just after the message is drawn.
  await waitFor(() => expect(heading).toHaveFocus());
  expect(heading.parentElement).toHaveTextContent(text);
};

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
    await expectSent('REG-2030-0001: Sam is confirmed for Youth Soccer.');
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
    render(<><ConfirmDialogHost /><ProgramsPublicSection stripeEnabled /></>);
    await register();
    fireEvent.click(await screen.findByRole('button', { name: 'Pay Registration Fee ($25.00)' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not start checkout');
    expect(JSON.parse(calls.find((c) => c.key === CHECKOUT).body)).toEqual({
      item_type: 'program_registration', item_id: 31, reference_number: 'REG-2030-0001',
    });
  });

  it.each([
    [{ hold_expires_at: '2030-05-02T12:00:00Z' }, /Open the link we emailed you to get more time to pay/],
    [{ status: 'waitlisted' }, /is waitlisted for Youth Soccer\.\s*Open the link we emailed you within 1 day to keep your turn\./],
  ])('says to open the emailed link', async (over, text) => {
    serveFetch({ [LIST]: () => reply([SOCCER]), [REGISTER]: () => reply({ ...DONE, confirmation_emailed: true, ...over }, 201) });
    render(<ProgramsPublicSection />);
    await register();
    await expectSent(text);
  });

  it.each([
    [{ status: 'confirmed', hold_expires_at: null }, /your spot in Youth Soccer is confirmed/],
    [{ status: 'confirmed', hold_expires_at: '2030-05-09T12:00:00Z' }, /is held until .*Pay the fee online or at City Hall/],
    [{ status: 'waitlisted', hold_expires_at: null }, /your turn on the waitlist for Youth Soccer is confirmed/],
  ])('says what opening the emailed link did', async (over, text) => {
    const before = window.location.href;
    window.history.replaceState(null, '', '/reserve/program-7?program=7&confirm_registration=abc');
    try {
      serveFetch({ [LIST]: () => reply([SOCCER]), [REGISTER]: () => reply({ id: 31, registration_number: 'REG-2030-0001', program_title: 'Youth Soccer', ...over }, 201) });
      render(<ProgramsPublicSection />);
      fireEvent.click(await screen.findByRole('button', { name: 'Confirm My Spot' }));
      await expectSent(text);
      expect(screen.getByRole('textbox', { name: 'Registration number' })).toHaveValue('REG-2030-0001');
    } finally {
      window.history.replaceState(null, '', before);
    }
  });

  it('offers payment after a place is confirmed by email, and opens no form for another', async () => {
    const before = window.location.href;
    window.history.replaceState(null, '', '/reserve/program-7?program=7&confirm_registration=abc');
    try {
      serveFetch({ [LIST]: () => reply([SOCCER]), [REGISTER]: () => reply(DONE, 201) });
      render(<ProgramsPublicSection stripeEnabled programId={7} />);
      expect(screen.queryByRole('textbox', { name: 'Participant Name' })).not.toBeInTheDocument();
      fireEvent.click(await screen.findByRole('button', { name: 'Confirm My Spot' }));
      expect(await screen.findByRole('button', { name: 'Pay Registration Fee ($25.00)' })).toBeInTheDocument();
      expect(screen.queryByRole('textbox', { name: 'Participant Name' })).not.toBeInTheDocument();
    } finally {
      window.history.replaceState(null, '', before);
    }
  });

  it('takes a phone number instead of an email address, and asks for one of them', async () => {
    const calls = serveFetch({ [LIST]: () => reply([SOCCER]), [REGISTER]: () => reply(DONE, 201) });
    render(<ProgramsPublicSection />);
    fireEvent.click(await screen.findByRole('button', { name: 'Register for Youth Soccer' }));
    fireEvent.change(screen.getByRole('textbox', { name: 'Participant Name' }), { target: { value: 'Sam' } });
    refuseWithoutContact('contact_email', 'contact_phone');
    fireEvent.click(screen.getByRole('button', { name: 'Complete Registration' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(CONTACT_NEEDED);
    expect(screen.getByLabelText('Contact Email')).toBeInvalid();
    expect(screen.getByLabelText('Contact Phone')).toBeInvalid();
    fireEvent.change(screen.getByLabelText('Contact Phone'), { target: { value: '555-010-0100' } });
    fireEvent.click(screen.getByRole('button', { name: 'Complete Registration' }));
    await expectSent('REG-2030-0001');
    expect(JSON.parse(calls.find((c) => c.key === REGISTER).body)).toMatchObject({ contact_email: '', contact_phone: '555-010-0100' });
  });

  it('keeps the form filled in when registration is refused', async () => {
    serveFetch({ [LIST]: () => reply([SOCCER]), [REGISTER]: () => reply({ detail: 'Registration has closed' }, 409) });
    render(<ProgramsPublicSection />);
    await register();
    expect(await screen.findByRole('alert')).toHaveTextContent('Registration has closed');
    expect(screen.getByRole('textbox', { name: 'Participant Name' })).toHaveValue('Sam');
  });

  it('keeps what was typed when the form is closed and opened again', async () => {
    serveFetch({ [LIST]: () => reply([SOCCER]) });
    render(<ProgramsPublicSection />);
    fireEvent.click(await screen.findByRole('button', { name: 'Register for Youth Soccer' }));
    fireEvent.change(screen.getByRole('textbox', { name: 'Participant Name' }), { target: { value: 'Sam' } });
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('textbox', { name: 'Participant Name' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Register for Youth Soccer' }));
    expect(screen.getByRole('textbox', { name: 'Participant Name' })).toHaveValue('Sam');
  });

  it('looks up a registration by its number', async () => {
    serveFetch({
      [LIST]: () => reply([SOCCER]),
      'GET /api/calendar/programs/registrations/public-lookup?registration_number=REG-2030-0001':
        () => reply({ ...FOUND, status: 'waitlisted' }),
    });
    render(<ProgramsPublicSection />);
    fireEvent.change(await screen.findByRole('textbox', { name: 'Registration number' }), {
      target: { value: ' REG-2030-0001 ' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Check Status' }));
    await waitFor(() => expect(screen.getAllByRole('status').map((s) => s.textContent)).toContainEqual(expect.stringContaining('Waitlisted')));
  });
});
