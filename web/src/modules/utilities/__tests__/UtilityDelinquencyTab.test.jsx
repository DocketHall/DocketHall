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
import UtilityDelinquencyTab from '../UtilityDelinquencyTab.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));
vi.mock('../../../core/BillingManagePage.jsx', () => ({ default: () => null }));

describe('late fee preview and certified roll', () => {
  const serve = (routes) => serveApi(mockApi, routes, { fallback: [], anyQuery: true });
  const show = (ui) => render(<><ConfirmDialogHost />{ui}</>);
  const posts = () => mockApi.mock.calls.filter(([, o]) => o?.method === 'POST').map(([p]) => p);

  beforeEach(() => {
    mockApi.mockReset();
  });

  it('previews late fees and does nothing when staff cancel', async () => {
    serve({ 'POST /api/utilities/apply-late-fees': { applied: 4, fee_total_cents: 8050, emails: 2 } });
    show(<UtilityDelinquencyTab settings={{ late_fee_mode: 'both', late_fee_flat: 15, late_penalty_pct: 5 }} />);
    expect(await screen.findByText(/\$15\.00 \+ 5\.00% of unpaid balance/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Apply Late Fees/ }));
    const confirm = await screen.findByRole('dialog', { name: 'Apply late fees?' });
    expect(confirm).toHaveTextContent('totaling $80.50 to 4 overdue utility bill(s) and email 2 customer(s)');
    fireEvent.click(within(confirm).getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.getByRole('button', { name: /Apply Late Fees/ })).toBeEnabled());
    expect(posts()).toEqual(['/api/utilities/apply-late-fees?dry_run=true']);
  });

  it('links to the certified roll after certification', async () => {
    serve({ 'GET /api/utilities/tax-certification': { items: [], count: 0, total_certified: 0, certified_count: 2, certified_total: 330 } });
    show(<UtilityDelinquencyTab settings={null} />);
    const link = await screen.findByRole('link', { name: 'Certified roll CSV' });
    expect(link.getAttribute('href')).toMatch(/roll=certified$/);
  });
});

describe('late fees and tax roll', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  it('applies late fees and certifies delinquent tax roll', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    mockApi.mockImplementation(async (url, opts) => {
      if (url.startsWith('/api/utilities/tax-certification?')) {
        return {
          count: 1,
          total_certified: 150.0,
          items: [
            {
              account_id: 1,
              account_number: 'U-300',
              customer_name: 'Dan Delinquent',
              parcel_id: 'PAR-30',
              service_address: '30 Pine St',
              unpaid_balance: 125.0,
              admin_fee: 25.0,
              certified_total: 150.0,
              already_certified: false,
            },
          ],
        };
      }
      if (url === '/api/utilities/apply-late-fees?dry_run=true') {
        return { dry_run: true, applied: 2, fee_total_cents: 1250, emails: 1 };
      }
      if (url === '/api/utilities/apply-late-fees' && opts?.method === 'POST') {
        return { applied: 2 };
      }
      if (url.startsWith('/api/utilities/tax-certification/certify') && opts?.method === 'POST') {
        return { certified_count: 1, year: Number(new Date().getFullYear()) };
      }
      return {};
    });

    render(<UtilityDelinquencyTab settings={{ late_fee_mode: 'percent', late_penalty_pct: 5, late_fee_grace_days: 5 }} />);

    expect(await screen.findByText('U-300')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Apply Late Fees to Overdue Utility Bills' }));
    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/utilities/apply-late-fees', { method: 'POST' });
    });

    fireEvent.click(screen.getByRole('button', { name: 'Certify 1 Account(s)' }));
    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        expect.stringContaining('/api/utilities/tax-certification/certify?year='),
        { method: 'POST' },
      );
    });
    confirmSpy.mockRestore();
  });
});
