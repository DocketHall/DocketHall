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
import PayBillsPublicTab from '../PayBillsPublicTab.jsx';

const LOOKUP = '/api/payments/bills/public-lookup';
const CHECKOUT = '/api/payments/checkout';
const CONTEST = '/api/payments/public/bills/contest';
const BILL = {
  id: 1, bill_type: 'citation', reference_number: 'CIT-1', account_number: 'A-1', amount_due: '$35.00', balance_due: '$35.00', amount_paid: '',
  payment_status: 'unpaid', due_date: '2026-12-01', dispute_status: '',
};
const OTHER = { ...BILL, id: 2, reference_number: 'CIT-2' };
const refused = (detail) => new Response(JSON.stringify({ detail }), { status: 400 });

let answers;
const leave = vi.fn();
beforeEach(() => {
  leave.mockReset();
  sessionStorage.clear();
  window.history.replaceState(null, '', '/pay');
  answers = { [LOOKUP]: () => [BILL, OTHER], '/api/payments/config': () => ({ enabled: true }) };
  vi.stubGlobal('fetch', vi.fn(async (url, init) => {
    const answer = await answers[String(url).split('?')[0]]?.(init && JSON.parse(init.body || 'null')) ?? {};
    return answer instanceof Response ? answer : Response.json(answer);
  }));
});
afterEach(() => vi.unstubAllGlobals());

const asked = (path) => fetch.mock.calls.filter(([url]) => String(url).split('?')[0] === path);
const lookUp = (term, proof = '') => {
  fireEvent.change(screen.getByLabelText(/Account # or/), { target: { value: term } });
  fireEvent.change(screen.getByLabelText(/^Second detail/), { target: { value: proof } });
  fireEvent.click(screen.getByRole('button', { name: /Look Up/ }));
};
const rows = async () => (await screen.findAllByRole('row')).slice(1).map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent));

describe('a lookup', () => {
  it('needs three characters, and leaves out the spaces around them', async () => {
    render(<PayBillsPublicTab />);
    lookUp(' A1 ');
    expect(await screen.findByRole('alert')).toHaveTextContent('Please enter at least 3 characters');
    expect(asked(LOOKUP)).toEqual([]);
    lookUp(' A-1 ', ' Lee ');
    await rows();
    expect(asked(LOOKUP).map(([url]) => url)).toEqual([`${LOOKUP}?q=A-1&verify=Lee`]);
  });

  it('shows only citations on the page for citations', async () => {
    answers[LOOKUP] = () => [BILL, { ...OTHER, bill_type: 'utility', reference_number: 'UTIL-2' }];
    render(<PayBillsPublicTab billType="citation" />);
    lookUp('A-1', 'CIT-1');
    expect((await rows()).map(([reference]) => reference)).toEqual(['CIT-1']);
  });

  it('leaves no bill of the lookup before on the screen when it fails', async () => {
    render(<PayBillsPublicTab />);
    lookUp('A-1', 'CIT-1');
    await rows();
    answers[LOOKUP] = () => refused('Too many lookups');
    lookUp('B-9', 'x');
    expect(await screen.findByRole('alert')).toHaveTextContent('Too many lookups');
    expect(screen.queryByRole('row')).toBeNull();
  });

  it('is not replaced by the answer to an older one', async () => {
    let finish;
    answers[LOOKUP] = () => new Promise((resolve) => { finish = () => resolve([OTHER]); });
    window.history.replaceState(null, '', '/pay?ref=CIT-2');
    render(<PayBillsPublicTab />);
    await waitFor(() => expect(asked(LOOKUP)).toHaveLength(1));
    answers[LOOKUP] = () => [BILL];
    lookUp('CIT-1', 'Lee');
    expect((await rows()).map(([reference]) => reference)).toEqual(['CIT-1']);
    finish();
    await new Promise((resolve) => { setTimeout(resolve, 20); });
    expect((await rows()).map(([reference]) => reference)).toEqual(['CIT-1']);
  });
});

