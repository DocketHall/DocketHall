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
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { reply, stubFetch } from '../../../test/fetch.js';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import { formatDateOnly } from '../../../core/format.js';
import CalendarPublicTab from '../CalendarPublicTab.jsx';
import { refuseWithoutContact } from '../../../test/contact.js';
import { CONTACT_NEEDED } from '../../../core/contactLimits.js';

describe('reservations and programs', () => {
  let routes;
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

  const reservationLookup = async (over) => {
    routes['/api/calendar/reservations/public-lookup'] = reply({ id: 9, reservation_number: 'RES-9', facility_name: 'Hall', event_date: '2099-02-03', status: 'approved', payment_status: 'unpaid', fee_text: '$50.00', total_cents: 5000, ...over });
    render(<><ConfirmDialogHost /><CalendarPublicTab /></>);
    fireEvent.change(await screen.findByLabelText('Reservation number (required)'), { target: { value: 'RES-9' } });
    fireEvent.click(screen.getByRole('button', { name: 'Check Status' }));
    await screen.findByText('RES-9');
  };

  it('opens at the day in the address, and at the next one', async () => {
    const event = (event_date, title) => ({ kind: 'event', uid: `event-${title}`, title, event_date });
    routes['/api/calendar/public'] = reply({ facilities: [], booked_slots: [], items: [event('2019-07-04', 'Parade'), event('2031-03-05', 'Fair')] });
    const { rerender } = render(<CalendarPublicTab mode="calendar" day="2019-07-04" />);
    const heading = await screen.findByRole('heading', { name: /4 Jul 2019/ });
    expect(heading.parentElement).toHaveTextContent('Parade');
    rerender(<CalendarPublicTab mode="calendar" day="2031-03-05" />);
    expect((await screen.findByRole('heading', { name: /5 Mar 2031/ })).parentElement).toHaveTextContent('Fair');
    expect(requests('/api/calendar/public').map(([url]) => url.split('=')[1])).toEqual(['2019-07', '2031-03']);
    fireEvent.click(screen.getByRole('button', { name: 'Next month' }));
    expect(await screen.findByText('April 2031')).toBeInTheDocument();
    expect(screen.queryByText(/^That day was not found/)).toBeNull();
  });

  it('shows what the server says the request costs, and asks again when the hours change', async () => {
    const hourly = { ...facility, hourly_fee: '$150.00 + $100.00 per hour', hour_rounding: 'up' };
    routes['/api/calendar/facilities/public'] = reply({ facilities: [hourly], booked_slots: [] });
    routes['/api/calendar/facilities/public/1/price'] = reply({ total_cents: 5000, total_text: '$50.00', detail: '' });
    render(<CalendarPublicTab mode="facility" facilityId={1} />);
    expect(await screen.findByText(/^Total for this request: \$50.00/)).toBeInTheDocument();
    expect(screen.getByText('Part of an hour is charged as a whole hour.')).toBeInTheDocument();
    routes['/api/calendar/facilities/public/1/price'] = reply({ total_cents: 45000, total_text: '$450.00', detail: 'for 3 hours' });
    fireEvent.change(screen.getByLabelText(/^Rental Type/), { target: { value: 'hourly' } });
    fireEvent.change(screen.getByLabelText(/^Start Time/), { target: { value: '12:00' } });
    fireEvent.change(screen.getByLabelText(/^End Time/), { target: { value: '11:00' } });
    expect(screen.queryByText(/^Total for this request: \$50.00/)).toBeNull();
    fireEvent.change(screen.getByLabelText(/^End Time/), { target: { value: '15:00' } });
    expect(await screen.findByText(/^Total for this request: \$450.00/)).toBeInTheDocument();
    expect(requests('/api/calendar/facilities/public/1/price').at(-1)[0]).toContain('rental_mode=hourly&start_time=12%3A00&end_time=15%3A00');
  });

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
    routes['/api/calendar/reservations/public-lookup'] = reply({ id: 9, reservation_number: 'RES-9', facility_name: 'Hall', event_date: '2099-02-03', status: 'approved', payment_status: 'unpaid', fee_text: 'Free', total_cents: 0 });
    fireEvent.click(screen.getByRole('button', { name: 'Check Status' }));
    await screen.findByText('Approved');
    expect(screen.queryByRole('button', { name: /Pay Rental Fee/ })).toBeNull();
  });

  it('confirms a held program spot only when asked', async () => {
    history.replaceState(null, '', '/?program=4&confirm_registration=tok');
    routes['/api/calendar/programs/4/register'] = reply({ registration_number: 'REG-1', program_title: 'Camp', status: 'confirmed' }, 201);
    render(<CalendarPublicTab />);
    const button = await screen.findByRole('button', { name: 'Confirm My Spot' });
    expect(requests('/api/calendar/programs/4/register')).toEqual([]);
    fireEvent.click(button);
    expect(await screen.findByRole('heading', { name: 'REG-1: your spot in Camp is confirmed.' })).toBeInTheDocument();
    expect(JSON.parse(requests('/api/calendar/programs/4/register')[0][1].body)).toEqual({ confirm_token: 'tok' });
    expect(location.search).toBe('');
  });

  it('explains a rejected request in words', async () => {
    routes['/api/calendar/reservations/public'] = validation;
    render(<CalendarPublicTab />);
    const submit = await screen.findByRole('button', { name: 'Submit Reservation Request' });
    refuseWithoutContact('requester_email', 'requester_phone');
    fireEvent.submit(submit.closest('form'));
    expect(await screen.findByRole('alert')).toHaveTextContent(CONTACT_NEEDED);
    expect(screen.getByLabelText('Phone')).toBeInvalid();
    fireEvent.change(screen.getByLabelText('Phone'), { target: { value: '555-010-0100' } });
    fireEvent.submit(submit.closest('form'));
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('This is required'));
    const alert = screen.getByRole('alert');
    expect(alert).not.toHaveTextContent('[object Object]');
  });

  it('tells the resident to open the emailed link before the request counts', async () => {
    routes['/api/calendar/reservations/public'] = reply({ reservation_number: 'RES-1', facility_name: 'Hall', event_date: '2099-02-03', needs_email_confirmation: true }, 201);
    render(<CalendarPublicTab />);
    const email = await screen.findByLabelText('Email');
    fireEvent.change(email, { target: { value: 'resident@example.com' } });
    // As after pressing Enter in the box: the focus is still there when the answer arrives.
    email.focus();
    fireEvent.submit(email.closest('form'));
    expect(await screen.findByText(/We sent an email to resident@example.com/)).toHaveTextContent('The date is not held for you until then.');
    // The focus moves just after the message is drawn.
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Your reservation number is RES-1' })).toHaveFocus());
  });

  it('sends the hours and the contact details, and keeps those details for the next request', async () => {
    sessionStorage.clear();
    routes['/api/calendar/public'] = reply({ facilities: [facility, { ...facility, id: 2, name: 'Barn', hourly_fee: '$10.00' }], items: [], booked_slots: [] });
    routes['/api/calendar/facilities/public/2/price'] = reply({ total_cents: 3500, total_text: '$35.00', detail: '' });
    routes['/api/calendar/reservations/public'] = reply({ reservation_number: 'RES-2', facility_name: 'Barn', event_date: '2099-02-03' }, 201);
    render(<CalendarPublicTab />);
    fireEvent.click(await screen.findByRole('button', { name: 'Select Barn' }));
    const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
    type(/^Event Date/, '2099-02-03');
    type('Rental Type', 'hourly');
    type(/^End Time/, '12:30');
    type(/^Event Type/, ' Picnic ');
    type(/^Your Name/, 'Pat');
    type('Phone', '555-010-0100');
    expect(await screen.findByText(/^Total for this request/)).toHaveTextContent('$35.00');
    fireEvent.click(screen.getByRole('button', { name: 'Submit Reservation Request' }));
    await screen.findByRole('heading', { name: 'Your reservation number is RES-2' });
    expect(JSON.parse(requests('/api/calendar/reservations/public')[0][1].body)).toEqual({
      facility_id: 2, event_date: '2099-02-03', rental_mode: 'hourly', start_time: '09:00', end_time: '12:30',
      event_title: 'Picnic', requester_name: 'Pat', requester_email: '', requester_phone: '555-010-0100', notes: '', agreement: '',
    });
    // The kept details come back just after the confirmation is drawn.
    expect(await screen.findByLabelText(/^End Time/)).toHaveValue('12:30');
    expect(screen.getByLabelText(/^Event Type/)).toHaveValue('');
    expect(screen.getByLabelText(/^Your Name/)).toHaveValue('Pat');
    expect(screen.getByLabelText('Reservation number (required)')).toHaveValue('RES-2');
  });

  it('asks for the agreement of the facility that is chosen', async () => {
    const [hall, barn] = [{ ...facility, agreement: 'No fires.' }, { ...facility, id: 2, name: 'Barn', agreement: 'No animals.' }];
    routes['/api/calendar/public'] = reply({ facilities: [hall, barn], items: [], booked_slots: [] });
    routes['/api/calendar/reservations/public'] = reply({ reservation_number: 'RES-3', facility_name: 'Barn', event_date: '2099-02-03' }, 201);
    render(<CalendarPublicTab />);
    const box = () => screen.getByRole('checkbox', { name: /^I have read this agreement/ });
    expect(await screen.findByRole('button', { name: 'Selected Hall' })).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Rental agreement' })).toHaveTextContent('No fires.');
    fireEvent.click(box());
    expect(box()).toBeChecked();
    fireEvent.click(screen.getByRole('button', { name: 'Select Barn' }));
    expect(screen.getByRole('region', { name: 'Rental agreement' })).toHaveTextContent('No animals.');
    expect(box()).not.toBeChecked();
    expect(box()).toBeRequired();
    fireEvent.click(box());
    fireEvent.change(screen.getByLabelText(/^Event Date/), { target: { value: '2099-02-03' } });
    fireEvent.change(screen.getByLabelText(/^Your Name/), { target: { value: 'Pat' } });
    fireEvent.change(screen.getByLabelText('Phone'), { target: { value: '555-010-0100' } });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Reservation Request' }));
    await screen.findByRole('heading', { name: 'Your reservation number is RES-3' });
    expect(JSON.parse(requests('/api/calendar/reservations/public')[0][1].body)).toMatchObject({ facility_id: 2, agreement: 'No animals.' });
  });

  it('does not send a request for hours that are taken', async () => {
    routes['/api/calendar/public'] = reply({
      facilities: [facility], items: [], booked_slots: [{ facility_id: 1, event_date: '2099-02-03', rental_mode: 'full_day', start_time: '', end_time: '' }],
    });
    render(<CalendarPublicTab />);
    const date = await screen.findByLabelText(/^Event Date/);
    fireEvent.change(date, { target: { value: '2099-02-03' } });
    expect(screen.getByRole('alert')).toHaveTextContent('Hall is taken all day');
    fireEvent.submit(date.closest('form'));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Submit Reservation Request' })).toBeInTheDocument());
    expect(requests('/api/calendar/reservations/public')).toEqual([]);
  });

  it('shows which days of one facility are open, and takes the date from the day pressed', async () => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(2030, 4, 10, 12) });
    try {
      const slot = (facility_id, event_date, over = {}) => ({ facility_id, event_date, rental_mode: 'full_day', start_time: '', end_time: '', ...over });
      routes['/api/calendar/facilities/public'] = reply({
        facilities: [{ ...facility, hourly_fee: '$10.00' }],
        booked_slots: [slot(1, '2030-05-20'), slot(2, '2030-05-21'), slot(1, '2030-05-22', { rental_mode: 'hourly', start_time: '09:00', end_time: '11:00' }), slot(1, '2030-06-01')],
      });
      render(<CalendarPublicTab mode="facility" facilityId={1} />);
      expect(await screen.findByText('Booked')).toHaveTextContent('Booked');
      expect(screen.getByText('Booked').parentElement).toHaveTextContent('20Booked');
      expect(screen.queryByRole('button', { name: /^20/ })).toBeNull();
      expect(screen.queryByRole('button', { name: /^9/ })).toBeNull();
      expect(screen.getByRole('button', { name: /^22\s*Taken 9:00 AM/ })).toBeInTheDocument();
      fireEvent.click(screen.getByRole('button', { name: /^21\s*Open$/ }));
      expect(screen.getByLabelText(/^Event Date/)).toHaveValue('2030-05-21');
      expect(screen.getByRole('button', { name: /^21/ })).toHaveAttribute('aria-pressed', 'true');
      fireEvent.click(screen.getByRole('button', { name: 'Next month' }));
      expect(screen.getByText('Booked').parentElement).toHaveTextContent('1Booked');
      expect(requests('/api/calendar/facilities/public')).toHaveLength(1);
    } finally {
      vi.useRealTimers();
    }
  });

  it('does not offer a day held by a request that staff have not answered', async () => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(2030, 4, 10, 12) });
    try {
      const slot = (event_date, over = {}) => ({ facility_id: 1, event_date, rental_mode: 'full_day', start_time: '', end_time: '', pending: true, ...over });
      const hours = { rental_mode: 'hourly', start_time: '09:00', end_time: '11:00' };
      routes['/api/calendar/facilities/public'] = reply({
        facilities: [{ ...facility, hourly_fee: '$10.00' }],
        booked_slots: [slot('2030-05-20'), slot('2030-05-22', hours), slot('2030-05-23', hours), slot('2030-05-23', { pending: false })],
      });
      render(<CalendarPublicTab mode="facility" facilityId={1} />);
      expect((await screen.findByText('Pending')).parentElement).toHaveTextContent('20Pending');
      expect(screen.queryByRole('button', { name: /^20/ })).toBeNull();
      expect(screen.getByRole('button', { name: /^22\s*Taken 9:00 AM.*\(pending\)$/ })).toBeInTheDocument();
      expect(screen.getByText('Booked').parentElement).toHaveTextContent('23Booked');
      fireEvent.change(screen.getByLabelText(/^Event Date/), { target: { value: '2030-05-20' } });
      expect(screen.getByRole('alert')).toHaveTextContent(/held on .* for a request that staff have not answered yet/);
      fireEvent.change(screen.getByLabelText(/^Event Date/), { target: { value: '2030-05-23' } });
      expect(screen.getByRole('alert')).toHaveTextContent('is taken all day');
    } finally {
      vi.useRealTimers();
    }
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
    routes['/api/calendar/programs/public'] = reply([{ id: 4, title: 'Camp', category: 'Camp', start_date: '2099-01-01', capacity: 5, is_full: true, status: 'open', fee_text: '$20.00' }]);
    routes['/api/calendar/programs/registrations/public-lookup'] = reply({ id: 6, registration_number: 'REG-6', program_title: 'Camp', status: 'confirmed', payment_status: 'unpaid', fee_text: '$20.00', total_cents: 2000 });
    render(<CalendarPublicTab />);
    expect(await screen.findByText('Full (Waitlist open)')).toBeInTheDocument();
    const input = screen.getByLabelText('Registration number (required)');
    fireEvent.change(input, { target: { value: 'REG-6' } });
    fireEvent.submit(input.closest('form'));
    expect(await screen.findByRole('button', { name: 'Pay Registration Fee Online ($20.00)' })).toBeInTheDocument();
    expect(document.body).not.toHaveTextContent('undefined');
  });
});

