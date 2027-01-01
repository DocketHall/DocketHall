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

import React, { useState } from 'react';
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import { ToastProvider } from '../../../core/toast.jsx';
import PermitFeesTab from '../tabs/PermitFeesTab.jsx';
import { rowAction } from '../../../test/rowMenu.js';
import { goTo, itHasAnAddress } from '../../../test/editAddress.js';
import { hasUnsavedChanges } from '../../../core/unsavedChanges.js';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const FEES = '/api/permits/42/fees';
const plan = {
  id: 1, entry_type: 'fee', category: 'engineer', description: 'Plan review', amount_cents: 12550, status: 'unpaid', payment_method: '', reference_number: '', created_at: '2026-04-02T12:00:00Z',
};
const check = { ...plan, id: 2, entry_type: 'payment', category: 'other', description: 'Counter payment', amount_cents: 5000, status: 'paid', payment_method: 'Check', reference_number: '1042' };
const paidFee = { ...plan, id: 3, description: 'Base fee', status: 'paid' };
const permit = {
  id: 42,
  fee_entries: [plan, check, paidFee],
  fee_summary: { fees_assessed_cents: 25100, payments_cents: 5000, waivers_cents: 100, balance_due_cents: 20000, escrow_held_cents: 30000 },
};

/** Shows the tab as the permit page does: the saved permit replaces the one on screen. */
function Tab({ initial, ...props }) {
  const [current, setCurrent] = useState(initial);
  return <PermitFeesTab permit={current} onUpdated={setCurrent} {...props} />;
}
const show = async (routes = {}, initial = permit, isManager = true) => {
  serveApi(mockApi, routes);
  render(<ToastProvider><ConfirmDialogHost /><Tab initial={initial} isManager={isManager} /></ToastProvider>);
  await act(async () => {});
};
const message = (text) => waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent(text));
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const click = (name) => fireEvent.click(rowAction(name));

beforeEach(() => { mockApi.mockReset(); });

describe('the fee ledger', () => {
  it('shows each entry and the totals', async () => {
    await show();
    const [, first, second] = screen.getAllByRole('row');
    expect(within(first).getAllByRole('cell').map((c) => c.textContent).slice(1, 6)).toEqual(['Fee AssessedEngineer', 'Plan review', 'Unpaid', '—', '$125.50']);
    expect(within(second).getAllByRole('cell').map((c) => c.textContent).slice(1, 6)).toEqual(['Payment Received', 'Counter payment', '—', 'Check · 1042', '$50.00']);
    for (const [label, amount] of [['Fees Assessed', '$251.00'], ['Paid', '$50.00'], ['Waived', '$1.00'], ['Balance Due', '$200.00']]) {
      expect(screen.getByText(label, { selector: 'div' }).parentElement).toHaveTextContent(`${label}${amount}`);
    }
    expect(screen.getByText('$300.00')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Download Receipt or Fee Statement PDF/ })).toHaveAttribute('href', '/api/permits/42/receipt');
  });

  it('says what a denied permit left unpaid', async () => {
    await show();
    expect(screen.queryByText(/not collected/)).toBeNull();
    cleanup();
    await show({}, { ...permit, fee_summary: { ...permit.fee_summary, balance_due_cents: 0, not_collected_cents: 20000 } });
    expect(screen.getByText('$200.00 was unpaid and is not collected')).toBeInTheDocument();
  });

  it('shows the invoice of a cost, and what of the costs the escrow does not cover', async () => {
    const cost = { ...plan, id: 4, entry_type: 'escrow_charge', description: 'Drainage review', invoice_ref: '118', invoice_date: '2026-12-04' };
    await show({}, {
      ...permit, fee_entries: [cost],
      fee_summary: { ...permit.fee_summary, escrow_held_cents: 0, escrow_charged_cents: 12550, escrow_shortfall_due_cents: 2550 },
    });
    expect(within(screen.getAllByRole('row')[1]).getAllByRole('cell').map((c) => c.textContent).slice(1, 6)).toEqual([
      'Consultant Cost Charged to EscrowEngineer', 'Drainage review', '—', expect.stringMatching(/^Invoice 118 · .*2026/), '$125.50',
    ]);
    expect(screen.getByText('Includes $25.50 of consultant costs above escrow')).toBeInTheDocument();
    expect(screen.getByText('$125.50 of consultant costs recorded')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Remove ledger entry Drainage review' })).toBeInTheDocument();
  });

  it('can only be read by applicants', async () => {
    await show({}, permit, false);
    expect(screen.getByText('Plan review')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^(Adjust|Waive|Remove|\+ Add Fee|Calculate)/ })).toBeNull();
    expect(screen.queryByLabelText('Entry Type')).toBeNull();
    expect(screen.queryByRole('columnheader', { name: 'Actions' })).toBeNull();
  });

  it('explains what happens to a quoted fee when entries are added', async () => {
    await show({}, { id: 42, fee_entries: [], fee_summary: { fees_assessed_cents: 9000 } });
    expect(screen.getByText('No itemized fee or escrow entries recorded yet.')).toBeInTheDocument();
    expect(screen.getByText(/quoted fee of \$90\.00/)).toBeInTheDocument();
  });

  it('offers changes only for fees that are still unpaid', async () => {
    await show();
    // The unpaid fee leads with Adjust; a paid fee can only be removed.
    expect(screen.getAllByRole('button', { name: /^(Adjust|Waive|Remove)/ }).map((b) => b.getAttribute('aria-label'))).toEqual([
      'Adjust fee Plan review', 'Remove ledger entry Base fee',
    ]);
    fireEvent.click(screen.getByRole('button', { name: 'More actions for ledger entry Plan review' }));
    expect(screen.getAllByRole('menuitem').map((b) => b.getAttribute('aria-label'))).toEqual([
      'Waive fee Plan review', 'Remove ledger entry Plan review',
    ]);
  });
});

