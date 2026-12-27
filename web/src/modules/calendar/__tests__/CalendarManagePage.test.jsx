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

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

describe('events and lists', () => {
  const event = (id, over = {}) => ({ id, title: `Event ${id}`, event_date: '2099-01-01', start_time: '', end_time: '', location: '', category: 'Community Event', description: '', is_public: true, ...over });
  const reservation = (id, over = {}) => ({ id, reservation_number: `RES-${id}`, facility_name: 'Hall', event_date: '2020-01-01', fee_amount: '$5.00', payment_status: 'unpaid', status: 'pending', ...over });
  let events;
  let reservations;
  let failing;
  let mailOn;
  const calls = (method) => mockApi.mock.calls.filter(([, o]) => o?.method === method);
  const show = (tab) => render(<ToastProvider><CalendarManagePage initialTab={tab} /></ToastProvider>);

  beforeEach(() => {
    failing = false;
    mailOn = true;
    events = [event(1, { start_time: 'Noon', end_time: '2:00 PM', location: 'Park' })];
    reservations = [];
    history.replaceState(null, '', '/app/calendar-manage');
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts) => {
      if (opts?.method) return {};
      if (failing) throw new Error('Server unavailable');
      if (path === '/api/notifications/mail-status') return { configured: mailOn };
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
    reservations = [reservation(1, { city_conflict: 'Overlaps “Parks Committee” from 18:00 to 20:00' })];
    show('reservations');
    expect(await screen.findByText('Overlaps “Parks Committee” from 18:00 to 20:00')).toBeInTheDocument();
  });

  it('shows a clash once more before approving over it', async () => {
    reservations = [reservation(7, { event_date: '2099-05-05', city_conflict: '“Regular Meeting” meets that day, and no Meeting Location is set.' })];
    show('reservations');
    const approve = await screen.findByRole('button', { name: 'Approve reservation RES-7' });
    fireEvent.click(approve);
    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveTextContent('no Meeting Location is set');
    fireEvent.click(within(dialog).getByRole('button', { name: 'Go Back' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(calls('PATCH')).toHaveLength(0);
    fireEvent.click(approve);
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Approve Reservation' }));
    await waitFor(() => expect(calls('PATCH')).toHaveLength(1));
    expect(JSON.parse(calls('PATCH')[0][1].body)).toEqual({ status: 'approved' });
  });

  it('names another request for the same time in the list, and again before approving', async () => {
    const note = 'RES-6 (sent earlier) also asks for this time.';
    reservations = [reservation(7, { other_requests: note })];
    show('reservations');
    expect(await screen.findByText(note)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Approve reservation RES-7' }));
    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveTextContent(note);
    expect(calls('PATCH')).toHaveLength(0);
    fireEvent.click(within(dialog).getByRole('button', { name: 'Approve Reservation' }));
    await waitFor(() => expect(calls('PATCH')).toHaveLength(1));
  });

  it('names the other request only when a cancelled reservation is about to be restored', async () => {
    const note = 'RES-8 (sent later) also asks for this time.';
    reservations = [reservation(7, { status: 'cancelled', other_requests: note })];
    show('reservations');
    const restore = await findRowAction('Restore reservation RES-7');
    expect(screen.queryByText(note)).toBeNull();
    fireEvent.click(restore);
    expect(await screen.findByRole('dialog')).toHaveTextContent(note);
    expect(calls('PATCH')).toHaveLength(0);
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
  });

  it('asks before an event is removed', async () => {
    show('events');
    fireEvent.click(await findRowAction('Delete event Event 1'));
    const dialog = await screen.findByRole('dialog');
    expect(calls('DELETE')).toHaveLength(0);
    fireEvent.click(within(dialog).getByRole('button', { name: /remove|delete/i }));
    await waitFor(() => expect(calls('DELETE')).toHaveLength(1));
  });

  it.each([['Cancel Reservation', 'Cancel Reservation', 'cancelled'], ['Decline reservation RES-7', 'Decline Reservation', 'declined']])('%s says what will happen, and does nothing until agreed to', async (action, confirm, status) => {
    reservations = [reservation(7, { requester_name: 'Pat Doe', requester_email: 'pat@example.com', event_date: '2099-05-05' })];
    show('reservations');
    fireEvent.click(await findRowAction(action));
    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveTextContent('RES-7');
    expect(dialog).toHaveTextContent(/Hall on .*, for Pat Doe\. .*pat@example.com is emailed/);
    fireEvent.click(within(dialog).getByRole('button', { name: 'Go Back' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(calls('PATCH')).toHaveLength(0);
    fireEvent.click(await findRowAction(action));
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: confirm }));
    await waitFor(() => expect(calls('PATCH')).toHaveLength(1));
    expect(JSON.parse(calls('PATCH')[0][1].body)).toEqual({ status });
  });

  it('sends the renter a message with the decision, and shows staff notes to staff only', async () => {
    reservations = [reservation(7, { requester_name: 'Pat Doe', requester_email: 'pat@example.com', event_date: '2099-05-05', staff_notes: 'Broke a window' })];
    show('reservations');
    fireEvent.click(await screen.findByRole('button', { name: 'Approve reservation RES-7' }));
    const dialog = await screen.findByRole('dialog');
    expect(dialog).not.toHaveTextContent('Broke a window');
    fireEvent.change(within(dialog).getByLabelText('Message to the renter (optional, sent in the email)'), { target: { value: ' Bring the key back ' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Approve Reservation' }));
    await waitFor(() => expect(calls('PATCH')).toHaveLength(1));
    expect(JSON.parse(calls('PATCH')[0][1].body)).toEqual({ status: 'approved', message_to_renter: 'Bring the key back' });
  });

  it('does not promise an email while email is not set up', async () => {
    mailOn = false;
    reservations = [reservation(7, { requester_name: 'Pat Doe', requester_email: 'pat@example.com', event_date: '2099-05-05' })];
    show('reservations');
    fireEvent.click(await findRowAction('Cancel Reservation'));
    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveTextContent('Outgoing email is not set up, so tell them yourself.');
    expect(dialog).not.toHaveTextContent('is emailed');
    expect(within(dialog).queryByRole('textbox')).toBeNull();
  });

  it('offers only to reopen a declined request', async () => {
    reservations = [reservation(7, { status: 'declined', event_date: '2099-05-05' })];
    show('reservations');
    const reopen = await findRowAction('Reopen reservation request RES-7');
    expect(screen.queryByRole('button', { name: /^Approve/ })).toBeNull();
    expect(screen.queryByText('Cancel Reservation')).toBeNull();
    fireEvent.click(reopen);
    await waitFor(() => expect(calls('PATCH')).toHaveLength(1));
    expect(JSON.parse(calls('PATCH')[0][1].body)).toEqual({ status: 'pending' });
  });

  it('shows a fee typed without a dollar sign as an amount', async () => {
    reservations = [reservation(7, { fee_amount: '75 + 100 deposit' })];
    show('reservations');
    expect(await screen.findByText('$75.00 + $100.00 deposit')).toBeInTheDocument();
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
        fee_amount: '$50.00',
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
    fireEvent.click(await screen.findByRole('button', { name: 'Approve Reservation' }));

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

  const show = (calendar, initialTab = '') => render(
    <FeaturesContext.Provider value={{ reservations: calendar }}>
      <ToastProvider><CalendarManagePage initialTab={initialTab} /></ToastProvider>
    </FeaturesContext.Provider>,
  );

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
