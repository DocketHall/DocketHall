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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import CalendarPublicTab from '../CalendarPublicTab.jsx';
import { FormsPublicTab, PagesPublicTab } from '../PagesAndFormsPublicTabs.jsx';
import { GlobalSearchBar, NotifyMeCard } from '../PublicHomeWidgets.jsx';

let routes;
const reply = (body, status = 200) => ({ ok: status < 400, status, json: async () => body });
const validation = reply({ detail: [{ loc: ['body', 'requester_name'], msg: 'Field required' }] }, 422);
const facility = { id: 1, name: 'Hall', daily_fee: '$50.00', hourly_fee: '' };
const requests = (path) => fetch.mock.calls.filter(([url]) => url.split('?')[0] === path);

beforeEach(() => {
  history.replaceState(null, '', '/');
  routes = {
    '/api/payments/config': reply({ enabled: true }),
    '/api/calendar/public': reply({ facilities: [facility], items: [], booked_slots: [] }),
    '/api/calendar/programs/public': reply([]),
  };
  vi.stubGlobal('fetch', vi.fn(async (url) => routes[url.split('?')[0]] || reply({ detail: 'Not found' }, 404)));
});
afterEach(() => vi.unstubAllGlobals());

describe('CalendarPublicTab', () => {
  const reservationLookup = async (over) => {
    routes['/api/calendar/reservations/public-lookup'] = reply({ id: 9, reservation_number: 'RES-9', facility_name: 'Hall', event_date: '2099-02-03', status: 'approved', payment_status: 'unpaid', fee_amount: '$50.00', ...over });
    render(<CalendarPublicTab />);
    fireEvent.change(await screen.findByLabelText('Reservation number (required)'), { target: { value: 'RES-9' } });
    fireEvent.click(screen.getByRole('button', { name: 'Check Status' }));
    await screen.findByText('RES-9');
  };

  it('offers payment for an approved reservation', async () => {
    await reservationLookup({});
    routes['/api/payments/checkout'] = reply({ detail: 'Payments are paused' }, 503);
    fireEvent.click(await screen.findByRole('button', { name: 'Pay Rental Fee Online ($50.00)' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Payments are paused');
    expect(JSON.parse(requests('/api/payments/checkout')[0][1].body)).toEqual({ item_type: 'reservation', item_id: 9, reference_number: 'RES-9' });
  });

  it('does not offer payment before approval or without a fee', async () => {
    await reservationLookup({ status: 'pending' });
    expect(screen.queryByRole('button', { name: /Pay Rental Fee/ })).toBeNull();
    routes['/api/calendar/reservations/public-lookup'] = reply({ id: 9, reservation_number: 'RES-9', facility_name: 'Hall', event_date: '2099-02-03', status: 'approved', payment_status: 'unpaid', fee_amount: '$0.00' });
    fireEvent.click(screen.getByRole('button', { name: 'Check Status' }));
    await screen.findByText('approved');
    expect(screen.queryByRole('button', { name: /Pay Rental Fee/ })).toBeNull();
  });

  it('confirms a held program spot only when asked', async () => {
    history.replaceState(null, '', '/?program=4&confirm_registration=tok');
    routes['/api/calendar/programs/4/register'] = reply({ registration_number: 'REG-1', program_title: 'Camp', status: 'confirmed' }, 201);
    render(<CalendarPublicTab />);
    const button = await screen.findByRole('button', { name: 'Confirm My Spot' });
    expect(requests('/api/calendar/programs/4/register')).toEqual([]);
    fireEvent.click(button);
    expect(await screen.findByText('REG-1: your spot in Camp is confirmed.')).toBeInTheDocument();
    expect(JSON.parse(requests('/api/calendar/programs/4/register')[0][1].body)).toEqual({ confirm_token: 'tok' });
    expect(location.search).toBe('');
  });

  it('explains a rejected request in words', async () => {
    routes['/api/calendar/reservations/public'] = validation;
    render(<CalendarPublicTab />);
    const submit = await screen.findByRole('button', { name: 'Submit Reservation Request' });
    fireEvent.submit(submit.closest('form'));
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Field required');
    expect(alert).not.toHaveTextContent('[object Object]');
  });

  it('tells the resident to open the emailed link before the request counts', async () => {
    routes['/api/calendar/reservations/public'] = reply({ reservation_number: 'RES-1', facility_name: 'Hall', event_date: '2099-02-03', needs_email_confirmation: true }, 201);
    render(<CalendarPublicTab />);
    const email = await screen.findByLabelText('Email');
    fireEvent.change(email, { target: { value: 'resident@example.com' } });
    fireEvent.submit(email.closest('form'));
    expect(await screen.findByText(/We sent an email to resident@example.com/)).toHaveTextContent('The date is not held for you until then.');
  });

  it('says when the calendar cannot be loaded', async () => {
    const working = routes['/api/calendar/public'];
    routes['/api/calendar/public'] = reply({ detail: 'Busy' }, 503);
    render(<CalendarPublicTab />);
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('The calendar could not be loaded: Busy');
    routes['/api/calendar/public'] = working;
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('Reserve a City Facility')).toBeInTheDocument();
  });

  it('offers payment for a confirmed program registration', async () => {
    routes['/api/calendar/programs/public'] = reply([{ id: 4, title: 'Camp', category: 'Camp', start_date: '2099-01-01', capacity: 5, is_full: true, status: 'open', fee_amount: '$20.00' }]);
    routes['/api/calendar/programs/registrations/public-lookup'] = reply({ id: 6, registration_number: 'REG-6', program_title: 'Camp', status: 'confirmed', payment_status: 'unpaid', fee_amount: '$20.00' });
    render(<CalendarPublicTab />);
    expect(await screen.findByText('Full (Waitlist open)')).toBeInTheDocument();
    const input = screen.getByLabelText('Registration number (required)');
    fireEvent.change(input, { target: { value: 'REG-6' } });
    fireEvent.submit(input.closest('form'));
    expect(await screen.findByRole('button', { name: 'Pay Registration Fee Online ($20.00)' })).toBeInTheDocument();
    expect(document.body).not.toHaveTextContent('undefined');
  });
});

describe('FormsPublicTab', () => {
  const poll = { id: 1, title: 'Park poll', form_kind: 'poll', allow_anonymous: true, show_poll_results: true, fields: [], poll_results: { total_votes: 1, tallies: { q1: { Yes: 1 } }, labels: { q1: 'Build a new park?' } } };
  const form = { id: 2, title: 'Records', form_kind: 'form', allow_anonymous: true, fields: [], description: '' };

  it('names the question above each poll result', async () => {
    routes['/api/forms/public'] = reply([poll]);
    render(<FormsPublicTab initialItemId="1" />);
    expect(await screen.findByRole('heading', { name: 'Build a new park?' })).toBeInTheDocument();
  });

  it('labels informal polls and asks for sign-in on the others', async () => {
    routes['/api/forms/public'] = reply([poll, { ...poll, id: 3, title: 'Budget poll', allow_anonymous: false }]);
    const { unmount } = render(<FormsPublicTab initialItemId="1" />);
    expect(await screen.findByText(/This is an informal poll/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Submit Vote' })).toBeEnabled();
    unmount();
    const second = render(<FormsPublicTab initialItemId="3" />);
    expect(await screen.findByText(/Each person can vote once\. Sign in/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Submit Vote' })).toBeDisabled();
    second.unmount();
    render(<FormsPublicTab me={{ username: 'resident' }} initialItemId="3" />);
    expect(await screen.findByRole('button', { name: 'Submit Vote' })).toBeEnabled();
  });

  it('submits once and then puts the form away', async () => {
    routes['/api/forms/public'] = reply([form]);
    routes['/api/forms/public/2/submit'] = reply({ ok: true });
    render(<FormsPublicTab initialItemId="2" />);
    const el = (await screen.findByRole('button', { name: 'Submit Form' })).closest('form');
    fireEvent.submit(el);
    fireEvent.submit(el);
    expect(await screen.findByText('Thank you! Your form has been submitted.')).toBeInTheDocument();
    expect(requests('/api/forms/public/2/submit')).toHaveLength(1);
    expect(screen.queryByRole('button', { name: 'Submit Form' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Submit Another Response' }));
    expect(screen.getByRole('button', { name: 'Submit Form' })).toBeInTheDocument();
  });

  it('does not call a failed load an empty list', async () => {
    routes['/api/forms/public'] = reply({ detail: 'Busy' }, 503);
    routes['/api/pages/public'] = reply({ detail: 'Busy' }, 503);
    render(<><FormsPublicTab /><PagesPublicTab /></>);
    await waitFor(() => expect(screen.getAllByRole('alert')).toHaveLength(2));
    expect(screen.queryByText('No active forms or polls right now.')).toBeNull();
    expect(screen.queryByText(/No city information pages/)).toBeNull();
  });
});

describe('Public home widgets', () => {
  it('offers email alerts only and reports an email that was not sent', async () => {
    routes['/api/subscriptions/topics'] = reply({ topics: [{ id: 'agendas', label: 'Agendas' }] });
    routes['/api/subscriptions/subscribe'] = reply({ email_sent: false, message: 'The confirmation email could not be sent.' });
    render(<NotifyMeCard />);
    const email = await screen.findByRole('textbox');
    expect(screen.queryByText(/SMS|text message/i)).toBeNull();
    fireEvent.change(email, { target: { value: 'resident@example.com' } });
    fireEvent.submit(email.closest('form'));
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be sent');
    expect(email).toHaveValue('resident@example.com');
  });

  it('says when search is not available', async () => {
    routes['/api/public/search'] = reply({ detail: 'Busy' }, 503);
    render(<GlobalSearchBar />);
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'trash' } });
    fireEvent.click(screen.getByRole('button', { name: 'Search' }));
    expect(await screen.findByText(/Search is not available right now: Busy/)).toBeInTheDocument();
  });
});
