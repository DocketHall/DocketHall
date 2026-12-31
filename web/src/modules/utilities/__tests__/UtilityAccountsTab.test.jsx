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
import { expectNumbersToMatchRows } from '../../../test/filters.js';
import { sentBodies, serveApi } from '../../../test/api.js';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import UtilityAccountsTab from '../UtilityAccountsTab.jsx';

const mockApi = vi.fn();
const mockToast = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));
vi.mock('../../../core/BillingManagePage.jsx', () => ({ default: () => null }));

describe('accounts and meters', () => {
  beforeEach(() => {
    mockApi.mockReset();
    mockToast.mockReset();
  });

  it('lists accounts, approves pending application, and transfers meter', async () => {
    const accounts = [
      {
        id: 1,
        account_number: 'U-100',
        customer_name: 'Alice Seller',
        service_address: '10 Oak St',
        parcel_id: 'PAR-10',
        meter_id: 'M-10',
        status: 'active',
        previous_balance: 0,
        last_read_value: 1200,
      },
      {
        id: 2,
        account_number: 'APP-200',
        customer_name: 'Bob Applicant',
        service_address: '20 Oak St',
        parcel_id: 'PAR-20',
        meter_id: 'M-20',
        status: 'pending',
        previous_balance: 0,
        last_read_value: 500,
      },
    ];

    mockApi.mockImplementation(async (url, opts) => {
      if (url === '/api/utilities/accounts' && !opts) return accounts;
      if (url === '/api/utilities/accounts/2/approve' && opts?.method === 'POST') {
        return { ...accounts[1], status: 'active' };
      }
      if (url === '/api/utilities/accounts/1/transfer' && opts?.method === 'POST') {
        return { new_account: { id: 3, account_number: 'U-101' } };
      }
      return {};
    });

    render(<UtilityAccountsTab />);

    expect(await screen.findByText('U-100')).toBeInTheDocument();
    expect(screen.getByText('APP-200')).toBeInTheDocument();

    // Approve pending application
    fireEvent.click(screen.getByRole('button', { name: /approve/i }));
    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/utilities/accounts/2/approve', { method: 'POST' });
    });

    // Open transfer modal for Alice Seller
    fireEvent.click(screen.getByRole('button', { name: /transfer/i }));
    expect(screen.getByRole('button', { name: 'Complete Account Transfer' })).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/New Resident Name/), {
      target: { value: 'Carol Buyer' },
    });
    fireEvent.change(screen.getByLabelText(/New Account #/), {
      target: { value: 'U-101' },
    });
    const replaced = /The meter was replaced or started again from zero \(the last reading was 1,200\)/;
    expect(screen.queryByLabelText(replaced)).toBeNull();
    fireEvent.change(screen.getByLabelText('Final Meter Read'), { target: { value: '50' } });
    fireEvent.click(screen.getByLabelText(replaced));
    fireEvent.click(screen.getByRole('button', { name: 'Complete Account Transfer' }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/utilities/accounts/1/transfer',
        expect.objectContaining({ method: 'POST' }),
      );
    });
    const [, sent] = mockApi.mock.calls.find(([url]) => url === '/api/utilities/accounts/1/transfer');
    expect(JSON.parse(sent.body)).toMatchObject({ final_read_value: 50, meter_replaced: true });
  });
});

