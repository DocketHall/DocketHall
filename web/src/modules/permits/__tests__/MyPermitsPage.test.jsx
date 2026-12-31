import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, serveApi } from '../../../test/api.js';
import { permitLine } from '../../../test/permitLine.js';
import MyPermitsPage from '../MyPermitsPage.jsx';
import { findRowAction } from '../../../test/rowMenu.js';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const fail = (status, message) => Object.assign(new Error(message), { status });
const callsTo = (path, method) => apiCalls(mockApi, method, path);
const serve = (routes) => serveApi(mockApi, routes);
const permit = {
  id: 42,
  permit_number: 'PRM-2026-0042',
  permit_type_name: 'Fence Permit',
  permit_use_name: 'Fence',
  status: 'submitted',
  payment_status: 'unpaid',
  fee_amount: '$120.00',
  applicant_name: 'Jane Resident',
  property_address: '10 Oak St',
  contractor_id: 7,
  contractor_name: 'North Builders',
  contractor_license: 'GC-1',
  fee_summary: { fees_assessed_cents: 12000, payments_cents: 8000, balance_due_cents: 4000 },
  created_at: '2026-12-01T12:00:00Z',
};

beforeEach(() => {
  mockApi.mockReset();
  localStorage.clear();
  sessionStorage.clear();
  serve({});
});

describe('MyPermitsPage', () => {
  it('deletes a draft', async () => {
    serve({ 'GET /api/permits/mine': [{ ...permitLine(permit), status: 'draft' }] });
    render(<MyPermitsPage onNavigate={vi.fn()} />);
    fireEvent.click(await findRowAction(/Delete draft permit/));
    await waitFor(() => expect(callsTo('/api/permits/42', 'DELETE')).toHaveLength(1));
  });

  it('shows a load failure instead of an empty list', async () => {
    serve({ 'GET /api/permits/mine': () => { throw fail(500, 'Server error'); } });
    render(<MyPermitsPage onNavigate={vi.fn()} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Server error');
    expect(screen.queryByText(/not submitted any permit/)).toBeNull();
  });

  it('says that a permit could not be opened, tries again, and goes back to the list', async () => {
    const answers = [fail(500, 'Server error'), fail(500, 'Still down'), permit];
    serve({ 'GET /api/permits/mine': [permitLine(permit)], 'GET /api/permits/42': () => { const next = answers.shift(); if (next instanceof Error) throw next; return next; } });
    render(<MyPermitsPage onNavigate={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Open permit PRM-2026-0042' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Server error');
    fireEvent.click(screen.getByRole('button', { name: /Back to Permits/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'Open permit PRM-2026-0042' }));
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Still down'));
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByRole('heading', { name: /PRM-2026-0042/ })).toBeInTheDocument();
  });

  it('offers an accessible version beside the permit PDF', async () => {
    serve({ 'GET /api/permits/mine': [permitLine(permit)] });
    render(<MyPermitsPage onNavigate={vi.fn()} />);
    expect(await screen.findByRole('button', { name: 'Request an accessible version of Permit PRM-2026-0042' })).toBeInTheDocument();
  });
});

it.each([
  ['offers the applicant no renewal after a revoked one', [], false],
  ['still offers it to staff who manage permits', ['permits.manage'], true],
])('%s', async (_, permissions, offered) => {
  serve({ 'GET /api/permits/mine': [{ ...permitLine(permit), status: 'issued', permit_kind: 'annual_license', renewable: true, renewal_revoked: true }] });
  render(<MyPermitsPage onNavigate={vi.fn()} me={{ permissions }} />);
  await screen.findByRole('button', { name: 'Open permit PRM-2026-0042' });
  expect(screen.queryByText('To renew, contact City Hall.') === null).toBe(offered);
  if (offered) expect(await findRowAction(/Renew permit/)).toBeInTheDocument();
  else {
    await expect(findRowAction(/Renew permit/)).rejects.toThrow();
  }
});

it.each([
  ['names what an open application lacks and owes', { status: 'submitted' }, true, 'Amount due: $65.00'],
  ['names no missing documents once issued, but still the money', { status: 'issued' }, false, 'Amount due: $65.00'],
  ['asks no money where the server says that nothing is due', { status: 'draft', fee_summary: { balance_due_cents: 0, escrow_due_cents: 0 } }, true, null],
])('%s', async (_, change, documents, due) => {
  serve({ 'GET /api/permits/mine': [{ ...permitLine(permit), fee_summary: { balance_due_cents: 4000, escrow_due_cents: 2500 }, ...change,
    missing_documents: ['Design Plans', 'Site Sketch'] }] });
  render(<MyPermitsPage onNavigate={vi.fn()} />);
  await screen.findByRole('button', { name: 'PRM-2026-0042' });
  expect(screen.queryByText('Missing documents: Design Plans, Site Sketch') !== null).toBe(documents);
  expect(screen.queryByText(/^Amount due/)?.textContent ?? null).toBe(due);
});
