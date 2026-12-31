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
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import SpeakerSignupSection from '../SpeakerSignupSection.jsx';
import { forgetKnownContact } from '../../../core/contactPrefill.js';
import { reply, serveFetch } from '../../../test/fetch.js';
import { refuseWithoutContact } from '../../../test/contact.js';
import { CONTACT_NEEDED } from '../../../core/contactLimits.js';

const URL = '/api/agendas/public/4/speakers';
const ITEMS = [{ id: 11, position: 2, title: 'Zoning change' }];
const ANN = { id: 1, queue_order: 4, queue_place: 1, speaker_name: 'Ann Lee', organization: 'Elm Street', item_title: '', stance: 'opposed', status: 'waiting' };

const type = (name, value) => fireEvent.change(screen.getByRole('textbox', { name }), { target: { value } });
const signUp = () => fireEvent.click(screen.getByRole('button', { name: 'Sign Up to Speak' }));

beforeEach(() => { sessionStorage.clear(); forgetKnownContact(); });
afterEach(() => vi.unstubAllGlobals());

describe('SpeakerSignupSection', () => {
  it('lists who has signed up', async () => {
    serveFetch({ [`GET ${URL}`]: () => reply([ANN]) });
    render(<SpeakerSignupSection agendaId={4} items={ITEMS} />);
    expect(await screen.findByRole('heading', { name: 'Public Speaker Sign-Up (1)' })).toBeInTheDocument();
    expect(screen.getByText('#1 Ann Lee')).toBeInTheDocument();
    expect(screen.getByText('Opposed', { selector: 'span' })).toBeInTheDocument();
  });

  it('gives no number to a person who has spoken', async () => {
    serveFetch({ [`GET ${URL}`]: () => reply([{ ...ANN, status: 'completed', queue_place: null }]) });
    render(<SpeakerSignupSection agendaId={4} items={ITEMS} />);
    expect(await screen.findByText('Ann Lee')).toBeInTheDocument();
  });

  it('reads the list again after signing up, not a copy the browser kept', async () => {
    serveFetch({ [`GET ${URL}`]: () => reply([]), [`POST ${URL}`]: () => reply({ queue_place: 1 }, 201) });
    const asked = vi.spyOn(globalThis, 'fetch');
    render(<SpeakerSignupSection agendaId={4} />);
    await act(async () => {}); // the first list is here
    type(/^Your Name/, 'Sam Roe');
    type('Phone', '555-0100');
    signUp();
    await waitFor(() => expect(asked).toHaveBeenLastCalledWith(URL, expect.objectContaining({ cache: 'reload' })));
  });

  it('says what is shown to the public', () => {
    serveFetch({ [`GET ${URL}`]: () => reply([]) });
    render(<SpeakerSignupSection agendaId={4} items={ITEMS} />);
    expect(screen.getByText(/Only city staff see your email, phone and topic/)).toBeInTheDocument();
  });

  it('sends the chosen item and stance and gives the place in the queue', async () => {
    const calls = serveFetch({
      [`GET ${URL}`]: () => reply([]),
      [`POST ${URL}`]: () => reply({ queue_order: 7, queue_place: 3 }, 201),
    });
    render(<SpeakerSignupSection agendaId={4} items={ITEMS} />);
    type(/^Your Name/, '  Sam Roe ');
    type('Phone', '555-0100');
    type(/^Topic \/ Comment summary/, 'Parking');
    fireEvent.change(screen.getByRole('combobox', { name: /^Agenda item/ }), { target: { value: '11' } });
    fireEvent.change(screen.getByRole('combobox', { name: /^Your stance/ }), { target: { value: 'in_favor' } });
    signUp();

    expect(await screen.findByText('Signed up! You are #3 in the speaker queue.')).toBeInTheDocument();
    expect(JSON.parse(calls.find((c) => c.key === `POST ${URL}`).body)).toEqual({
      agenda_item_id: 11,
      speaker_name: 'Sam Roe',
      organization: '',
      email: '',
      phone: '555-0100',
      stance: 'in_favor',
      topic_note: 'Parking',
    });
    expect(screen.getByRole('textbox', { name: /^Topic \/ Comment summary/ })).toHaveValue('');
  });

  it('keeps what was typed and says why a sign-up was refused', async () => {
    serveFetch({
      [`GET ${URL}`]: () => reply([]),
      [`POST ${URL}`]: () => reply({ detail: 'Sign-up is closed' }, 409),
    });
    render(<SpeakerSignupSection agendaId={4} />);
    type(/^Your Name/, 'Sam Roe');
    type('Email', 'sam@example.org');
    signUp();
    expect(await screen.findByRole('alert')).toHaveTextContent('Sign-up is closed');
    expect(screen.getByRole('textbox', { name: /^Your Name/ })).toHaveValue('Sam Roe');
  });

  it('offers to cancel right after signing up', async () => {
    const cancel = '/api/agendas/public/speaker-signups/cancel?token=abc123';
    const calls = serveFetch({
      [`GET ${URL}`]: () => reply([]),
      [`POST ${URL}`]: () => reply({ queue_order: 1, queue_place: 1, cancel_token: 'abc123' }, 201),
      [`POST ${cancel}`]: () => reply({}),
    });
    render(<SpeakerSignupSection agendaId={4} />);
    type(/^Your Name/, 'Sam Roe');
    type('Phone', '555-0100');
    signUp();
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel My Sign-Up' }));
    expect(await screen.findByText('Your sign-up is cancelled.')).toBeInTheDocument();
    expect(calls.some((c) => c.key === `POST ${cancel}`)).toBe(true);
    expect(screen.queryByRole('button', { name: 'Cancel My Sign-Up' })).not.toBeInTheDocument();
  });

  it('marks both fields when the city has no way to reply', async () => {
    serveFetch({ [`GET ${URL}`]: () => reply([]) });
    render(<SpeakerSignupSection agendaId={4} />);
    type(/^Your Name/, 'Sam Roe');
    refuseWithoutContact('email', 'phone');
    signUp();
    expect(await screen.findByRole('alert')).toHaveTextContent(CONTACT_NEEDED);
    await waitFor(() => expect(screen.getByRole('textbox', { name: 'Email' })).toHaveFocus());
    expect(screen.getByRole('textbox', { name: 'Phone' })).toBeInvalid();
  });

  it('fills in the details of a person who signs in, and keeps what was typed', () => {
    serveFetch({ [`GET ${URL}`]: () => reply([]) });
    const { rerender } = render(<SpeakerSignupSection agendaId={4} />);
    type(/^Your Name/, 'Sam Roe');
    rerender(<SpeakerSignupSection agendaId={4} me={{ email: 'pat@example.org', first_name: 'Pat', last_name: 'Doe' }} />);
    expect(screen.getByRole('textbox', { name: 'Email' })).toHaveValue('pat@example.org');
    expect(screen.getByRole('textbox', { name: /^Your Name/ })).toHaveValue('Sam Roe');
  });

  it('offers to reload a speaker list that failed', async () => {
    const routes = { [`GET ${URL}`]: () => reply({}, 500) };
    serveFetch(routes);
    render(<SpeakerSignupSection agendaId={4} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('The speaker list could not be loaded.');
    routes[`GET ${URL}`] = () => reply([ANN]);
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('#1 Ann Lee')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });
});
