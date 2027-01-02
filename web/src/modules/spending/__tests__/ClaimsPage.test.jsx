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
import ClaimsPage from '../ClaimsPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const claim = (id, fields = {}) => ({
  id, number: `586${id}`, claimed_on: '2026-10-29', vendor: 'Example Paving', description: 'Patch', check_number: '34303', approved: true, voided: false,
  amount: '$31.15', accounts: [{ code: '100-41955-200', amount: '$31.15' }], approval_id: null, approval_purpose: '', may_count: true, alike: [], ...fields,
});
const approval = (id, purpose, vendor, fields = {}) => ({
  id, purpose, vendor, account_code: '', code: '', ends_on: '', ended: false, status: 'open', approved_on: '2026-03-10', decided_on: '2026-03-10', reference: 'Motion',
  limit: '$1,000.00', month_limit: '', quarter_limit: '', spent: '$0.00', left: '$1,000.00', percent: 0, level: 'within', invoice_count: 0, ...fields,
});
const CLERK = { permissions: ['spending.view', 'spending.manage'] };
const show = (me = CLERK) => render(<ToastProvider><ClaimsPage me={me} /></ToastProvider>);

beforeEach(() => {
  mockApi.mockReset();
  mockApi.mockImplementation(async (path, opts) => {
    if (path.endsWith('/import')) return { added: 2, changed: 0, unchanged: 1, total: '$62.30', first_on: '2026-10-01', last_on: '2026-10-31', counted_differently: ['58651'] };
    if (opts?.method) return { ...approval(5, 'Oak Street', 'Example Paving'), decisions: [], invoices: [] };
    if (path.startsWith('/api/spending/approvals')) return [approval(4, 'Mowing', 'Lawns Inc'), approval(6, 'Repairs', 'Anyone', { account_code: '100-41955-200', code: 'AUTH-PW-03' }), approval(5, 'Oak Street', 'EXAMPLE PAVING')];
    return [
      claim(64, { alike: ['58706'] }), claim(65, { voided: true, may_count: false, amount: '$0.00' }), claim(66, { approval_id: 5, approval_purpose: 'Oak Street', may_count: false }),
      claim(67, { amount: '-$5.00', approved: false, may_count: false }),
    ];
  });
});

it('shows what to look at, and counts a claim toward an approval', async () => {
  show();
  const select = await screen.findByLabelText('Approval for claim 58664');
  expect(screen.getByText(/Same vendor and amount as claim 58706/)).toBeInTheDocument();
  expect(screen.getByText('Voided')).toBeInTheDocument();
  expect(screen.getByText('Not marked approved')).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Oak Street' })).toHaveAttribute('href', '/app/spending/5');
  // Not for one that is voided, counted or a credit.
  expect(screen.getAllByLabelText(/^Approval for claim/)).toHaveLength(1);
  expect(within(select).getAllByRole('option').map((o) => o.textContent)).toEqual(['Count toward…', 'Oak Street (EXAMPLE PAVING)', 'AUTH-PW-03 Repairs (Anyone)', 'Mowing (Lawns Inc)']);
  fireEvent.change(select, { target: { value: '5' } });
  fireEvent.click(screen.getByRole('button', { name: /Count/ }));
  await waitFor(() => expect(mockApi).toHaveBeenCalledWith('/api/spending/claims/64/count', expect.objectContaining({ body: '{"approval_id":5}' })));
  fireEvent.click(screen.getByRole('button', { name: 'Look at These' }));
  await waitFor(() => expect(mockApi.mock.calls.some(([path]) => path.includes('show=look'))).toBe(true));
});

it('says what an import did', async () => {
  show();
  fireEvent.click(screen.getByRole('button', { name: 'Import Claims' }));
  expect(await screen.findByText('Choose the report first.')).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/^Claims History Report/), { target: { files: [new File(['%PDF'], 'october.pdf', { type: 'application/pdf' })] } });
  fireEvent.click(screen.getByRole('button', { name: 'Import Claims' }));
  expect(await screen.findByText(/2 claims added, 0 changed, 1 unchanged/)).toBeInTheDocument();
  expect(screen.getByText(/another amount than the invoice/)).toHaveTextContent('58651');
});

it('is only to read for those who may not manage it', async () => {
  show({ permissions: ['spending.view'] });
  expect(await screen.findAllByText('Example Paving')).toHaveLength(4);
  expect(screen.queryByRole('button', { name: 'Import Claims' })).toBeNull();
  expect(screen.queryByLabelText('Approval for claim 58664')).toBeNull();
});
