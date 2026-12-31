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
import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import UtilityBillingWorkspace from '../UtilityBillingWorkspace.jsx';
import { findRowAction } from '../../../test/rowMenu.js';

vi.mock('../../../core/toast.jsx', () => ({ useToast: () => vi.fn() }));

let answers;

beforeEach(() => {
  answers = {};
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => new Response(JSON.stringify(answers[url] || []), {
    headers: { 'Content-Type': 'application/json' },
  }));
});

afterEach(() => vi.restoreAllMocks());

function importReadings() {
  render(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/batch' });
  const input = screen.getByLabelText('Meter readings CSV file');
  fireEvent.change(input, { target: { files: [new File(['x'], 'readings.csv')] } });
  fireEvent.submit(input.closest('form'));
}

it('sends the readings as a request the server accepts from this site', async () => {
  answers['/api/utilities/import-csv'] = { batch_id: 'B2', created_count: 7, pdf_url: '/b2.pdf' };
  importReadings();
  expect(await screen.findByText(/7 utility bills generated/)).toBeInTheDocument();
  const [, sent] = globalThis.fetch.mock.calls.find(([url]) => url === '/api/utilities/import-csv');
  expect(sent.method).toBe('POST');
  expect(sent.body.get('file').name).toBe('readings.csv');
  expect(new Headers(sent.headers).get('X-Requested-With')).toBeTruthy();
});

it.each([
  ['/api/utilities/batches/B1/pdf', '/api/utilities/batches/B1/pdf'], ['javascript:alert(1)', '#'], ['//evil.example/x', '#'],
])('links the statements to %s only if it is safe', async (address, linked) => {
  answers['/api/utilities/batches'] = [{ batch_id: 'B1', billing_date: '2026-12-01', bill_count: 1, paid_count: 0, pdf_url: address }];
  answers['/api/utilities/import-csv'] = { batch_id: 'B2', created_count: 1, pdf_url: address };
  importReadings();
  expect(await findRowAction(/Download All Statements PDF for batch B1/)).toHaveAttribute('href', linked);
  expect(await screen.findByRole('link', { name: /Download Combined Statements PDF/ })).toHaveAttribute('href', linked);
});

it('links every part of a batch too large for one PDF', async () => {
  answers['/api/utilities/batches'] = [{ batch_id: 'B1', billing_date: '2026-12-01', bill_count: 450, paid_count: 0, pdf_url: '/b1.pdf' }];
  render(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/batch' });
  expect(await findRowAction(/Statements 401 to 450 PDF for batch B1/)).toHaveAttribute('href', '/b1.pdf?limit=200&offset=400');
});

it('names the accounts the file created', async () => {
  answers['/api/utilities/import-csv'] = { batch_id: 'B2', created_count: 2, new_accounts: ['A-100', 'A-101'], pdf_url: '/b2.pdf' };
  importReadings();
  expect(await screen.findByText(/New customer accounts created: A-100, A-101\./)).toBeInTheDocument();
});

it('shows what was billed otherwise than the file said', async () => {
  answers['/api/utilities/import-csv'] = {
    batch_id: 'B2', created_count: 1, pdf_url: '/b2.pdf', notes: [{ row: 2, account_number: 'A-1', error: 'The credit was used.' }],
  };
  importReadings();
  expect(await screen.findByRole('list', { name: 'Billed, but not as the file said' })).toHaveTextContent('Row 2 (A-1): The credit was used.');
});

it('offers no download or mailing when no bill was made', async () => {
  answers['/api/utilities/import-csv'] = {
    batch_id: 'B2', created_count: 0, pdf_url: '/b2.pdf', errors: [{ row: 2, account_number: 'A-1', error: 'Invalid due_date' }],
  };
  importReadings();
  expect(await screen.findByText('No bills were generated.')).toBeInTheDocument();
  expect(screen.getByText(/Invalid due_date/)).toBeInTheDocument();
  expect(screen.queryByRole('link', { name: /Download Combined Statements PDF/ })).toBeNull();
  expect(screen.queryByRole('button', { name: /Send via Mail Service/ })).toBeNull();
});
