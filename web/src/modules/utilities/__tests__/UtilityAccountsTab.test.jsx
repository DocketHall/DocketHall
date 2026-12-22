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
import { serveApi } from '../../../test/api.js';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import { ApiError } from '../../../core/api.js';
import UtilityAccountsTab from '../UtilityAccountsTab.jsx';

const mockApi = vi.fn();
const mockToast = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));
vi.mock('../../../core/BillingManagePage.jsx', () => ({ default: () => null }));

describe('approving applications', () => {
  const serve = (routes) => serveApi(mockApi, routes, { fallback: [], anyQuery: true });
  const show = (ui) => render(<><ConfirmDialogHost />{ui}</>);

  beforeEach(() => {
    mockApi.mockReset();
    mockToast.mockReset();
  });

  it('lets staff approve an application when the prior account still owes money', async () => {
    serve({
      'GET /api/utilities/accounts': [{ id: 2, account_number: 'APP-2', customer_name: 'Bo', status: 'pending' }],
      'POST /api/utilities/accounts/2/approve': (_opts, url) => {
        if (!url.includes('force_close_with_balance=true')) throw new ApiError('The prior active account U-1 has an unpaid balance of $30.00.', 409);
        return {};
      },
    });
    show(<UtilityAccountsTab />);
    fireEvent.click(await screen.findByRole('button', { name: 'Approve utility account APP-2' }));
    const confirm = await screen.findByRole('dialog', { name: 'Close the prior account?' });
    expect(confirm).toHaveTextContent('$30.00');
    fireEvent.click(within(confirm).getByRole('button', { name: 'Close it and approve' }));
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Approved APP-2', 'ok'));
  });

  it('asks before closing another customer\'s account', async () => {
    serve({
      'GET /api/utilities/accounts': [{ id: 2, account_number: 'APP-2', customer_name: 'Bo', status: 'pending' }],
      'POST /api/utilities/accounts/2/approve': (_opts, url) => {
        if (!url.includes('confirm_close_existing=true')) throw new ApiError('Approving this application will close active account U-1 (Ann).', 409);
        return {};
      },
    });
    show(<UtilityAccountsTab />);
    fireEvent.click(await screen.findByRole('button', { name: 'Approve utility account APP-2' }));
    const confirm = await screen.findByRole('dialog', { name: 'Close the prior account?' });
    expect(confirm).toHaveTextContent('U-1 (Ann)');
    fireEvent.click(within(confirm).getByRole('button', { name: 'Close it and approve' }));
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Approved APP-2', 'ok'));
  });
});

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
        previous_balance: '0.00',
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
        previous_balance: '0.00',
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
    fireEvent.click(screen.getByRole('button', { name: 'Complete Account Transfer' }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/utilities/accounts/1/transfer',
        expect.objectContaining({ method: 'POST' }),
      );
    });
  });
});