describe('a bill in the list', () => {
  it('says what it is for, what was paid and what is still due', async () => {
    answers[LOOKUP] = () => [
      { ...BILL, description: 'Parking', late_fee_applied: true, line_items: [{ label: 'Fine', amount: '$30.00' }, { label: 'Towed' }], amount_paid: '$5.00', balance_due: '$30.00', payment_status: 'partial' },
      { ...OTHER, account_number: '', service_address: '1 Elm St', dispute_status: 'contested', line_items: [] },
      { ...OTHER, id: 3, reference_number: 'CIT-3', account_number: '' },
    ];
    render(<PayBillsPublicTab />);
    lookUp('A-1', 'CIT-1');
    const found = await rows();
    expect(found.map((cells) => cells.slice(0, 6))).toEqual([
      ['CIT-1Late Fee Added', 'Municipal Citation', 'A-1', 'ParkingFine: $30.00 · Towed', '1 Dec 2026', '$35.00Paid: $5.00Still due: $30.00'],
      ['CIT-2Hearing Requested', 'Municipal Citation', '1 Elm St', '—', '1 Dec 2026', '$35.00'],
      ['CIT-3', 'Municipal Citation', '—', '—', '1 Dec 2026', '$35.00'],
    ]);
  });
});

describe('paying a bill of the list', () => {
  const pay = (button) => {
    vi.stubGlobal('location', { origin: window.location.origin, href: window.location.href, search: '', assign: leave });
    fireEvent.click(button);
  };

  it('leaves for the payment page of that bill, proved by the account it was found with', async () => {
    answers[CHECKOUT] = () => ({ checkout_url: 'https://checkout.example/c/2' });
    render(<PayBillsPublicTab />);
    lookUp('A-1', 'CIT-1');
    pay(await screen.findByRole('button', { name: 'Pay Online for bill CIT-2' }));
    expect(screen.getByRole('button', { name: 'Redirecting to pay bill CIT-2' })).toHaveAttribute('aria-disabled', 'true');
    await waitFor(() => expect(leave.mock.calls).toEqual([['https://checkout.example/c/2']]));
    expect(asked(CHECKOUT).map(([, { body }]) => JSON.parse(body))).toEqual([{ item_type: 'bill', item_id: 2, reference_number: 'CIT-2', verify: 'A-1' }]);
  });

  it.each([
    ['the server refuses', () => refused('This bill was just paid'), 'This bill was just paid'],
    ['the address is not safe', () => ({ checkout_url: 'javascript:alert(1)' }), 'Unable to start online checkout'],
  ])('stays, says why, and can be tried again when %s', async (_, answer, text) => {
    answers[CHECKOUT] = answer;
    render(<PayBillsPublicTab />);
    lookUp('A-1', 'CIT-1');
    pay(await screen.findByRole('button', { name: 'Pay Online for bill CIT-1' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(text);
    expect(leave).not.toHaveBeenCalled();
    const again = await screen.findByRole('button', { name: 'Pay Online for bill CIT-1' });
    expect(again).not.toHaveAttribute('aria-disabled', 'true');
    answers[CHECKOUT] = () => ({ checkout_url: 'https://checkout.example/c/1' });
    pay(again);
    await waitFor(() => expect(leave).toHaveBeenCalledTimes(1));
    expect(screen.queryByRole('alert')).toBeNull();
  });
});

describe('contesting a citation of the list', () => {
  const write = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  const contest = async () => {
    render(<PayBillsPublicTab />);
    lookUp('A-1', 'CIT-1');
    fireEvent.click(await screen.findByRole('button', { name: 'Contest citation CIT-2' }));
  };
  const contestable = () => screen.getAllByRole('button', { name: /^Contest citation/ }).map((button) => button.getAttribute('aria-label'));

  it('changes that citation alone, and says when no receipt was emailed', async () => {
    answers[CONTEST] = () => ({ ...OTHER, dispute_status: 'contested', receipt_held_back: true });
    await contest();
    write(/Reason for Contest/, ' Not my car ');
    write('Email', ' pat@example.com ');
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Send Request' }));
    expect(await screen.findByRole('heading', { name: /request sent for CIT-2/ })).toBeInTheDocument();
    expect(screen.getByText(/No receipt email was sent to your address/)).toBeInTheDocument();
    expect(contestable()).toEqual(['Contest citation CIT-1']);
    expect(screen.getAllByText('Hearing Requested')).toHaveLength(1);
    expect(asked(CONTEST).map(([, { body }]) => JSON.parse(body))).toEqual([
      { reference_number: 'CIT-2', verify: 'A-1', reason: 'Not my car', contact_email: 'pat@example.com', contact_phone: '' },
    ]);
  });

  it('needs a reason, and a cancelled one leaves the list as it was', async () => {
    await contest();
    write(/Reason for Contest/, '  ');
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Say why you are contesting the citation');
    expect(screen.queryByRole('heading', { name: 'Check your answers' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(contestable()).toEqual(['Contest citation CIT-1', 'Contest citation CIT-2']);
    expect(asked(CONTEST)).toEqual([]);
  });
});