describe('recording an entry', () => {
  it('sends a fee with its category', async () => {
    await show({ [`POST ${FEES}`]: { ...permit, fee_entries: [{ ...plan, description: 'Survey fee' }] } });
    type('Category', 'planner');
    type('Description (required)', ' Survey fee ');
    type('Amount ($) (required)', '80.25');
    click('+ Add Fee / Entry');
    await message('Ledger entry recorded');
    expect(sentBodies(mockApi, 'POST', FEES)).toEqual([{
      entry_type: 'fee', category: 'planner', description: 'Survey fee', amount_dollars: '80.25', payment_method: '', reference_number: '',
    }]);
    expect(screen.getByLabelText('Description (required)')).toHaveValue('');
    expect(screen.getByLabelText('Amount ($) (required)')).toHaveValue('');
  });

  it('sends a payment with its method and check number', async () => {
    await show({ [`POST ${FEES}`]: permit });
    expect(screen.queryByLabelText('Payment Method')).toBeNull();
    type('Entry Type', 'payment');
    expect(screen.queryByLabelText('Category')).toBeNull();
    type('Description (required)', 'Permit fee');
    type('Amount ($) (required)', '200');
    type('Payment Method', 'cash');
    type('Ref / Check #', '77');
    click('+ Add Fee / Entry');
    await message('Payment recorded');
    expect(sentBodies(mockApi, 'POST', FEES)).toEqual([{
      entry_type: 'payment', category: 'other', description: 'Permit fee', amount_dollars: '200', payment_method: 'cash', reference_number: '77',
    }]);
  });

  it("sends a consultant's cost with its invoice, and no check number", async () => {
    await show({ [`POST ${FEES}`]: permit });
    type('Ref / Check #', '77');
    type('Entry Type', 'escrow_charge');
    expect(screen.queryByLabelText('Ref / Check #')).toBeNull();
    expect(screen.queryByLabelText('Payment Method')).toBeNull();
    type('Category', 'engineer');
    type('Description (required)', 'Drainage review');
    type('Amount ($) (required)', '310.50');
    type('Invoice #', ' 2026-118 ');
    type('Invoice Date', '2026-12-04');
    click('+ Add Fee / Entry');
    await message('Ledger entry recorded');
    expect(sentBodies(mockApi, 'POST', FEES)).toEqual([{
      entry_type: 'escrow_charge', category: 'engineer', description: 'Drainage review', amount_dollars: '310.50', payment_method: '',
      reference_number: '', invoice_ref: '2026-118', invoice_date: '2026-12-04',
    }]);
  });

  it.each([
    ['payment', { balance_due_cents: 20000, escrow_due_cents: 4000 }, '200.00'],
    ['escrow_deposit', { balance_due_cents: 20000, escrow_due_cents: 4000 }, '40.00'],
    ['payment', { balance_due_cents: 0 }, ''],
    ['refund', { balance_due_cents: 20000, escrow_due_cents: 4000 }, ''],
    ['waiver', { balance_due_cents: 20000, escrow_due_cents: 4000 }, ''],
  ])('starts a %s at what is owed for it, if anything is', async (entry, fee_summary, amount) => {
    await show({}, { ...permit, fee_summary });
    type('Amount ($) (required)', '1');
    type('Entry Type', entry);
    expect(screen.getByLabelText('Amount ($) (required)')).toHaveValue(amount);
  });

  it.each([['refund', true], ['escrow_refund', true], ['payment', false], ['waiver', false]])(
    'says whether money goes back by itself: %s', async (entry, warned) => {
      await show();
      type('Entry Type', entry);
      expect(Boolean(screen.queryByText(/No money is sent back to a card/))).toBe(warned);
      expect(Boolean(screen.queryByLabelText('Payment Method'))).toBe(entry !== 'waiver');
    });

  it('keeps what was typed when it is refused', async () => {
    await show({ [`POST ${FEES}`]: new Error('Refund is more than the $50.00 received') });
    type('Entry Type', 'refund');
    type('Description (required)', 'Overpaid');
    type('Amount ($) (required)', '60');
    click('+ Add Fee / Entry');
    expect(await screen.findByRole('alert')).toHaveTextContent('Refund is more than the $50.00 received');
    expect(screen.getByLabelText('Entry Type')).toHaveValue('refund');
    expect(screen.getByLabelText('Description (required)')).toHaveValue('Overpaid');
    expect(screen.getByLabelText('Amount ($) (required)')).toHaveValue('60');
  });

  it('needs an amount, and sends it as it was typed for the server to read', async () => {
    await show({ [`POST ${FEES}`]: new Error('Enter a dollar amount, such as $1,234.50') });
    expect(screen.getByLabelText('Amount ($) (required)')).toBeRequired();
    type('Description (required)', 'Survey fee');
    type('Amount ($) (required)', '1,23');
    click('+ Add Fee / Entry');
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter a dollar amount');
    expect(sentBodies(mockApi, 'POST', FEES)[0].amount_dollars).toBe('1,23');
  });
});

