import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, serveApi } from '../../../test/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import ComplianceProgramsPage from '../ComplianceProgramsPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const bodyOf = (call) => JSON.parse(call[1].body);
const callsTo = (path, method) => apiCalls(mockApi, method, path);
const serve = (routes) => serveApi(mockApi, routes);

beforeEach(() => {
  mockApi.mockReset();
  localStorage.clear();
  sessionStorage.clear();
  serve({});
});

describe('ComplianceProgramsPage', () => {
  it('records a failed compliance inspection with its details', async () => {
    serve({ 'GET /api/permits/compliance-programs': [{ id: 3, property_address: '9 Elm', program_type: 'Rental Housing', unit_count: 1, due_status: 'ok' }] });
    render(<ComplianceProgramsPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Record inspection for 9 Elm' }));
    fireEvent.change(screen.getByLabelText('Result (required)'), { target: { value: 'failed' } });
    fireEvent.change(screen.getByLabelText('Inspection Date (required)'), { target: { value: '2026-12-01' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Result' }));
    const path = '/api/permits/compliance-programs/3/record-inspection';
    expect(await screen.findByRole('alert')).toHaveTextContent('Write in the notes what must be corrected.');
    expect(callsTo(path, 'POST')).toHaveLength(0);
    fireEvent.change(screen.getByLabelText(/^Notes \(required/), { target: { value: 'No smoke alarm' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Result' }));
    await waitFor(() => expect(callsTo(path, 'POST')).toHaveLength(1));
    expect(bodyOf(callsTo(path, 'POST')[0])).toEqual({ result: 'failed', inspected_date: '2026-12-01', inspector: '', notes: 'No smoke alarm' });
  });

  const failed = { id: 3, property_address: '9 Elm', program_type: 'Rental Housing', unit_count: 1, due_status: 'non_compliant', status: 'non_compliant', last_result: 'failed', certificate_number: 'CMP-1' };
  const LIST = 'GET /api/permits/compliance-programs';
  const CERT = '/api/permits/compliance-programs/3/certificate';

  it.each([[true, 'The local agent was emailed the corrections'], [false, 'Nobody was emailed: tell the owner yourself']])('says whether the agent was told: %s', async (emailed, words) => {
    serve({ [LIST]: [failed], 'POST /api/permits/compliance-programs/3/record-inspection': { ...failed, agent_emailed: emailed } });
    render(<ToastProvider><ComplianceProgramsPage /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Record inspection for 9 Elm' }));
    fireEvent.change(screen.getByLabelText('Result (required)'), { target: { value: 'failed' } });
    fireEvent.change(screen.getByLabelText(/^Notes \(required/), { target: { value: 'No smoke alarm' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Result' }));
    await waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent(words));
  });

  it('asks before it emails reminders', async () => {
    const path = '/api/permits/compliance-programs/send-reminders';
    serve({ [LIST]: [failed], 'GET /api/permits/compliance-programs/reminders-due': { to_email: 1, without_email: 0 }, [`POST ${path}`]: { sent_count: 1, skipped_count: 0 } });
    render(<ToastProvider><ComplianceProgramsPage /></ToastProvider>);
    await screen.findByRole('button', { name: 'Record inspection for 9 Elm' });
    fireEvent.click(screen.getByRole('button', { name: /Send 30-Day Reminders/ }));
    expect(await screen.findByRole('dialog')).toHaveTextContent('This sends 1 reminder email at once.');
    expect(callsTo(path, 'POST')).toHaveLength(0);
    fireEvent.click(screen.getByRole('button', { name: 'Send Reminders' }));
    await waitFor(() => expect(callsTo(path, 'POST')).toHaveLength(1));
  });

  it('lets an administrator issue a certificate with a reason', async () => {
    serve({ [LIST]: [failed], [`POST ${CERT}`]: failed });
    render(<ComplianceProgramsPage me={{ role: 'admin' }} />);
    fireEvent.click(await screen.findByRole('button', { name: 'More actions for compliance program for 9 Elm' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: /certificate anyway/i }));
    fireEvent.change(await screen.findByLabelText('Reason for issuing it'), { target: { value: ' Agreed ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Issue Certificate' }));
    await waitFor(() => expect(callsTo(CERT, 'POST')).toHaveLength(1));
    expect(bodyOf(callsTo(CERT, 'POST')[0])).toEqual({ reason: 'Agreed' });
  });

  it('shows other staff no certificate until the property passes', async () => {
    serve({ [LIST]: [failed, { ...failed, id: 4, property_address: '10 Elm', status: 'active', last_result: 'passed', certificate_number: 'CMP-2' }] });
    render(<ComplianceProgramsPage me={{ role: 'staff' }} />);
    expect(await screen.findByRole('link', { name: /CMP-2/ })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /CMP-1/ })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'More actions for compliance program for 9 Elm' }));
    expect(await screen.findByRole('menuitem', { name: /Delete/ })).toBeInTheDocument();
    expect(screen.queryByText('Issue Certificate Anyway')).not.toBeInTheDocument();
  });

  it('says that an address of only spaces will not do', async () => {
    render(<ComplianceProgramsPage />);
    fireEvent.click(screen.getByRole('tab', { name: '+ Register Property' }));
    const address = screen.getByLabelText('Property Address (required)');
    fireEvent.change(address, { target: { value: '   ' } });
    fireEvent.submit(address.closest('form'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter the property address');
    expect(address).toHaveAttribute('aria-invalid', 'true');
    expect(callsTo('/api/permits/compliance-programs', 'POST')).toHaveLength(0);
  });
});