describe('month table and facilities', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
    document.title = '';
  });

  it('is a table of the month, and a chosen day lists everything on it', async () => {
    const now = new Date();
    const day = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-15`;
    const weekday = new Date(`${day}T12:00:00`).toLocaleDateString('en-US', { weekday: 'long' });
    stubFetch({
      '/api/calendar/public': {
        facilities: [],
        items: [{ uid: 'r1', event_date: day, kind: 'reservation', category: 'Pavilion', title: 'Private rental of the pavilion' }],
      },
    });
    render(<CalendarPublicTab />);
    const table = await screen.findByRole('table', { name: /^Events in / });
    expect(table.querySelectorAll('th[scope="col"]')).toHaveLength(7);
    fireEvent.click(screen.getByRole('button', { name: `15 ${weekday} — ${formatDateOnly(day)}, 1 event` }));
    expect(screen.getByRole('region', { name: /15/ })).toHaveTextContent('Booked: Private rental of the pavilion — Pavilion');
  });

  it('names the facility on each Select button', async () => {
    stubFetch({ '/api/calendar/public': { facilities: [{ id: 1, name: 'Village Hall', daily_fee: '$50' }], items: [] } });
    render(<CalendarPublicTab />);
    const select = await screen.findByRole('button', { name: /^Select(ed)? Village Hall$/ });
    fireEvent.click(select);
    expect(select).toHaveAttribute('aria-pressed', 'true');
  });
});