describe('the fee calculator', () => {
  it('adds the calculated fees to the ledger', async () => {
    await show({ [`POST ${FEES}/calculate`]: { ...permit, fee_entries: [{ ...plan, description: 'Calculated Permit Fee (Valuation $50,000)' }] } });
    expect(screen.getByRole('button', { name: 'Calculate & Add to Ledger' })).toHaveAttribute('aria-disabled', 'true');
    type('Valuation ($)', '50000');
    type('Plan Review %', '50');
    click('Calculate & Add to Ledger');
    expect(await screen.findByText('Calculated Permit Fee (Valuation $50,000)')).toBeInTheDocument();
    expect(sentBodies(mockApi, 'POST', `${FEES}/calculate`)).toEqual([{ valuation_dollars: 50000, square_feet: 0, plan_review_pct: 50, add_to_ledger: true }]);
  });

  it('can use the floor area, and says why it was refused', async () => {
    await show({ [`POST ${FEES}/calculate`]: new Error('Fees on a closed permit cannot be changed') });
    type('OR Sq. Ft.', '1200');
    click('Calculate & Add to Ledger');
    expect(await screen.findByRole('alert')).toHaveTextContent('Fees on a closed permit cannot be changed');
    expect(sentBodies(mockApi, 'POST', `${FEES}/calculate`)[0]).toMatchObject({ valuation_dollars: 0, square_feet: 1200 });
    expect(screen.getByLabelText('OR Sq. Ft.')).toHaveValue(1200);
  });
});

