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
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { saveKnownContact } from '../../../core/contactPrefill.js';
import SpotsPublicSection, { carryAnswers } from '../SpotsPublicSection.jsx';

const period = {
  id: 7, name: '2031 season', on_sale: true, price_cents: 4000, hold_minutes: 10, fields: [], waiver_text: '',
  sales_open_at: '2030-03-01T08:00', starts_at: '2031-04-01T00:00', ends_at: '2031-10-31T23:59',
  maps: [{ id: 3, name: 'Harbor' }],
};
const layout = {
  id: 3, name: 'Harbor', description: '',
  groups: [{ id: 1, label: 'North', pos_row: 1, pos_col: 1, spots: [
    { id: 11, label: '1', row: 1, col: 1, price_cents: 4000, state: 'open' },
    { id: 12, label: '2', row: 1, col: 2, price_cents: 4000, state: 'taken' },
  ] }],
};

function mockFetch(overrides = {}) {
  const calls = [];
  vi.stubGlobal('fetch', vi.fn((url, opts) => {
    calls.push([url, opts]);
    const body = url.endsWith('/public') ? { periods: [{ ...period, ...overrides }] } : layout;
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
  }));
  return calls;
}

afterEach(() => { cleanup(); vi.unstubAllGlobals(); sessionStorage.clear(); });

describe('SpotsPublicSection', () => {
  it('says each spot’s state in words and lets only open ones be picked', async () => {
    mockFetch();
    render(<SpotsPublicSection stripeEnabled />);
    const open = await screen.findByRole('button', { name: 'Spot 1 open, North' });
    expect(screen.getByRole('button', { name: 'Spot 2 taken, North' })).toBeDisabled();
    fireEvent.click(open);
    expect(screen.getByRole('button', { name: 'Spot 1 selected, North' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'Continue and hold for 10 minutes' })).toBeInTheDocument();
  });

  it('offers the open spots as a list', async () => {
    mockFetch();
    render(<SpotsPublicSection stripeEnabled />);
    fireEvent.click(await screen.findByRole('button', { name: 'Show as a list' }));
    expect(screen.getByRole('checkbox', { name: 'Spot 1' })).toBeEnabled();
    expect(screen.queryByRole('checkbox', { name: 'Spot 2' })).not.toBeInTheDocument();
  });

  it('shows the diagram but sells nothing before sales open', async () => {
    mockFetch({ on_sale: false });
    render(<SpotsPublicSection stripeEnabled />);
    expect(await screen.findByText(/Sales open/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Spot 1 open, North' })).toBeDisabled());
  });

  it('says when sales closed and sells nothing', async () => {
    mockFetch({ on_sale: false, sales_closed: true, sales_close_at: '2031-06-30T17:00' });
    render(<SpotsPublicSection stripeEnabled />);
    expect(await screen.findByText(/Sales closed 30 Jun 2031/)).toBeInTheDocument();
    expect(screen.queryByText(/Sales open/)).not.toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Spot 1 open, North' })).toBeDisabled());
  });
});

describe('paying later', () => {
  it('is offered without card payments and shows the deadline', async () => {
    sessionStorage.setItem('dockethall_spot_order', 'SPT-2');
    const later = { ...period, pay_later_days: 7, pay_later_instructions: '' };
    const order = {
      status: 'awaiting_payment', order_number: 'SPT-2', total_cents: 4000, pay_by: '2031-03-08', period: later,
      payment_url: 'https://secure.cpteller.com/terminal/portal/?op=x', other_ways_to_pay: 'In person or by mail: contact City Hall.',
      bookings: [{ id: 1, map_name: 'Harbor', spot_label: '1' }],
    };
    vi.stubGlobal('fetch', vi.fn((url) => Promise.resolve({
      ok: true, status: 200,
      json: () => Promise.resolve(url.includes('/orders/') ? order : url.endsWith('/public') ? { periods: [later] } : layout),
    })));
    render(<SpotsPublicSection stripeEnabled={false} />);
    expect(await screen.findByText(/Pay \$40\.00 by 8 Mar 2031/)).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Or pay another way' }).nextElementSibling).toHaveTextContent('In person or by mail: contact City Hall.');
    expect(screen.getByRole('link', { name: /^Pay \$40\.00 Online/ })).toHaveAttribute('href', order.payment_url);
    expect(screen.getByText(/the amount is \$40\.00 and the reference number is SPT-2\./)).toHaveTextContent('enter your own name and address');
    expect(screen.queryByText(/filled in/)).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Reserve another spot' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Spot 1 open, North' })).toBeEnabled());
  });

  it('opens the reservation that a link names, and keeps it for when the buyer comes back from paying', async () => {
    history.replaceState(null, '', '/reserve/docks?order=SPT-9');
    const fetched = mockFetch();
    render(<SpotsPublicSection stripeEnabled={false} />);
    await waitFor(() => expect(fetched.map(([url]) => url)).toContain('/api/calendar/spots/public/orders/SPT-9'));
    expect(location.search).toBe('');
    history.replaceState(null, '', '/');
  });
});

