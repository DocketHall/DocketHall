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
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import CalendarPrefsPage from '../CalendarPrefsPage.jsx';
import { rowAction } from '../../../test/rowMenu.js';

const mockApi = vi.fn();
const mockConfirm = vi.fn();
const mockToast = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));
vi.mock('../../../core/ConfirmDialog.jsx', async (original) => ({ ...(await original()), confirmAction: (...args) => mockConfirm(...args) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));

const FACILITIES = '/api/calendar/facilities';
const NOTIFY = '/api/integrations/notifications/calendar';
const pavilion = { id: 4, name: 'Oakridge Pavilion', description: 'By the lake', daily_fee: '$75.00', hourly_fee: '$20.00', deposit_amount: '', capacity: '60 people', rules: '', is_active: true, sort_order: 1 };
const hall = { ...pavilion, id: 5, name: 'Elm Hall', description: '', daily_fee: '$150.00', hourly_fee: '', capacity: '', is_active: false, sort_order: 2 };

const calls = (method, path) => apiCalls(mockApi, method, path);
const sentBody = (method, path) => sentBodies(mockApi, method, path).at(-1);
const writes = () => mockApi.mock.calls.filter(([, opts]) => opts?.method && opts.method !== 'GET');
const settle = () => act(async () => { await new Promise((resolve) => { setTimeout(resolve, 0); }); });
const press = (name) => fireEvent.click(rowAction(name));
const row = (name) => within(screen.getByRole('table', { name: 'Reservable facilities' })).getByText(name).closest('tr');

/** Open the page with these facilities. The answers may be changed later. */
async function openPage(facilities, routes = {}) {
  const table = {
    [FACILITIES]: facilities,
    '/api/integrations/notification-users?module_id=calendar': [{ id: 1, username: 'pat', has_email: true }],
    [NOTIFY]: { rules: {} },
    ...routes,
  };
  serveApi(mockApi, table);
  render(<CalendarPrefsPage />);
  await settle();
  return table;
}
const editFee = (label, value) => {
  const box = screen.getByLabelText(label);
  fireEvent.change(box, { target: { value } });
  fireEvent.blur(box);
  return box;
};

beforeEach(() => {
  mockApi.mockReset();
  mockConfirm.mockReset().mockResolvedValue(true);
  mockToast.mockReset();
});

describe('the facility list', () => {
  it('shows each facility with its fees and whether residents can see it', async () => {
    await openPage([pavilion, hall]);
    expect(row('Oakridge Pavilion')).toHaveTextContent('By the lake');
    expect(row('Oakridge Pavilion')).toHaveTextContent('60 people');
    expect(within(row('Oakridge Pavilion')).getByText('Active')).toBeInTheDocument();
    expect(within(row('Elm Hall')).getByText('Hidden')).toBeInTheDocument();
    expect(screen.getByLabelText('Daily fee for Elm Hall')).toHaveValue('$150.00');
    expect(screen.getByLabelText('Hourly fee for Elm Hall')).toHaveValue('');
  });

  it('shows a failed load with a way to retry', async () => {
    const routes = await openPage(new Error('Lookup failed'));
    expect(screen.getByRole('alert')).toHaveTextContent('Facilities could not be loaded: Lookup failed');
    routes[FACILITIES] = [pavilion];
    press('Try Again');
    expect(await screen.findByText('Oakridge Pavilion')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('reloads after the assistant changes something', async () => {
    const routes = await openPage([pavilion]);
    routes[FACILITIES] = [pavilion, hall];
    act(() => { window.dispatchEvent(new Event('dockethall:ai-action')); });
    expect(await screen.findByText('Elm Hall')).toBeInTheDocument();
  });

  it.each([
    ['Daily fee', { daily_fee: '$90.00' }, 'Updated Oakridge Pavilion daily fee'],
    ['Hourly fee', { hourly_fee: '$90.00' }, 'Updated Oakridge Pavilion hourly fee'],
    ['Deposit', { deposit_amount: '$90.00' }, 'Updated Oakridge Pavilion deposit'],
  ])('%s: saves a changed amount when leaving the box', async (label, body, message) => {
    await openPage([pavilion, hall]);
    fireEvent.blur(screen.getByLabelText(`${label} for Oakridge Pavilion`));
    await settle();
    expect(writes()).toEqual([]);
    editFee(`${label} for Oakridge Pavilion`, ' $90.00 ');
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith(message, 'ok'));
    expect(sentBody('PATCH', `${FACILITIES}/4`)).toEqual(body);
    expect(calls('PATCH', `${FACILITIES}/5`)).toHaveLength(0);
    await settle();
  });

  it('lets an hourly fee be removed, but never leaves the daily fee blank', async () => {
    await openPage([pavilion]);
    const daily = editFee('Daily fee for Oakridge Pavilion', '  ');
    await settle();
    expect(daily).toHaveValue('$75.00');
    expect(writes()).toEqual([]);
    editFee('Hourly fee for Oakridge Pavilion', '');
    await waitFor(() => expect(sentBody('PATCH', `${FACILITIES}/4`)).toEqual({ hourly_fee: '' }));
    await settle();
  });

  it('hides a facility from residents and shows it again', async () => {
    const routes = await openPage([pavilion, hall]);
    routes[`PATCH ${FACILITIES}/4`] = () => { routes[FACILITIES] = [{ ...pavilion, is_active: false }, hall]; return {}; };
    mockConfirm.mockResolvedValueOnce(false);
    press('Hide facility Oakridge Pavilion');
    await settle();
    expect(mockConfirm).toHaveBeenCalledWith(expect.objectContaining({ title: 'Hide "Oakridge Pavilion"?' }));
    expect(writes()).toEqual([]);
    press('Hide facility Oakridge Pavilion');
    await waitFor(() => expect(within(row('Oakridge Pavilion')).getByText('Hidden')).toBeInTheDocument());
    expect(rowAction('Enable facility Oakridge Pavilion')).toHaveTextContent('Enable');
    expect(sentBody('PATCH', `${FACILITIES}/4`)).toEqual({ is_active: false });
    press('Enable facility Elm Hall');
    await waitFor(() => expect(sentBody('PATCH', `${FACILITIES}/5`)).toEqual({ is_active: true }));
    await settle();
  });

  it.each([
    [1, 0, '1 reservation, none of them still to come'], [12, 3, '12 reservations, 3 of them still to come'],
  ])('says how many reservations go with a facility (%i, %i to come)', async (total, upcoming, said) => {
    await openPage([pavilion, { ...hall, reservation_count: total, upcoming_reservation_count: upcoming }]);
    mockConfirm.mockResolvedValueOnce(false);
    press('Delete facility Elm Hall');
    await settle();
    expect(mockConfirm).toHaveBeenCalledWith(`Delete "Elm Hall" and its ${said}? The people who made them are not emailed.`);
    expect(writes()).toEqual([]);
  });

  it('deletes a facility only after confirming that its reservations go too', async () => {
    const routes = await openPage([pavilion, hall]);
    mockConfirm.mockResolvedValueOnce(false);
    press('Delete facility Elm Hall');
    await settle();
    expect(mockConfirm).toHaveBeenCalledWith('Delete "Elm Hall"? It has no reservations.');
    expect(writes()).toEqual([]);
    routes[`DELETE ${FACILITIES}/5`] = () => { routes[FACILITIES] = [pavilion]; return { deleted: true, id: 5 }; };
    press('Delete facility Elm Hall');
    await waitFor(() => expect(screen.queryByText('Elm Hall')).not.toBeInTheDocument());
    expect(calls('DELETE', `${FACILITIES}/5`)).toHaveLength(1);
    expect(screen.getByText('Oakridge Pavilion')).toBeInTheDocument();
    await settle();
  });
});

describe('adding a facility', () => {
  const values = [
    ['Facility Name (required)', 'Fire Hall'], ['Daily Fee', '$60.00'], ['Hourly Fee (opt.)', '$15.00'], ['Deposit (opt.)', '$100.00'],
    ['Capacity (optional)', '80'], ['Description', 'Upstairs'], ['Rental Rules / Notes', 'Key at City Hall'],
  ];
  const fill = () => {
    for (const [label, value] of values) fireEvent.change(screen.getByLabelText(label), { target: { value } });
    press('Add Reservable Facility');
  };

  it('sends every detail, puts it last, and lists it', async () => {
    const routes = await openPage([pavilion, hall]);
    routes[`POST ${FACILITIES}`] = (opts) => {
      const added = { id: 6, is_active: true, ...JSON.parse(opts.body) };
      routes[FACILITIES] = [pavilion, hall, added];
      return added;
    };
    fill();
    expect(await screen.findByText('Fire Hall')).toBeInTheDocument();
    expect(sentBody('POST', FACILITIES)).toEqual({
      name: 'Fire Hall', daily_fee: '$60.00', hourly_fee: '$15.00', deposit_amount: '$100.00', capacity: '80', description: 'Upstairs', rules: 'Key at City Hall', sort_order: 3,
    });
    expect(screen.getByLabelText('Facility Name (required)')).toHaveValue('');
    expect(screen.getByLabelText('Rental Rules / Notes')).toHaveValue('');
  });

  it('starts the next facility with the same fee as the first', async () => {
    const routes = await openPage([]);
    routes[`POST ${FACILITIES}`] = pavilion;
    const usual = screen.getByLabelText('Daily Fee').value;
    fireEvent.change(screen.getByLabelText(/^Facility Name/), { target: { value: 'Fire Hall' } });
    fireEvent.change(screen.getByLabelText('Daily Fee'), { target: { value: '$60.00' } });
    press('Add Reservable Facility');
    await waitFor(() => expect(screen.getByLabelText(/^Facility Name/)).toHaveValue(''));
    expect(usual).toBe('$75.00');
    expect(screen.getByLabelText('Daily Fee')).toHaveValue(usual);
    await settle();
  });

  it('puts the saved fee back when a change is refused', async () => {
    await openPage([pavilion], { [`PATCH ${FACILITIES}/4`]: new Error('Enter an amount like $25.00') });
    const box = editFee('Hourly fee for Oakridge Pavilion', 'lots');
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Oakridge Pavilion hourly fee was not changed: Enter an amount like $25.00', 'error'));
    expect(box).toHaveValue('$20.00');
  });

  it('marks the box of a fee the server cannot read and keeps what was typed', async () => {
    const message = 'Enter one amount such as "$25.00", or "Free"';
    const refusal = Object.assign(new Error(message), { detail: [{ loc: ['body', 'hourly_fee'], msg: message }] });
    await openPage([pavilion], { [`PATCH ${FACILITIES}/4`]: refusal });
    const box = editFee('Hourly fee for Oakridge Pavilion', 'lots');
    expect(await screen.findByRole('alert')).toHaveTextContent(message);
    expect(box).toHaveValue('lots');
    expect(box).toHaveAttribute('aria-invalid', 'true');
    expect(box).toHaveAccessibleDescription(message);
    expect(mockToast).not.toHaveBeenCalled();
  });

  it('keeps everything typed when the server refuses', async () => {
    await openPage([pavilion], { [`POST ${FACILITIES}`]: new Error("Facility 'Fire Hall' already exists") });
    fill();
    expect(await screen.findByRole('alert')).toHaveTextContent("Facility 'Fire Hall' already exists");
    for (const [label, value] of values) expect(screen.getByLabelText(label)).toHaveValue(value);
  });

  it('sends nothing without a name', async () => {
    await openPage([pavilion]);
    fireEvent.change(screen.getByLabelText('Facility Name (required)'), { target: { value: '   ' } });
    press('Add Reservable Facility');
    await settle();
    expect(writes()).toEqual([]);
  });
});

describe('who is told about reservations', () => {
  it('saves the choices for the calendar', async () => {
    await openPage([], { [`PUT ${NOTIFY}`]: (opts) => JSON.parse(opts.body) });
    const event = within(screen.getByRole('group', { name: 'New Facility Reservation Request' }));
    fireEvent.click(event.getByLabelText(/^pat/));
    fireEvent.click(event.getByLabelText('Email notification'));
    press('Save Notification Routing');
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Notification routing saved', 'ok'));
    const everyone = { user_ids: [], extra_emails: '', email_enabled: true, gavel_enabled: true };
    expect(sentBody('PUT', NOTIFY)).toEqual({
      rules: {
        calendar_reservation_requested: { ...everyone, user_ids: [1], email_enabled: false },
        calendar_program_registration: everyone,
      },
    });
  });
});

describe('editing a facility', () => {
  it('saves its name, description, capacity and rules', async () => {
    await openPage([pavilion], { [`${FACILITIES}/4`]: {} });
    press('Edit facility Oakridge Pavilion');
    const form = screen.getByRole('form', { name: 'Edit facility Oakridge Pavilion' });
    fireEvent.change(within(form).getByLabelText('Rental Rules / Notes'), { target: { value: 'No glass' } });
    fireEvent.click(within(form).getByRole('button', { name: 'Save Facility' }));
    await settle();
    expect(sentBody('PATCH', `${FACILITIES}/4`)).toEqual({
      name: 'Oakridge Pavilion', description: 'By the lake', capacity: '60 people', rules: 'No glass',
    });
    expect(screen.queryByRole('form', { name: 'Edit facility Oakridge Pavilion' })).not.toBeInTheDocument();
  });
});