describe('inside or outside the city', () => {
  const inside = { id: 1, account_number: 'U-1', customer_name: 'Ann', service_address: '1 Oak St', status: 'active', outside_city: false };
  const outside = { id: 2, account_number: 'U-2', customer_name: 'Bo', service_address: '2 Rural Rd', status: 'active', outside_city: true };

  beforeEach(() => {
    mockApi.mockReset();
    mockToast.mockReset();
    serveApi(mockApi, {
      'GET /api/utilities/accounts': [inside, outside],
      'POST /api/utilities/accounts': {},
      'PATCH /api/utilities/accounts/1': { ...inside, outside_city: true },
    }, { fallback: [], anyQuery: true });
  });

  it('is chosen when an account is created, and is inside unless staff say so', async () => {
    render(<UtilityAccountsTab />);
    fireEvent.click(screen.getByRole('button', { name: '+ New Utility Account' }));
    expect(screen.getByLabelText('Service Location')).toHaveValue('false');
    fireEvent.change(screen.getByLabelText('Service Location'), { target: { value: 'true' } });
    fireEvent.submit(screen.getByRole('button', { name: 'Create Account' }).closest('form'));
    await waitFor(() => expect(sentBodies(mockApi, 'POST', '/api/utilities/accounts')).toEqual([expect.objectContaining({ outside_city: true })]));
  });

  it('is shown, filtered, and changed at once: the same button changes it back', async () => {
    render(<><ConfirmDialogHost /><UtilityAccountsTab outsideRatesMissing /></>);
    expect(within((await screen.findByText('U-2')).closest('tr')).getByText('Outside the city')).toBeInTheDocument();
    expect(screen.getByText(/no outside rates are entered/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Location Filter'), { target: { value: 'inside' } });
    expect(screen.queryByText('U-2')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Mark outside the city: utility account U-1' }));
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith(
      expect.stringMatching(/^U-1 is now outside the city\. .*cannot be billed from meter readings/), 'ok'));
    expect(sentBodies(mockApi, 'PATCH', '/api/utilities/accounts/1')).toEqual([{ outside_city: true }]);
    expect(screen.queryByText('U-1')).toBeNull(); // no longer inside
  });
});

describe('what was typed', () => {
  const account = { id: 1, account_number: 'U-1', customer_name: 'Ann', service_address: '1 Oak St', status: 'active', last_read_value: 1200 };
  const refused = () => { throw new Error('Try later'); };
  const routes = { 'GET /api/utilities/accounts': [account], 'POST /api/utilities/accounts': refused, 'POST /api/utilities/accounts/1/transfer': refused };

  beforeEach(() => {
    mockApi.mockReset();
    serveApi(mockApi, routes, { fallback: [], anyQuery: true });
  });

  it('about a new account stays when it is refused', async () => {
    render(<UtilityAccountsTab />);
    fireEvent.click(screen.getByRole('button', { name: '+ New Utility Account' }));
    const box = screen.getByLabelText(/^Account/);
    fireEvent.change(box, { target: { value: 'U-9' } });
    fireEvent.submit(box.closest('form'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(box).toHaveValue('U-9');
  });

  it('about a transfer stays when it is refused', async () => {
    render(<UtilityAccountsTab />);
    fireEvent.click(await screen.findByRole('button', { name: /transfer/i }));
    expect(screen.getByLabelText('Final Meter Read')).toHaveValue(1200);
    fireEvent.change(screen.getByLabelText(/New Resident Name/), { target: { value: 'Carol' } });
    fireEvent.submit(screen.getByRole('button', { name: 'Complete Account Transfer' }).closest('form'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(screen.getByLabelText(/New Resident Name/)).toHaveValue('Carol');
  });
});

it('lists as many accounts as each choice says', async () => {
  const account = (id, status, outside_city = false) => ({ id, account_number: `U-${id}`, customer_name: `Customer ${id}`, status, outside_city });
  serveApi(mockApi, { '/api/utilities/accounts': [account(1, 'active'), account(2, 'active', true), account(3, 'pending'), account(4, 'closed', true), account(5, 'pending')] });
  render(<UtilityAccountsTab />);
  await screen.findByText('U-1');
  const shown = () => screen.queryAllByText(/^U-\d$/).length;
  await expectNumbersToMatchRows(screen.getByLabelText('Status Filter'), shown);
  await expectNumbersToMatchRows(screen.getByLabelText('Location Filter'), shown);
  fireEvent.change(screen.getByLabelText('Location Filter'), { target: { value: 'outside' } });
  await expectNumbersToMatchRows(screen.getByLabelText('Status Filter'), shown);
});