describe('confirming an email address before paying later', () => {
  const later = { ...period, pay_later_days: 7, pay_later_instructions: '' };
  const held = {
    id: 9, status: 'held', order_number: 'SPT-3', total_cents: 4000, pay_by: '', hold_expires_at: '2030-01-01T00:00:00Z', hold_seconds_left: 600, can_extend_hold: true, details_complete: true,
    needs_email_confirmation: true, period: later, bookings: [{ id: 1, map_name: 'Harbor', spot_label: '1', price_cents: 4000 }],
  };

  /** Open the page with this order. Returns a function that changes it on the server. */
  function openWith(first) {
    let order = first;
    sessionStorage.setItem('dockethall_spot_order', 'SPT-3');
    vi.stubGlobal('fetch', vi.fn((url) => Promise.resolve({
      ok: true, status: 200,
      json: () => Promise.resolve(url.includes('/orders/') ? order : url.endsWith('/public') ? { periods: [later] } : layout),
    })));
    render(<SpotsPublicSection stripeEnabled />);
    return (next) => { order = { ...order, ...next }; };
  }

  it('asks for the link to be opened, then shows when to pay', async () => {
    const change = openWith(held);
    expect(await screen.findByRole('heading', { name: 'Check your email to keep your spots' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Pay/ })).not.toBeInTheDocument();
    change({ status: 'awaiting_payment', needs_email_confirmation: false, pay_by: '2031-03-08' });
    // More than once: the page may start to listen a moment after it shows the text.
    await waitFor(() => {
      fireEvent.focus(window);
      expect(screen.getByText(/Pay \$40\.00 by 8 Mar 2031/)).toBeInTheDocument();
    });
  });

  it('lets the buyer go back and pay by card', async () => {
    openWith(held);
    fireEvent.click(await screen.findByRole('button', { name: 'Go back to payment' }));
    expect(screen.getByRole('button', { name: 'Pay $40.00 now' })).toBeEnabled();
  });

  it('says so when the link was not opened in time', async () => {
    const change = openWith(held);
    const check = await screen.findByRole('button', { name: 'I opened the link' });
    change({ status: 'expired', needs_email_confirmation: false });
    fireEvent.click(check);
    expect(await screen.findByRole('alert')).toHaveTextContent('your spots went back on sale');
    expect(await screen.findByRole('button', { name: 'Spot 1 open, North' })).toBeInTheDocument();
  });
});

describe('returning from checkout', () => {
  it('hides the payment form until the payment has been looked up', async () => {
    sessionStorage.setItem('dockethall_spot_order', 'SPT-1');
    window.history.replaceState({}, '', '/calendar?payment=success&session_id=cs_test_1');
    const order = { status: 'held', order_number: 'SPT-1', hold_expires_at: '2030-01-01T00:00:00Z', hold_seconds_left: 600, can_extend_hold: true, total_cents: 4000, bookings: [], period };
    vi.stubGlobal('fetch', vi.fn((url) => Promise.resolve({
      ok: true, status: 200, json: () => Promise.resolve(url.includes('/orders/') ? order : { periods: [] }),
    })));
    render(<SpotsPublicSection stripeEnabled />);
    expect(await screen.findByText('Confirming your payment…')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Pay/ })).not.toBeInTheDocument();
    window.history.replaceState({}, '', '/');
  });
});

