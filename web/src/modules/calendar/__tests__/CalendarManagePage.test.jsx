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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '../../../core/toast.jsx';
import CalendarManagePage from '../CalendarManagePage.jsx';
import { FeaturesContext } from '../../../core/features.js';
import { findRowAction } from '../../../test/rowMenu.js';
import { itHasAnAddress } from '../../../test/editAddress.js';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

describe('events and lists', () => {
  const event = (id, over = {}) => ({ id, title: `Event ${id}`, event_date: '2099-01-01', start_time: '', end_time: '', location: '', category: 'Community Event', description: '', is_public: true, ...over });
  const reservation = (id, over = {}) => ({ id, reservation_number: `RES-${id}`, facility_name: 'Hall', event_date: '2020-01-01', fee_text: '$5.00', total_cents: 500, payment_status: 'unpaid', status: 'pending', ...over });
  let events;
  let reservations;
  let failing;
  const calls = (method) => mockApi.mock.calls.filter(([, o]) => o?.method === method);
  const show = (tab) => render(<ToastProvider><CalendarManagePage /></ToastProvider>, { at: tab && `/app/calendar-manage/${tab}` });

  beforeEach(() => {
    failing = false;
    events = [event(1, { start_time: 'Noon', end_time: '2:00 PM', location: 'Park' })];
    reservations = [];
    history.replaceState(null, '', '/app/calendar-manage');
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts) => {
      if (opts?.method) return {};
      if (failing) throw new Error('Server unavailable');
      const url = new URL(path, 'http://x');
      const offset = Number(url.searchParams.get('offset'));
      return (url.pathname.endsWith('/events') ? events : reservations).slice(offset, offset + 500);
    });
  });

  it('says when a saved event takes a place that is rented', async () => {
    const answer = mockApi.getMockImplementation();
    mockApi.mockImplementation(async (path, opts) => (opts?.method
      ? { rental_warning: 'Hall is rented then (RES-7)' } : answer(path, opts)));
    show('events');
    fireEvent.click(await screen.findByRole('button', { name: 'Edit event Event 1' }));
    fireEvent.change(screen.getByLabelText('Location'), { target: { value: 'Hall' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Event' }));
    expect(await screen.findByText(/Saved, but Hall is rented then \(RES-7\)/)).toBeInTheDocument();
  });

  it('marks a reservation that a meeting collides with', async () => {
    reservations = [reservation(1, { city_conflict: 'Overlaps “Parks Committee” from 6:00 PM to 8:00 PM' })];
    show('reservations');
    expect(await screen.findByText('Overlaps “Parks Committee” from 6:00 PM to 8:00 PM')).toBeInTheDocument();
  });

  it.each([['city_conflict', '“Regular Meeting” meets that day, and no Meeting Location is set.'], ['other_requests', 'RES-6 (sent earlier) also asks for this time.']])('shows a clash (%s) in the list, and leaves the question to the server', async (field, note) => {
    reservations = [reservation(7, { event_date: '2099-05-05', [field]: note })];
    show('reservations');
    expect(await screen.findByText(note)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Approve reservation RES-7' }));
    await waitFor(() => expect(calls('PATCH')).toHaveLength(1));
    expect(JSON.parse(calls('PATCH')[0][1].body)).toEqual({ status: 'approved' });
  });

  it('uses time pickers and keeps an older text time that was not changed', async () => {
    show('events');
    fireEvent.click(await screen.findByRole('button', { name: 'Edit event Event 1' }));
    expect(screen.getByLabelText('Start Time')).toHaveAttribute('type', 'time');
    expect(screen.getByLabelText('End Time')).toHaveValue('14:00');
    expect(screen.getByText(/Saved as “Noon”/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Location'), { target: { value: 'Library' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Event' }));
    await waitFor(() => expect(calls('PATCH')).toHaveLength(1));
    expect(JSON.parse(calls('PATCH')[0][1].body)).toEqual({ location: 'Library' });
    expect(calls('PATCH')[0][1].opened).toEqual(events[0]);
  });

  it('adds an event, and keeps the typing when it is refused', async () => {
    const answer = mockApi.getMockImplementation();
    let refuse = true;
    mockApi.mockImplementation(async (path, opts) => {
      if (opts?.method && refuse) throw new Error('Try later');
      return answer(path, opts);
    });
    show('events');
    fireEvent.change(await screen.findByLabelText(/^Event Title/), { target: { value: ' Fair ' } });
    fireEvent.change(screen.getByLabelText(/^Date/), { target: { value: '2099-06-01' } });
    fireEvent.click(screen.getByLabelText('Public Event'));
    fireEvent.click(screen.getByRole('button', { name: 'Add Calendar Event' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(screen.getByLabelText(/^Event Title/)).toHaveValue(' Fair ');
    refuse = false;
    fireEvent.click(screen.getByRole('button', { name: 'Add Calendar Event' }));
    await waitFor(() => expect(screen.getByLabelText(/^Event Title/)).toHaveValue(''));
    expect(JSON.parse(calls('POST')[1][1].body)).toEqual({
      title: 'Fair', event_date: '2099-06-01', start_time: '', end_time: '', location: '', category: 'Community Event', description: '', is_public: false,
    });
    expect(screen.getByLabelText('Public Event')).toBeChecked();
  });

  it('keeps what was typed about a reservation when it is refused', async () => {
    reservations = [reservation(7, { event_date: '2099-05-05' })];
    const answer = mockApi.getMockImplementation();
    mockApi.mockImplementation(async (path, opts) => { if (opts?.method) throw new Error('Try later'); return answer(path, opts); });
    show('reservations');
    fireEvent.click(await findRowAction('Edit or Write to Renter'));
    const dialog = await screen.findByRole('dialog');
    fireEvent.change(within(dialog).getByLabelText('Staff Notes'), { target: { value: 'Called' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }));
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Try later');
    expect(within(dialog).getByLabelText('Staff Notes')).toHaveValue('Called');
  });

  it('adds an event that repeats until a day', async () => {
    const answer = mockApi.getMockImplementation();
    mockApi.mockImplementation(async (path, opts) => (opts?.method === 'POST' ? event(5, { in_series: true, how_many_added: 12 }) : answer(path, opts)));
    show('events');
    fireEvent.change(await screen.findByLabelText(/^Event Title/), { target: { value: 'Market' } });
    fireEvent.change(screen.getByLabelText(/^Date/), { target: { value: '2099-06-02' } });
    expect(screen.queryByLabelText(/^Repeats Until/)).toBeNull();
    fireEvent.change(screen.getByLabelText('Repeats'), { target: { value: 'monthly' } });
    fireEvent.change(screen.getByLabelText(/^Repeats Until/), { target: { value: '2100-05-31' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add Calendar Event' }));
    await waitFor(() => expect(calls('POST')).toHaveLength(1));
    expect(JSON.parse(calls('POST')[0][1].body)).toMatchObject({ title: 'Market', repeats: 'monthly', repeats_until: '2100-05-31' });
    expect(await screen.findByText('12 calendar events added')).toBeInTheDocument();
  });

  it('deletes an event that repeats together with the later ones', async () => {
    events = [event(1, { in_series: true })];
    show('events');
    fireEvent.click(await findRowAction(/^Delete event Event 1 on .* and later ones$/));
    await waitFor(() => expect(calls('DELETE')).toHaveLength(1));
    expect(calls('DELETE')[0][0]).toBe('/api/calendar/events/1?and_later=true');
  });

  it('deletes an event, which the server asks about', async () => {
    show('events');
    fireEvent.click(await findRowAction('Delete event Event 1'));
    await waitFor(() => expect(calls('DELETE')).toHaveLength(1));
  });

  it.each([['Cancel Reservation', 'cancelled'], ['Decline reservation RES-7', 'declined']])('%s says afterwards whether the renter was emailed', async (action, status) => {
    reservations = [reservation(7, { event_date: '2099-05-05' })];
    const answer = mockApi.getMockImplementation();
    mockApi.mockImplementation(async (path, opts) => (opts?.method ? { told: 'pat@example.com was emailed.' } : answer(path, opts)));
    show('reservations');
    fireEvent.click(await findRowAction(action));
    expect(await screen.findByText(`RES-7 ${status}. pat@example.com was emailed.`)).toBeInTheDocument();
    expect(JSON.parse(calls('PATCH')[0][1].body)).toEqual({ status });
  });

  it('sends the renter a message with a decision, and only with one', async () => {
    reservations = [reservation(7, { event_date: '2099-05-05', staff_notes: 'Broke a window' })];
    show('reservations');
    fireEvent.click(await findRowAction('Edit or Write to Renter'));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).queryByLabelText(/Message to the renter/)).toBeNull();
    fireEvent.change(within(dialog).getByLabelText('Decision'), { target: { value: 'approved' } });
    fireEvent.change(within(dialog).getByLabelText('Message to the renter (optional, sent in the email)'), { target: { value: ' Bring the key back ' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(calls('PATCH')).toHaveLength(1));
    expect(JSON.parse(calls('PATCH')[0][1].body)).toEqual({ status: 'approved', message_to_renter: 'Bring the key back' });
  });

  it('sends only the amount that was changed, as it was typed', async () => {
    reservations = [reservation(7, { fee_cents: 7500, deposit_cents: 10000, event_date: '2099-05-05' })];
    show('reservations');
    fireEvent.click(await findRowAction('Edit or Write to Renter'));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByLabelText('Fee Amount')).toHaveValue('$75.00');
    const deposit = within(dialog).getByLabelText('Refundable Deposit');
    expect(deposit).toHaveValue('$100.00');
    fireEvent.change(deposit, { target: { value: '50' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(calls('PATCH')).toHaveLength(1));
    expect(JSON.parse(calls('PATCH')[0][1].body)).toEqual({ deposit_cents: '50' });
  });

  it('drops the message when the decision is taken back', async () => {
    reservations = [reservation(7, { event_date: '2099-05-05' })];
    show('reservations');
    fireEvent.click(await findRowAction('Edit or Write to Renter'));
    const dialog = await screen.findByRole('dialog');
    const decision = within(dialog).getByLabelText('Decision');
    fireEvent.change(decision, { target: { value: 'declined' } });
    fireEvent.change(within(dialog).getByLabelText(/Message to the renter/), { target: { value: 'Sorry' } });
    fireEvent.change(decision, { target: { value: '' } });
    fireEvent.change(within(dialog).getByLabelText('Staff Notes'), { target: { value: 'Called' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(calls('PATCH')).toHaveLength(1));
    expect(JSON.parse(calls('PATCH')[0][1].body)).toEqual({ staff_notes: 'Called' });
  });

  it.each([
    ['declined', false, 'Restore as Pending'], ['cancelled', false, 'Restore as Pending'], ['cancelled', true, 'Restore as Approved'],
  ])('offers only to restore a %s reservation (approved before: %s)', async (status, approved_before_end, label) => {
    reservations = [reservation(7, { status, approved_before_end, event_date: '2099-05-05' })];
    show('reservations');
    const restore = await findRowAction('Restore reservation RES-7');
    expect(restore).toHaveTextContent(label);
    expect(screen.queryByRole('button', { name: /^Approve/ })).toBeNull();
    expect(screen.queryByText('Cancel Reservation')).toBeNull();
    fireEvent.click(restore);
    await waitFor(() => expect(calls('PATCH')).toHaveLength(1));
    expect(JSON.parse(calls('PATCH')[0][1].body)).toEqual({ status: 'restored' });
  });

  it('shows the fee and the deposit, and how the fee was worked out', async () => {
    reservations = [reservation(7, { fee_text: '$75.00 + $100.00 deposit', total_cents: 17500, fee_note: '$25.00 per hour for 3 hours' })];
    show('reservations');
    expect(await screen.findByText('$75.00 + $100.00 deposit')).toBeInTheDocument();
    expect(screen.getByText('$25.00 per hour for 3 hours')).toBeInTheDocument();
  });

  it('gives no number of programs until they have loaded', async () => {
    show('events');
    await screen.findByRole('tab', { name: 'City Events & Closures (1)' });
    const tab = screen.getByRole('tab', { name: 'Programs & Activities' });
    reservations = [{ id: 1, title: 'Swim', category: 'Recreation', status: 'open', capacity: 5, start_date: '2099-06-01' }];
    fireEvent.click(tab);
    expect(await screen.findByRole('tab', { name: 'Programs & Activities (1)' })).toBeInTheDocument();
  });

  it('lists upcoming reservations first, however many old ones there are', async () => {
    reservations = [...Array.from({ length: 520 }, (_, i) => reservation(i + 1)), reservation(900, { event_date: '2099-05-05' })];
    show('reservations');
    expect(await screen.findByRole('tab', { name: 'Facility Reservations (521)' })).toBeInTheDocument();
    expect(screen.getAllByRole('row')[1]).toHaveTextContent('RES-900');
  });

  it('says when the calendar cannot be loaded', async () => {
    failing = true;
    show('reservations');
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Server unavailable');
    expect(screen.queryByText('No facility reservations found.')).toBeNull();
    failing = false;
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('No facility reservations found.')).toBeInTheDocument();
  });
});

describe('approving a reservation', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  it('loads pending reservations and approves a reservation', async () => {
    let reservations = [
      {
        id: 12,
        reservation_number: 'RES-2026-0012',
        facility_name: 'Park Pavilion',
        event_date: '2026-12-20',
        rental_mode: 'hourly',
        start_time: '10:00',
        end_time: '12:00',
        event_title: 'Family Picnic',
        requester_name: 'Sam Park',
        requester_email: 'sam@example.com',
        fee_text: '$50.00', total_cents: 5000,
        payment_status: 'unpaid',
        status: 'pending',
      },
    ];

    mockApi.mockImplementation(async (path, opts) => {
      if (path.startsWith('/api/calendar/reservations?')) return reservations;
      if (path.startsWith('/api/calendar/events?')) return [];
      if (path === '/api/calendar/reservations/12' && opts?.method === 'PATCH') {
        const body = JSON.parse(opts.body);
        reservations = [{ ...reservations[0], ...body }];
        return reservations[0];
      }
      return {};
    });

    render(<ToastProvider><CalendarManagePage /></ToastProvider>);

    await waitFor(() => {
      expect(screen.getByText('RES-2026-0012')).toBeInTheDocument();
      expect(screen.getByText('Family Picnic')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /approve/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/calendar/reservations/12',
        expect.objectContaining({
          method: 'PATCH',
          body: JSON.stringify({ status: 'approved' }),
        }),
      );
    });
  });
});

describe('switched-off calendar features', () => {
  beforeEach(() => {
    history.replaceState(null, '', '/app/calendar-manage');
    mockApi.mockReset();
    mockApi.mockImplementation(async () => []);
  });

  const show = (calendar, tab = '') => render(
    <FeaturesContext.Provider value={{ reservations: calendar }}>
      <ToastProvider><CalendarManagePage /></ToastProvider>
    </FeaturesContext.Provider>, { at: tab && `/app/calendar-manage/${tab}` });

  it('leaves only events, and asks the server for nothing else', async () => {
    show({ reservations: false, programs: false }, 'programs');
    expect(await screen.findByRole('tab', { name: /City Events/ })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getAllByRole('tab')).toHaveLength(1);
    expect(await screen.findByText('No custom calendar events added yet.')).toBeInTheDocument();
    expect(mockApi.mock.calls.every(([path]) => path.startsWith('/api/calendar/events'))).toBe(true);
  });

  it('keeps the other tabs when one is off', async () => {
    show({ programs: false });
    expect(await screen.findByRole('tab', { name: /Facility Reservations/ })).toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: /Programs/ })).not.toBeInTheDocument();
  });
});

describe('the address of a reservation being edited', () => {
  const show = () => {
    mockApi.mockReset();
    mockApi.mockImplementation(async (path) => (path.includes('/reservations')
      ? [{ id: 7, reservation_number: 'RES-7', facility_name: 'Hall', event_date: '2099-01-01', fee_text: '$5.00', total_cents: 500, payment_status: 'unpaid', status: 'pending' }] : []));
    render(<ToastProvider><CalendarManagePage /></ToastProvider>);
  };
  itHasAnAddress({
    base: '/app/calendar-manage/reservations', edit: 'reservation-7', show, form: 'Staff Notes',
    press: async () => fireEvent.click(await findRowAction(/^Edit or Write to Renter/)),
  });
});
