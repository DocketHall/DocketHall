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
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { serveApi } from '../../../test/api.js';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import { ToastProvider } from '../../../core/toast.jsx';
import UtilityDelinquencyTab from '../UtilityDelinquencyTab.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/BillingManagePage.jsx', () => ({ default: () => null }));

describe('late fee preview and certified roll', () => {
  const serve = (routes) => serveApi(mockApi, routes, { fallback: [], anyQuery: true });
  const show = (ui) => render(<><ConfirmDialogHost />{ui}</>);
  const posts = () => mockApi.mock.calls.filter(([, o]) => o?.method === 'POST').map(([p]) => p);

  beforeEach(() => {
    mockApi.mockReset();
  });

  it('says which overdue statements were left out when nothing was charged', async () => {
    serve({ 'POST /api/utilities/apply-late-fees': { applied: 0, emailed: 0, left_out: '2 overdue statements are left out until emailed to the customer.' } });
    render(<ToastProvider><UtilityDelinquencyTab settings={null} /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: /Apply Late Fees/ }));
    expect(await screen.findByText('No overdue utility bills need a late fee. 2 overdue statements are left out until emailed to the customer.')).toBeInTheDocument();
  });

  it.each([[4, 'Applied late fees to 4 overdue utility bills (2 emailed)'], [0, 'No overdue utility bills need a late fee']])('says what applying late fees did to %s bills', async (applied, said) => {
    serve({ 'POST /api/utilities/apply-late-fees': { applied, emailed: 2 } });
    render(<ToastProvider><UtilityDelinquencyTab settings={{ late_fee_mode: 'both', late_fee_flat: 15, late_penalty_pct: 5 }} /></ToastProvider>);
    expect(await screen.findByText(/\$15\.00 \+ 5\.00% of unpaid balance/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Apply Late Fees/ }));
    expect(await screen.findByText(said)).toBeInTheDocument();
    expect(posts()).toEqual(['/api/utilities/apply-late-fees']);
  });

  it('links to the certified roll after certification', async () => {
    serve({ 'GET /api/utilities/tax-certification': { items: [], count: 0, total_certified: 0, certified_count: 2, certified_total: 330 } });
    show(<UtilityDelinquencyTab settings={null} />);
    const link = await screen.findByRole('link', { name: 'Certified roll CSV' });
    expect(link.getAttribute('href')).toMatch(/roll=certified$/);
  });

  it('lists the accounts without a parcel ID, and says they are left out before and after certifying', async () => {
    const row = (id, over) => ({ account_id: id, account_number: `U-${id}`, customer_name: 'Pat', service_address: '1 Elm St', status: 'active', utility_balance: 70, ...over });
    serve({
      'GET /api/utilities/tax-certification': { items: [row(1, { parcel_id: 'PAR-1' })], count: 1, total_certified: 70, no_parcel: [row(2)] },
      'POST /api/utilities/tax-certification/certify': { year: 2026, certified_count: 1, no_parcel: ['U-2'] },
    });
    render(<ToastProvider><ConfirmDialogHost /><UtilityDelinquencyTab settings={null} /></ToastProvider>);
    const left = await screen.findByRole('table', { name: 'Accounts without a parcel ID' });
    expect(left).toHaveTextContent('U-2');
    expect(left).not.toHaveTextContent('U-1');
    fireEvent.click(screen.getByRole('button', { name: 'Certify 1 Account' }));
    expect(await screen.findByText(/Left out, with no parcel ID: U-2/)).toBeInTheDocument();
  });

  it('saves a parcel ID that was missing and reads the roll again', async () => {
    const routes = {
      'GET /api/utilities/tax-certification': { items: [], count: 0, total_certified: 0, no_parcel: [{ account_id: 2, account_number: 'U-2', customer_name: 'Pat', utility_balance: 70 }] },
      'PATCH /api/utilities/accounts/2': {},
    };
    serve(routes);
    show(<UtilityDelinquencyTab settings={null} />);
    const box = await screen.findByLabelText('Parcel ID for U-2');
    expect(screen.getByRole('button', { name: 'Save parcel ID for U-2' })).toHaveAttribute('aria-disabled', 'true');
    fireEvent.change(box, { target: { value: ' PAR-2 ' } });
    routes['GET /api/utilities/tax-certification'] = { items: [], count: 0, total_certified: 0, no_parcel: [] };
    fireEvent.click(screen.getByRole('button', { name: 'Save parcel ID for U-2' }));
    await waitFor(() => expect(screen.queryByLabelText('Parcel ID for U-2')).not.toBeInTheDocument());
    const saved = mockApi.mock.calls.find(([path]) => path === '/api/utilities/accounts/2');
    expect(JSON.parse(saved[1].body)).toEqual({ parcel_id: 'PAR-2' });
    await waitFor(() => expect(screen.getByRole('heading', { name: /Year-End Delinquent/ })).toHaveFocus());
  });
});

it('keeps a parcel ID that was refused', async () => {
  serveApi(mockApi, {
    'GET /api/utilities/tax-certification': { items: [], count: 0, total_certified: 0, no_parcel: [{ account_id: 2, account_number: 'U-2', customer_name: 'Pat', utility_balance: 70 }] },
    'PATCH /api/utilities/accounts/2': () => { throw new Error('Try later'); },
  }, { fallback: [], anyQuery: true });
  render(<ToastProvider><UtilityDelinquencyTab settings={null} /></ToastProvider>);
  fireEvent.change(await screen.findByLabelText('Parcel ID for U-2'), { target: { value: 'PAR-2' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save parcel ID for U-2' }));
  expect(await screen.findByText('Try later')).toBeInTheDocument();
  expect(screen.getByLabelText('Parcel ID for U-2')).toHaveValue('PAR-2');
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
              utility_balance: 125.0,
              admin_fee: 25.0,
              total_certified: 150.0,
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

    fireEvent.click(screen.getByRole('button', { name: 'Certify 1 Account' }));
    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        expect.stringContaining('/api/utilities/tax-certification/certify?year='),
        { method: 'POST' },
      );
    });
    confirmSpy.mockRestore();
  });
});
