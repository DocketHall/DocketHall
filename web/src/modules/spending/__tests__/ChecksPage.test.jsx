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

import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';
import { ToastProvider } from '../../../core/toast.jsx';
import ChecksPage from '../ChecksPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const NOTHING = { months: [], month: '', paid: '$0.00', claimed: '$0.00', different: [], unpaid: [], missing: [], without_claim: [] };
const OCTOBER = {
  months: ['2026-10', '2026-09'], month: '2026-10', paid: '$900.00', claimed: '$800.00',
  different: [{ number: '305', vendor: 'Example Paving', voided: true, paid: '$0.00', claimed: '$29.40', claims: ['58', '59'] }],
  unpaid: [{ id: 3, number: '61', claimed_on: '2026-10-05', vendor: 'Power Co', check_number: '', amount: '$5.00' }],
  missing: ['301 to 303'],
  without_claim: [{ id: 4, number: 'eft1', paid_on: '2026-10-09', vendor: 'Payroll', description: 'Office', amount: '$100.00' }],
};
let answer;
const show = (permissions = ['spending.view', 'spending.manage']) => render(<ToastProvider><ChecksPage me={{ permissions }} /></ToastProvider>);

beforeEach(() => {
  answer = OCTOBER;
  mockApi.mockReset();
  mockApi.mockImplementation(async (path) => (
    path.endsWith('/import') ? { added: 1, changed: 0, unchanged: 0, total: '$5.00', first_on: '2026-10-01', last_on: '2026-10-31' } : answer
  ));
});

it('shows each difference in its own table, for the month that is chosen', async () => {
  show();
  const different = await screen.findByRole('table', { name: 'Another Amount' });
  for (const text of ['Voided', '$29.40', '58, 59']) expect(within(different).getByText(text)).toBeInTheDocument();
  expect(within(screen.getByRole('table', { name: 'Claims Without a Check' })).getByText('None')).toBeInTheDocument();
  expect(screen.getByText('301 to 303')).toBeInTheDocument();
  expect(within(screen.getByRole('table', { name: 'Paid Without a Claim' })).getByText('Payroll')).toBeInTheDocument();
  expect(screen.getByLabelText('Month')).toHaveDisplayValue('October 2026');
  fireEvent.change(screen.getByLabelText('Month'), { target: { value: '2026-09' } });
  await waitFor(() => expect(mockApi.mock.lastCall[0]).toContain('month=2026-09'));
});

it('says that all is well', async () => {
  answer = { ...OCTOBER, different: [], unpaid: [], missing: [], without_claim: [] };
  show(['spending.view']);
  for (const text of ['Every check has the amount of its claims.', 'Every claim has its check.', 'No number was passed over.', 'Every check has a claim.']) {
    expect(await screen.findByText(text)).toBeInTheDocument();
  }
  expect(screen.queryByRole('button', { name: 'Import Register' })).toBeNull();
});

it('compares again after an import', async () => {
  answer = NOTHING;
  show();
  expect(await screen.findByText('No register was imported yet.')).toBeInTheDocument();
  answer = OCTOBER;
  fireEvent.change(screen.getByLabelText(/^Disbursements Register/), { target: { files: [new File(['%PDF'], 'october.pdf', { type: 'application/pdf' })] } });
  fireEvent.click(screen.getByRole('button', { name: 'Import Register' }));
  expect(await screen.findByText(/1 payment added/)).toBeInTheDocument();
  expect(await screen.findByText('301 to 303')).toBeInTheDocument();
});
