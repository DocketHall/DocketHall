import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import UtilityAccountsTab from '../UtilityAccountsTab.jsx';
import UtilityDelinquencyTab from '../UtilityDelinquencyTab.jsx';
import UtilityBillingWorkspace from '../UtilityBillingWorkspace.jsx';

const mockApi = vi.fn();
const mockToast = vi.fn();

vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (...args) => mockApi(...args),
  formatDate: (d) => d || '—',
  formatDateOnly: (d) => d || '—',
  hasPermission: () => true,
}));

vi.mock('../../../core/toast.jsx', () => ({
  useToast: () => mockToast,
}));

vi.mock('../../../core/BillingManagePage.jsx', () => ({
  default: ({ pageTitle, hideTabs }) => (
    <div data-testid="billing-manage-mock" data-hide-tabs={String(Boolean(hideTabs))}>
      <h1>{pageTitle}</h1>
    </div>
  ),
}));

describe('Utilities module workflows', () => {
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

    render(<UtilityDelinquencyTab settings={{ late_fee_mode: 'pct', late_penalty_pct: 5, late_fee_grace_days: 5 }} />);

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

  it('renders UtilityBillingWorkspace sub-views without duplicate right-hand tabs and saves city rules', async () => {
    mockApi.mockImplementation(async (url, opts) => {
      if (url === '/api/utilities/settings' && !opts) {
        return {
          utility_name: 'Oakridge Water',
          late_fee_mode: 'pct',
          late_penalty_pct: 5,
          late_fee_flat: 15,
          late_fee_grace_days: 5,
          tax_cert_min_balance: 50,
          tax_cert_cutoff_month: 11,
          tax_cert_admin_fee: 25,
          tax_cert_county_name: 'Oak County Auditor',
        };
      }
      if (url === '/api/utilities/batches') return [];
      if (url === '/api/utilities/settings' && opts?.method === 'PUT') return JSON.parse(opts.body);
      return {};
    });

    const { container } = render(<UtilityBillingWorkspace initialTab="rates" />);
    expect(container.querySelector('.tabs')).toBeNull();

    expect(await screen.findByDisplayValue('Oakridge Water')).toBeInTheDocument();
    expect(screen.getByDisplayValue('Oak County Auditor')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Save Rates & Statement Settings' }));
    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/utilities/settings',
        expect.objectContaining({ method: 'PUT' }),
      );
    });
  });
});