describe('once the payment is recorded', () => {
  it('shows only that the reservation is confirmed, with nothing left to pay', async () => {
    sessionStorage.setItem('dockethall_spot_order', 'SPT-4');
    window.history.replaceState({}, '', '/calendar?payment=success&session_id=cs_test_2');
    let order = {
      id: 9, status: 'held', order_number: 'SPT-4', hold_expires_at: '2030-01-01T00:00:00Z', hold_seconds_left: 600, can_extend_hold: true,
      details_complete: true, total_cents: 4000, period, bookings: [{ id: 1, map_name: 'Harbor', spot_label: '1', price_cents: 4000 }],
    };
    const asked = [];
    vi.stubGlobal('fetch', vi.fn((url) => {
      asked.push(url);
      return Promise.resolve({
        ok: true, status: 200,
        json: () => Promise.resolve(url.includes('/orders/') ? order : url.endsWith('/public') ? { periods: [period] } : layout),
      });
    }));
    const view = render(<SpotsPublicSection stripeEnabled />);
    await waitFor(() => expect(asked.some((url) => url.includes('/orders/'))).toBe(true));
    await act(async () => {});
    order = { ...order, status: 'confirmed' };
    view.rerender(<SpotsPublicSection stripeEnabled paymentChecks={1} />);
    expect(await screen.findByText('Your reservation SPT-4 is confirmed.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Pay/ })).not.toBeInTheDocument();
    expect(screen.queryByText(/Held for you/)).not.toBeInTheDocument();
    window.history.replaceState({}, '', '/');
  });
});

describe('carryAnswers', () => {
  it('keeps answers with their spot and gives a new spot those of one that is gone', () => {
    const bookings = [{ spot_id: 11 }, { spot_id: 14 }, { spot_id: 15 }];
    expect(carryAnswers({ 11: { boat: 'Heron' }, 12: { boat: 'Skipper' } }, bookings)).toEqual({ 11: { boat: 'Heron' }, 14: { boat: 'Skipper' }, 15: {} });
  });
});

describe('reserving spots, step by step', () => {
  const season = {
    ...period, pay_later_days: 0, waiver_text: '', email_required: false,
    fields: [
      { key: 'boat', label: 'Boat name', type: 'text', options: [], required: true },
      { key: 'color', label: 'Color', type: 'select', options: ['Red', 'Blue'], required: false },
    ],
  };
  const booking = (id, spotId, label) => ({ id, spot_id: spotId, spot_label: label, map_name: 'Harbor', price_cents: 4000, status: 'held', tag_number: '' });
  const heldOrder = (over = {}) => ({
    id: 9, status: 'held', order_number: 'SPT-9', total_cents: 8000, pay_by: '', hold_expires_at: '2030-01-01T00:00:00Z', hold_seconds_left: 600,
    can_extend_hold: true, details_complete: false, needs_email_confirmation: false, period: season, bookings: [booking(1, 11, '1'), booking(2, 13, '3')], ...over,
  });
  const openMap = () => ({ ...layout, groups: [{ ...layout.groups[0], spots: [
    ...layout.groups[0].spots, { id: 13, label: '3', row: 1, col: 3, price_cents: 4000, state: 'open' },
  ] }] });

  /** Answers by "METHOD end-of-path": data, or { status, detail } for a refusal. May be changed later. */
  function serve(routes) {
    const table = { 'GET /public': { periods: [season] }, 'GET /maps/3': openMap(), ...routes };
    const sent = [];
    vi.stubGlobal('fetch', vi.fn(async (url, opts = {}) => {
      const method = opts.method || 'GET';
      sent.push([method, url, opts.body]);
      const key = Object.keys(table).find((k) => k.startsWith(`${method} `) && url.endsWith(k.slice(method.length + 1)));
      const answer = key ? table[key] : {};
      const refused = answer.detail !== undefined;
      return { ok: !refused, status: refused ? answer.status : 200, json: async () => answer };
    }));
    return { table, sent };
  }
  const press = (name) => fireEvent.click(screen.getByRole('button', { name }));
  const heading = (name) => screen.findByRole('heading', { name });
  /** The heading takes the focus just after it is drawn. */
  const focused = (name) => waitFor(() => expect(screen.getByRole('heading', { name })).toHaveFocus());
  const spoken = (kind) => document.getElementById(`cd-announcer-${kind}`).textContent;

  async function resume(routes = {}, order = heldOrder()) {
    sessionStorage.setItem('dockethall_spot_order', order.order_number);
    const served = serve({ 'GET /orders/SPT-9': order, ...routes });
    render(<SpotsPublicSection stripeEnabled />);
    await screen.findByRole('button', { name: 'Release these spots' });
    return served;
  }

  // The required name comes from an earlier form, so each test fills in only what it is about.
  beforeEach(() => saveKnownContact({ name: 'Pat Doe' }));
  afterEach(() => { vi.useRealTimers(); });

  it('says that it is loading, and offers another try when that fails', async () => {
    const { table } = serve({ 'GET /public': { status: 500, detail: 'Down for a moment' } });
    render(<SpotsPublicSection stripeEnabled />);
    expect(screen.getByRole('status')).toHaveTextContent('Loading what is on sale');
    expect(await screen.findByRole('alert')).toHaveTextContent('Down for a moment');
    table['GET /public'] = { periods: [season] };
    press('Try Again');
    expect(await screen.findByRole('button', { name: 'Spot 1 open, North' })).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('moves the focus to the heading of each step, and repeats the order before payment', async () => {
    const { sent } = serve({
      'POST /orders': heldOrder(),
      'POST /details': heldOrder({ details_complete: true }),
    });
    render(<SpotsPublicSection stripeEnabled />);
    const spot = await screen.findByRole('button', { name: 'Spot 1 open, North' });
    await waitFor(() => expect(document.body).toHaveFocus());
    fireEvent.click(spot);
    press('Spot 3 open, North');
    fireEvent.change(screen.getByLabelText(/^Your name/), { target: { value: 'Pat' } });
    fireEvent.change(screen.getByLabelText('Phone'), { target: { value: '651-555-0100' } });
    press('Continue and hold for 10 minutes');
    await focused('Your details');

    const second = within(screen.getByRole('group', { name: /spot 3/ }));
    fireEvent.change(within(screen.getByRole('group', { name: /spot 1/ })).getByLabelText(/^Boat name/), { target: { value: 'Heron' } });
    fireEvent.click(second.getByRole('button', { name: 'Same answers as Harbor, spot 1' }));
    expect(second.getByLabelText(/^Boat name/)).toHaveValue('Heron');
    fireEvent.change(second.getByLabelText('Color'), { target: { value: 'Blue' } });
    press('Continue');

    await focused('Check your reservation and pay');
    const details = sent.find(([, url]) => url.endsWith('/details'))[2];
    expect(JSON.parse(details.get('payload')).answers).toEqual({ 1: { boat: 'Heron' }, 2: { boat: 'Heron', color: 'Blue' } });
    expect(screen.getByText('Harbor, spot 1 ($40.00)')).toBeInTheDocument();
    expect(screen.getByText('2031 season: 1 Apr 2031 to 31 Oct 2031')).toBeInTheDocument();
    expect(screen.getByText('$80.00')).toBeInTheDocument();
    press('Change my details');
    await focused('Your details');
    expect(within(screen.getByRole('group', { name: /spot 3/ })).getByLabelText('Color')).toHaveValue('Blue');
  });

  it('marks the field that was refused', async () => {
    const { table } = serve({
      'POST /orders': { status: 400, detail: [{ loc: ['body', 'email'], msg: 'Enter an email address or a phone number' }, { loc: ['body', 'phone'], msg: '' }] },
    });
    render(<SpotsPublicSection stripeEnabled />);
    fireEvent.click(await screen.findByRole('button', { name: 'Spot 1 open, North' }));
    press('Continue and hold for 10 minutes');
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter an email address or a phone number');
    await waitFor(() => expect(screen.getByLabelText('Email')).toHaveFocus());
    expect(screen.getByLabelText('Phone')).toHaveAttribute('aria-invalid', 'true');
    table['POST /orders'] = heldOrder();
    press('Continue and hold for 10 minutes');
    await heading('Your details');
    table['POST /details'] = { status: 400, detail: [{ loc: ['body', 'answers', 'answers.2.boat'], msg: 'Boat name is required for spot 3' }] };
    // Past the browser's own check, which the blank field would not pass.
    fireEvent.submit(screen.getByRole('form', { name: 'Finish your reservation' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Boat name is required for spot 3');
    await waitFor(() => expect(within(screen.getByRole('group', { name: /spot 3/ })).getByLabelText(/^Boat name/)).toHaveFocus());
  });

  it('drops a spot that somebody else took meanwhile', async () => {
    const { table } = serve({ 'POST /orders': { status: 409, detail: 'Spot 1 was just taken' } });
    render(<SpotsPublicSection stripeEnabled />);
    fireEvent.click(await screen.findByRole('button', { name: 'Spot 1 open, North' }));
    const taken = openMap();
    taken.groups[0].spots[0] = { ...taken.groups[0].spots[0], state: 'taken' };
    table['GET /maps/3'] = taken;
    press('Continue and hold for 10 minutes');
    expect(await screen.findByRole('button', { name: 'Spot 1 taken, North' })).toBeDisabled();
    expect(screen.getByRole('alert')).toHaveTextContent('Spot 1 was just taken');
    expect(screen.getByText('No spots selected yet.')).toBeInTheDocument();
  });

  it('asks for an email address when paying later needs one', async () => {
    serve({ 'GET /public': { periods: [{ ...season, pay_later_days: 7, email_required: true }] } });
    render(<SpotsPublicSection stripeEnabled />);
    fireEvent.click(await screen.findByRole('button', { name: 'Spot 1 open, North' }));
    expect(screen.getByLabelText(/^Email/)).toBeRequired();
  });

  it('warns before the time runs out and gives more time', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { table } = await resume();
    expect(screen.getByText('10 minutes left')).toBeInTheDocument();
    await act(async () => { vi.advanceTimersByTime(481_000); });
    await act(async () => { vi.advanceTimersByTime(100); });
    expect(spoken('assertive')).toMatch(/2 minutes left before your spots go back on sale\. Select Give me more time/);
    table['POST /extend'] = heldOrder({ can_extend_hold: false });
    press('Give me more time');
    expect(await screen.findByText('10 minutes left')).toBeInTheDocument();
    const more = screen.getByRole('button', { name: 'Give me more time' });
    expect(more).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByText(/the longest that spots can be held/)).toBeInTheDocument();
  });

  it('no longer says when the hold ends once the buyer pays later', async () => {
    const paying = { ...season, pay_later_days: 14 };
    const order = heldOrder({ period: paying, details_complete: true });
    await resume({
      'POST /extend': order,
      'POST /pay-later': { ...order, status: 'awaiting_payment', pay_by: '2031-03-08' },
    }, order);
    press('Give me more time');
    await waitFor(() => expect(spoken('polite')).toMatch(/Your spots are now held until/), { timeout: 3000 });
    fireEvent.click(await screen.findByRole('button', { name: /^I will pay \$80\.00 by check/ }));
    expect(await screen.findByText(/by 8 Mar 2031/)).toBeInTheDocument();
    // The message goes a moment after the clock does.
    await waitFor(() => expect(document.body).not.toHaveTextContent(/held (for you )?until/i));
  });

  it('keeps what was typed when the time runs out, and selects the same spots again', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { table } = await resume();
    fireEvent.change(within(screen.getByRole('group', { name: /spot 1/ })).getByLabelText(/^Boat name/), { target: { value: 'Heron' } });
    table['GET /orders/SPT-9'] = heldOrder({ status: 'expired', hold_seconds_left: 0 });
    await act(async () => { vi.advanceTimersByTime(601_000); });
    await focused('Choose your spots');
    expect(screen.getByRole('alert')).toHaveTextContent('What you typed is kept');
    expect(await screen.findByRole('button', { name: 'Spot 1 selected, North' })).toBeInTheDocument();
    table['POST /orders'] = heldOrder({ order_number: 'SPT-10', bookings: [booking(21, 11, '1'), booking(22, 13, '3')] });
    press('Continue and hold for 10 minutes');
    await heading('Your details');
    expect(within(screen.getByRole('group', { name: /spot 1/ })).getByLabelText(/^Boat name/)).toHaveValue('Heron');
  });

  it('says so when the emailed link has not been opened yet', async () => {
    await resume({}, heldOrder({ details_complete: true, needs_email_confirmation: true }));
    press('I opened the link');
    expect(await screen.findByText(/We cannot see yet that the link was opened/)).toBeInTheDocument();
    await waitFor(() => expect(spoken('polite')).toMatch(/We cannot see yet/));
  });

  it('goes straight to payment when the application was already sent', async () => {
    await resume({}, heldOrder({ details_complete: true }));
    expect(screen.getByRole('button', { name: 'Pay $80.00 now' })).toBeInTheDocument();
  });

  it('asks before a reservation that is paid later is cancelled', async () => {
    sessionStorage.setItem('dockethall_spot_order', 'SPT-9');
    const { sent } = serve({ 'GET /orders/SPT-9': heldOrder({ status: 'awaiting_payment', pay_by: '2031-05-01' }) });
    const ask = vi.spyOn(window, 'confirm').mockReturnValue(false);
    render(<SpotsPublicSection stripeEnabled />);
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel this reservation' }));
    await waitFor(() => expect(ask).toHaveBeenCalledTimes(1));
    expect(ask.mock.calls[0][0]).toContain('Cancel reservation SPT-9?');
    const cancelled = () => sent.filter(([method]) => method === 'DELETE').length;
    expect(cancelled()).toBe(0);
    ask.mockReturnValue(true);
    press('Cancel this reservation');
    await waitFor(() => expect(cancelled()).toBe(1));
    ask.mockRestore();
  });

  it('sends the document once, and keeps it when the details are changed', async () => {
    const asks = { ...season, fields: [], attachment_required: true, attachment_label: 'License', address_required: true, waiver_text: 'Be kind' };
    const order = heldOrder({ period: asks });
    const { table, sent } = await resume({ 'POST /details': { status: 500, detail: 'Try later' } }, order);
    const file = new File(['x'], 'license.pdf');
    fireEvent.change(screen.getByLabelText(/^License/), { target: { files: [file] } });
    fireEvent.change(screen.getByLabelText(/^Address/), { target: { value: '1 Elm St' } });
    fireEvent.click(screen.getByRole('checkbox', { name: /I accept this agreement/ }));
    press('Continue');
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(screen.getByLabelText(/^Address/)).toHaveValue('1 Elm St');
    table['POST /details'] = { ...order, details_complete: true };
    press('Continue');
    await focused('Check your reservation and pay');
    press('Change my details');
    expect(await screen.findByText('We will use license.pdf unless you choose another file.')).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: /I accept this agreement/ })).toBeChecked();
    press('Continue');
    await focused('Check your reservation and pay');
    const details = sent.filter(([, url]) => url.endsWith('/details')).map(([, , body]) => body);
    expect(JSON.parse(details[1].get('payload'))).toEqual({ address: '1 Elm St', waiver_accepted: true, answers: { 1: {}, 2: {} } });
    expect(details.map((body) => body.get('file')?.name)).toEqual(['license.pdf', 'license.pdf', undefined]);
  });

  it('says that the time ran out when that is why the details were refused', async () => {
    const { table } = await resume({ 'POST /details': { status: 409, detail: 'This hold has ended' } });
    fireEvent.change(within(screen.getByRole('group', { name: /spot 1/ })).getByLabelText(/^Boat name/), { target: { value: 'Heron' } });
    table['GET /orders/SPT-9'] = heldOrder({ status: 'expired', hold_seconds_left: 0 });
    fireEvent.submit(screen.getByRole('form', { name: 'Finish your reservation' }));
    await focused('Choose your spots');
    expect(screen.getByRole('alert')).toHaveTextContent('Your time ran out');
    expect(document.body).not.toHaveTextContent('This hold has ended');
  });

  it('starts the next reservation without the answers about the last spots', async () => {
    const { table } = await resume({ 'DELETE /orders/SPT-9': { released: true } });
    fireEvent.change(within(screen.getByRole('group', { name: /spot 1/ })).getByLabelText(/^Boat name/), { target: { value: 'Heron' } });
    press('Release these spots');
    await focused('Choose your spots');
    fireEvent.click(await screen.findByRole('button', { name: 'Spot 1 open, North' }));
    table['POST /orders'] = heldOrder({ order_number: 'SPT-10' });
    press('Continue and hold for 10 minutes');
    await focused('Your details');
    expect(within(screen.getByRole('group', { name: /spot 1/ })).getByLabelText(/^Boat name/)).toHaveValue('');
  });

  it('keeps a reservation that could not be released', async () => {
    await resume({ 'DELETE /orders/SPT-9': { status: 500, detail: 'Try later' } });
    press('Release these spots');
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(screen.getByRole('heading', { name: 'Your details' })).toBeInTheDocument();
  });
});