describe('changing a fee', () => {
  it('adjusts the description and the amount', async () => {
    await show({ [`PATCH ${FEES}/1`]: { ...permit, fee_entries: [{ ...plan, description: 'Second plan review', amount_cents: 9999 }] } });
    click('Adjust fee Plan review');
    expect(screen.getByLabelText('Edit fee amount')).toHaveValue('125.50');
    type('Edit fee description', ' Second plan review ');
    type('Edit fee amount', '99.99');
    click('Save fee Plan review');
    expect(await screen.findByText('Second plan review')).toBeInTheDocument();
    expect(sentBodies(mockApi, 'PATCH', `${FEES}/1`)).toEqual([{ description: 'Second plan review', amount_dollars: '99.99' }]);
    expect(apiCalls(mockApi, 'PATCH', `${FEES}/1`)[0][1].opened).toEqual({ description: 'Plan review', amount_cents: 12550 });
    await message('Fee item updated');
  });

  it('keeps the adjustment when it is refused, and drops it on Cancel', async () => {
    await show({ [`PATCH ${FEES}/1`]: new Error('Fee ledger entry not found') });
    click('Adjust fee Plan review');
    type('Edit fee amount', '0');
    click('Save fee Plan review');
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter an amount above zero');
    expect(mockApi).not.toHaveBeenCalled();
    await waitFor(() => expect(screen.getByLabelText('Edit fee amount')).toHaveFocus());
    type('Edit fee amount', '99');
    click('Save fee Plan review');
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Fee ledger entry not found'));
    expect(screen.getByLabelText('Edit fee amount')).toHaveValue('99');
    click('Cancel editing fee Plan review');
    expect(screen.getByText('Plan review')).toBeInTheDocument();
    expect(screen.getAllByRole('row')[1]).toHaveTextContent('$125.50');
    expect(screen.queryByLabelText('Edit fee amount')).toBeNull();
  });

  it('waives a fee, and leaves the question to the server', async () => {
    await show({ [`PATCH ${FEES}/1`]: { ...permit, fee_entries: [{ ...plan, status: 'waived' }] } });
    click('Waive fee Plan review');
    expect(await screen.findByText('Waived', { selector: '.badge' })).toBeInTheDocument();
    expect(sentBodies(mockApi, 'PATCH', `${FEES}/1`)).toEqual([{ status: 'waived' }]);
    await message('Fee item waived');
  });

  it('asks what was paid before marking a fee paid, starting from what is owed', async () => {
    const owing = { ...permit, fee_entries: [{ ...plan, owed_cents: 7050 }] };
    await show({ [`PATCH ${FEES}/1`]: { ...permit, fee_entries: [{ ...plan, status: 'paid' }] } }, owing);
    click('Mark fee Plan review paid');
    expect(screen.getByLabelText('Amount Paid ($)')).toHaveValue('70.50');
    type('Amount Paid ($)', '50');
    type('How It Was Paid', 'money_order');
    type('Reference Number', ' 1042 ');
    click('Record Payment');
    await message('Payment recorded');
    expect(sentBodies(mockApi, 'PATCH', `${FEES}/1`)).toEqual([{ status: 'paid', amount_paid_dollars: '50', payment_method: 'money_order', reference_number: '1042' }]);
    expect(screen.queryByLabelText('Amount Paid ($)')).toBeNull();
  });

  it('keeps what was typed when a payment is refused, and drops it on Cancel', async () => {
    await show({ [`PATCH ${FEES}/1`]: new Error('Only $10.00 is owed on this fee') }, { ...permit, fee_entries: [{ ...plan, owed_cents: 12550 }] });
    click('Mark fee Plan review paid');
    click('Record Payment');
    expect(await screen.findByRole('alert')).toHaveTextContent('Only $10.00 is owed on this fee');
    expect(screen.getByLabelText('Amount Paid ($)')).toHaveValue('125.50');
    click('Cancel paying fee Plan review');
    expect(screen.queryByLabelText('Amount Paid ($)')).toBeNull();
  });

  it('removes an entry, and shows why it was not', async () => {
    let removable = false;
    await show({ [`DELETE ${FEES}/1`]: () => {
      if (!removable) throw new Error('This entry cannot be deleted');
      return { ...permit, fee_entries: [check] };
    } });
    click('Remove ledger entry Plan review');
    await message('This entry cannot be deleted');
    removable = true;
    click('Remove ledger entry Plan review');
    await waitFor(() => expect(screen.queryByText('Plan review')).toBeNull());
    expect(apiCalls(mockApi, 'DELETE', `${FEES}/1`)).toHaveLength(2);
  });
});

describe('the address of a fee being adjusted', () => {
  const base = '/app/permits-review/42/fees';
  afterEach(() => goTo('/'));
  itHasAnAddress({ base, edit: 'fee-1', show, press: () => click('Adjust fee Plan review'), form: 'Edit fee amount' });

  it('opens nothing for a fee that is paid', async () => {
    goTo(`${base}?edit=fee-3`);
    await show();
    expect(screen.queryByLabelText('Edit fee amount')).toBeNull();
  });

  it('counts a changed amount as unsaved, also when moving within the permit', async () => {
    goTo(base);
    await show();
    click('Adjust fee Plan review');
    expect(hasUnsavedChanges(base)).toBe(false);
    type('Edit fee amount', '99');
    expect(hasUnsavedChanges(base)).toBe(true);
    click('Cancel editing fee Plan review');
    expect(hasUnsavedChanges(base)).toBe(false);
  });
});
