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
import { apiCalls, serveApi } from '../../../test/api.js';
import SpotOrdersPanel from '../SpotOrdersPanel.jsx';
import { rowAction } from '../../../test/rowMenu.js';

const mockApi = vi.fn();
const mockConfirm = vi.fn();
const mockToast = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));
vi.mock('../../../core/ConfirmDialog.jsx', async (original) => ({ ...(await original()), confirmAction: (...args) => mockConfirm(...args) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));

const spot = (id, label, col, isBlocked = false) => ({ id, label, row: 1, col, is_blocked: isBlocked });
const maps = [
  { id: 1, name: 'Marina', groups: [{ id: 10, label: 'Dock A', pos_row: 1, pos_col: 1, price_cents: null, spots: [spot(101, 'A1', 1), spot(102, 'A2', 2), spot(103, 'A3', 3), spot(104, 'A4', 4, true)] }] },
  { id: 2, name: 'Beach', groups: [{ id: 20, label: 'Racks', pos_row: 1, pos_col: 1, price_cents: null, spots: [spot(201, 'B1', 1)] }] },
  { id: 3, name: 'Market', groups: [{ id: 30, label: 'Stalls', pos_row: 1, pos_col: 1, price_cents: null, spots: [spot(301, 'S1', 1)] }] },
];
const boatFields = [
  { key: 'boat', label: 'Boat name', type: 'text', options: [], required: true },
  { key: 'color', label: 'Color', type: 'select', options: ['Red', 'Blue'], required: false },
];
const periods = [
  { id: 7, name: 'Fall market', on_sale: false, map_ids: [3], fields: [] },
  { id: 8, name: 'Summer docks', on_sale: true, map_ids: [1, 2], fields: boatFields },
];
const booking = (over) => ({ id: 1001, spot_id: 101, spot_label: 'A1', map_id: 1, map_name: 'Marina', price_cents: 4050, status: 'confirmed', answers: { boat: 'Skipper', color: '' }, tag_number: '', refunded_cents: 0, ...over });
const order = (over) => ({
  id: 501, buyer_name: 'Pat Reed', buyer_email: 'pat@home.example', buyer_phone: '555-0100', buyer_address: '1 Elm St', total_cents: 4050, status: 'confirmed',
  payment_status: 'paid', payment_method: 'check', payment_ref: '2211', has_attachment: false, attachment_name: '', pay_by: '', bookings: [booking()], ...over,
});
const unpaid = order({
  id: 502, buyer_name: 'Sam Lowe', buyer_email: 'sam@home.example', status: 'awaiting_payment', payment_status: 'unpaid', payment_method: '', payment_ref: '', pay_by: '2026-06-01',
  bookings: [booking({ id: 1002, spot_id: 102, spot_label: 'A2', status: 'held', answers: {} })],
});
const ORDERS = '/api/calendar/spots/orders?period_id=8';

const calls = (method, path) => apiCalls(mockApi, method, path);
const writes = () => mockApi.mock.calls.filter(([, opts]) => opts?.method && opts.method !== 'GET');
const settle = () => act(async () => { await new Promise((resolve) => { setTimeout(resolve, 0); }); });
const press = (name) => fireEvent.click(rowAction(name));
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

/** Open the panel with these reservations. The answers may be changed later. */
async function openPanel(orders, routes = {}, props = {}) {
  const table = { [ORDERS]: orders, ...routes };
  serveApi(mockApi, table, { fallback: [] });
  render(<SpotOrdersPanel maps={maps} periods={periods} {...props} />);
  await settle();
  return table;
}

beforeEach(() => {
  mockApi.mockReset();
  mockConfirm.mockReset().mockResolvedValue(true);
  mockToast.mockReset();
});

describe('seeing who has a spot', () => {
  it('opens on the season being sold and says who holds each spot', async () => {
    await openPanel([order(), unpaid]);
    expect(screen.getByLabelText('Season or show')).toHaveValue('8');
    expect(screen.getByRole('button', { name: 'Spot A1, Dock A, Pat Reed' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Spot A2, Dock A, Sam Lowe' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Spot A3, Dock A, open' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Spot A4, Dock A, blocked' })).toBeDisabled();
  });

  it('frees the spot of a cancelled reservation', async () => {
    await openPanel([order({ bookings: [booking({ status: 'cancelled' })] })]);
    expect(screen.getByRole('button', { name: 'Spot A1, Dock A, open' })).toBeEnabled();
    expect(screen.queryByRole('button', { name: /^Cancel/ })).not.toBeInTheDocument();
  });

  it('lists the holder, answers, attachment and payment', async () => {
    await openPanel([order({ has_attachment: true, attachment_name: 'license.pdf' })]);
    const row = within(screen.getByRole('table', { name: 'Spot reservations' })).getByText('Marina A1').closest('tr');
    expect(row).toHaveTextContent('Pat Reed');
    expect(row).toHaveTextContent('pat@home.example 555-0100');
    expect(row).toHaveTextContent('Boat name: Skipper');
    expect(row).not.toHaveTextContent('Color');
    expect(row).toHaveTextContent('check 2211');
    expect(within(row).getByRole('link', { name: 'Download license.pdf' })).toHaveAttribute('href', '/api/calendar/spots/orders/501/attachment');
  });

  it('does not show a card processor reference', async () => {
    await openPanel([order({ payment_method: 'stripe', payment_ref: 'cs_test_1' })]);
    expect(screen.queryByText(/cs_test_1/)).not.toBeInTheDocument();
  });

  it('switches maps and seasons, dropping spots picked for another season', async () => {
    await openPanel([order()], { '/api/calendar/spots/orders?period_id=7': [] });
    press('Spot A3, Dock A, open');
    type('Map', '2');
    press('Spot B1, Racks, open');
    expect(screen.getByRole('button', { name: 'Record 2 spots' })).toBeInTheDocument();
    type('Season or show', '7');
    expect(await screen.findByText('No reservations yet.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Spot S1, Stalls, open' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Record a paper application' })).not.toBeInTheDocument();
  });

  it('ignores a slow answer for the season shown before', async () => {
    let answerFirst;
    await openPanel(() => new Promise((resolve) => { answerFirst = resolve; }), {
      '/api/calendar/spots/orders?period_id=7': [order({ buyer_name: 'Lee Fox', bookings: [booking({ spot_id: 301, spot_label: 'S1', map_name: 'Market', answers: {} })] })],
    });
    type('Season or show', '7');
    expect(await screen.findByRole('button', { name: 'Spot S1, Stalls, Lee Fox' })).toBeInTheDocument();
    await act(async () => { answerFirst([order()]); });
    expect(screen.queryByText('Pat Reed')).not.toBeInTheDocument();
  });

  it('reports reservations that could not be loaded', async () => {
    const routes = await openPanel(new Error('Lookup failed'));
    expect(screen.getByRole('alert')).toHaveTextContent('Lookup failed');
    // Nobody may think a taken spot is open.
    expect(screen.queryByRole('button', { name: /^Spot / })).not.toBeInTheDocument();
    expect(screen.queryByText('No reservations yet.')).not.toBeInTheDocument();
    routes[ORDERS] = [order()];
    press('Try Again');
    expect(await screen.findByRole('button', { name: 'Spot A1, Dock A, Pat Reed' })).toBeDisabled();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('says what to set up first when there is no season', async () => {
    await openPanel([], {}, { periods: [] });
    expect(screen.getByText(/Add a map, then a season or show/)).toBeInTheDocument();
    expect(mockApi).not.toHaveBeenCalled();
  });
});

describe('recording a paper application', () => {
  const fill = () => {
    press('Spot A3, Dock A, open');
    type('Applicant name', 'Lee Fox');
    type('Email', 'lee@home.example');
    type('Phone', '555-0101');
    type('Address', '2 Elm St');
    type('Check number', '3344');
    fireEvent.change(within(screen.getByRole('group', { name: 'Marina A3' })).getByLabelText('Boat name'), { target: { value: 'Heron' } });
  };
  const inHand = () => fireEvent.click(screen.getByLabelText(/signed application and the payment are both in hand/));

  it('needs the application and payment in hand, then records the sale and shows the holder', async () => {
    const routes = await openPanel([]);
    routes['POST /api/calendar/spots/orders'] = () => {
      const sold = order({ id: 503, buyer_name: 'Lee Fox', bookings: [booking({ id: 1003, spot_id: 103, spot_label: 'A3' })] });
      routes[ORDERS] = [sold];
      return sold;
    };
    fill();
    press('Record 1 spot');
    await settle();
    expect(writes()).toEqual([]);
    inHand();
    press('Record 1 spot');
    expect(await screen.findByRole('button', { name: 'Spot A3, Dock A, Lee Fox' })).toBeDisabled();
    expect(calls('POST', '/api/calendar/spots/orders')[0][1].body).toEqual({
      name: 'Lee Fox', email: 'lee@home.example', phone: '555-0101', address: '2 Elm St', payment_method: 'check', payment_ref: '3344',
      application_received: true, period_id: 8, spot_ids: [103], answers: { 103: { boat: 'Heron' } },
    });
    // The next applicant starts with an empty form.
    press('Spot A1, Dock A, open');
    expect(screen.getByLabelText('Applicant name')).toHaveValue('');
    expect(screen.getByLabelText(/both in hand/)).not.toBeChecked();
  });

  it('needs a check number, but not a receipt number for cash', async () => {
    await openPanel([]);
    fill();
    inHand();
    type('Check number', '');
    press('Record 1 spot');
    await settle();
    expect(writes()).toEqual([]);
    type('Paid by', 'cash');
    expect(screen.getByLabelText('Receipt number')).not.toBeRequired();
    press('Record 1 spot');
    await waitFor(() => expect(calls('POST', '/api/calendar/spots/orders')).toHaveLength(1));
    expect(calls('POST', '/api/calendar/spots/orders')[0][1].body).toMatchObject({ payment_method: 'cash', payment_ref: '' });
    await settle();
  });

  it('keeps everything typed when the spot was just taken', async () => {
    await openPanel([], { 'POST /api/calendar/spots/orders': new Error('Spot A3 was just taken') });
    fill();
    inHand();
    press('Record 1 spot');
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Spot A3 was just taken', expect.anything()));
    expect(screen.getByLabelText('Applicant name')).toHaveValue('Lee Fox');
    expect(screen.getByLabelText('Check number')).toHaveValue('3344');
    expect(screen.getByLabelText('Boat name')).toHaveValue('Heron');
    await waitFor(() => expect(screen.getByRole('button', { name: 'Record 1 spot' })).toBeEnabled());
  });

  it('shows who took a spot meanwhile and goes on with the others', async () => {
    const routes = await openPanel([]);
    routes['POST /api/calendar/spots/orders'] = () => { routes[ORDERS] = [order()]; throw new Error('Spot A1 was just taken'); };
    press('Spot A1, Dock A, open');
    fill();
    fireEvent.change(within(screen.getByRole('group', { name: 'Marina A1' })).getByLabelText('Boat name'), { target: { value: 'Heron' } });
    inHand();
    press('Record 2 spots');
    expect(await screen.findByRole('button', { name: 'Spot A1, Dock A, Pat Reed' })).toBeDisabled();
    expect(mockToast).toHaveBeenCalledWith('Spot A1 was just taken', 'error');
    routes['POST /api/calendar/spots/orders'] = order();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Record 1 spot' })).toBeEnabled());
    press('Record 1 spot');
    await waitFor(() => expect(calls('POST', '/api/calendar/spots/orders')).toHaveLength(2));
    expect(calls('POST', '/api/calendar/spots/orders')[1][1].body).toMatchObject({ name: 'Lee Fox', spot_ids: [103], answers: { 103: { boat: 'Heron' } } });
    await settle();
  });

  it('leaves out a spot that was picked and then dropped', async () => {
    await openPanel([]);
    press('Spot A1, Dock A, open');
    press('Spot A3, Dock A, open');
    expect(screen.getByRole('button', { name: 'Record 2 spots' })).toBeInTheDocument();
    press('Spot A1, Dock A, selected');
    expect(screen.getByRole('button', { name: 'Record 1 spot' })).toBeInTheDocument();
    expect(screen.queryByRole('group', { name: 'Marina A1' })).not.toBeInTheDocument();
  });
});

describe('reservations awaiting payment', () => {
  const PAY = '/api/calendar/spots/orders/502/payment';
  const RELEASE = '/api/calendar/spots/orders/502/release';

  it('records a payment that arrived', async () => {
    const routes = await openPanel([unpaid], { [`POST ${PAY}`]: new Error('Enter the check number') });
    expect(screen.getByRole('heading', { name: 'Awaiting payment (1)' })).toBeInTheDocument();
    expect(screen.getByRole('listitem')).toHaveTextContent('Sam Lowe: Marina A2 · $40.50 due 2026-06-01');
    press('Record payment from Sam Lowe');
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Enter the check number', expect.anything()));
    expect(screen.getByRole('listitem')).toBeInTheDocument();

    routes[`POST ${PAY}`] = () => { routes[ORDERS] = [{ ...unpaid, status: 'confirmed', payment_status: 'paid' }]; return {}; };
    type('Check number received', '7788');
    press('Record payment from Sam Lowe');
    await waitFor(() => expect(screen.queryByRole('heading', { name: /^Awaiting payment/ })).not.toBeInTheDocument());
    expect(calls('POST', PAY).at(-1)[1].body).toEqual({ payment_method: 'check', payment_ref: '7788' });
    expect(mockToast).toHaveBeenLastCalledWith('Payment recorded');
  });

  it('does not reuse a check number for the next person', async () => {
    const other = { ...unpaid, id: 504, buyer_name: 'Lee Fox', bookings: [booking({ id: 1004, spot_id: 103, spot_label: 'A3', status: 'held', answers: {} })] };
    const routes = await openPanel([unpaid, other]);
    routes[`POST ${PAY}`] = () => { routes[ORDERS] = [other]; return {}; };
    type('Check number received', '7788');
    press('Record payment from Sam Lowe');
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Awaiting payment (1)' })).toBeInTheDocument());
    await waitFor(() => expect(screen.getByLabelText('Check number received')).toHaveValue(''));
  });

  it('puts the spots back on sale only after confirming', async () => {
    const routes = await openPanel([unpaid]);
    mockConfirm.mockResolvedValueOnce(false);
    press('Release the spots held for Sam Lowe');
    await settle();
    expect(mockConfirm).toHaveBeenCalledWith("Put Sam Lowe's spots back on sale?");
    expect(writes()).toEqual([]);
    routes[`POST ${RELEASE}`] = () => { routes[ORDERS] = []; return { released: true }; };
    press('Release the spots held for Sam Lowe');
    expect(await screen.findByRole('button', { name: 'Spot A2, Dock A, open' })).toBeEnabled();
    expect(calls('POST', RELEASE)).toHaveLength(1);
  });

  it('releases everyone who has not paid only after confirming how many', async () => {
    const ALL = '/api/calendar/spots/periods/8/release-unpaid';
    const other = { ...unpaid, id: 504, buyer_name: 'Lee Fox', bookings: [booking({ id: 1004, spot_id: 103, spot_label: 'A3', status: 'held', answers: {} })] };
    const routes = await openPanel([order(), unpaid, other]);
    mockConfirm.mockResolvedValueOnce(false);
    press('Release all unpaid');
    await settle();
    expect(mockConfirm).toHaveBeenCalledWith(expect.stringContaining('Release all 2 reservations awaiting payment for Summer docks?'));
    expect(writes()).toEqual([]);
    routes[`POST ${ALL}`] = () => { routes[ORDERS] = [order()]; return { released: 2 }; };
    press('Release all unpaid');
    expect(await screen.findByRole('button', { name: 'Spot A2, Dock A, open' })).toBeEnabled();
    expect(calls('POST', ALL)).toHaveLength(1);
    expect(screen.queryByRole('button', { name: 'Release all unpaid' })).not.toBeInTheDocument();
  });
});

describe('changing a reservation', () => {
  const CANCEL = '/api/calendar/spots/bookings/1001/cancel';

  it('cancels with a refund only after confirming the amount and how it is paid back', async () => {
    const routes = await openPanel([order()]);
    type(/^Refund check number/, '9001');
    mockConfirm.mockResolvedValueOnce(false);
    press('Cancel and refund spot A1');
    await settle();
    expect(mockConfirm).toHaveBeenCalledWith('Cancel spot A1 for Pat Reed and refund $40.50 by check?');
    expect(writes()).toEqual([]);
    routes[`POST ${CANCEL}`] = () => { routes[ORDERS] = [order({ status: 'cancelled', payment_status: 'refunded', bookings: [booking({ status: 'cancelled' })] })]; return {}; };
    press('Cancel and refund spot A1');
    expect(await screen.findByText('refunded')).toBeInTheDocument();
    expect(calls('POST', CANCEL)[0][1].body).toEqual({ refund: true, refund_ref: '9001' });
    expect(screen.queryByRole('button', { name: 'Cancel and refund spot A1' })).not.toBeInTheDocument();
  });

  it('says a card payment goes back to the card', async () => {
    mockConfirm.mockResolvedValue(false);
    await openPanel([order({ payment_method: 'stripe' })]);
    press('Cancel and refund spot A1');
    await settle();
    expect(mockConfirm).toHaveBeenCalledWith('Cancel spot A1 for Pat Reed and refund $40.50 to the card?');
  });

  it('cancels without a refund only after confirming, and reports a refusal', async () => {
    await openPanel([order()], { [`POST ${CANCEL}`]: new Error('Only a confirmed reservation can be cancelled') });
    mockConfirm.mockResolvedValueOnce(false);
    press('Cancel spot A1 without refund');
    await settle();
    expect(mockConfirm).toHaveBeenCalledWith('Cancel spot A1 for Pat Reed without a refund?');
    expect(writes()).toEqual([]);
    press('Cancel spot A1 without refund');
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Only a confirmed reservation can be cancelled', expect.anything()));
    expect(calls('POST', CANCEL)[0][1].body).toMatchObject({ refund: false });
    expect(screen.getByRole('button', { name: 'Spot A1, Dock A, Pat Reed' })).toBeInTheDocument();
  });

  it('saves a sticker number when leaving the box, but only if it changed', async () => {
    await openPanel([order({ bookings: [booking({ tag_number: '12' })] })]);
    const box = screen.getByLabelText('Sticker or ticket number for spot A1');
    fireEvent.blur(box);
    fireEvent.change(box, { target: { value: ' 12 ' } });
    fireEvent.blur(box);
    await settle();
    expect(writes()).toEqual([]);
    fireEvent.change(box, { target: { value: '47' } });
    fireEvent.blur(box);
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Number saved'));
    expect(calls('PATCH', '/api/calendar/spots/bookings/1001')[0][1].body).toEqual({ tag_number: '47' });
    await settle();
  });
});
