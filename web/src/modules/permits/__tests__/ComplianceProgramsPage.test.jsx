import React from 'react';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, serveApi } from '../../../test/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import ComplianceProgramsPage from '../ComplianceProgramsPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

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

  const failed = { id: 3, property_address: '9 Elm', program_type: 'Rental Housing', unit_count: 1, due_status: 'non_compliant', status: 'non_compliant', last_result: 'failed', certificate_state: 'needs_reason', certificate_number: 'CMP-1' };
  const LIST = 'GET /api/permits/compliance-programs';
  const CERT = '/api/permits/compliance-programs/3/certificate';

  it('says whether the agent was emailed, as the server puts it', async () => {
    serve({ [LIST]: [failed], 'POST /api/permits/compliance-programs/3/record-inspection': { ...failed, told: 'ann@example.com was emailed.' } });
    render(<ToastProvider><ComplianceProgramsPage /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Record inspection for 9 Elm' }));
    fireEvent.change(screen.getByLabelText('Result (required)'), { target: { value: 'failed' } });
    fireEvent.change(screen.getByLabelText(/^Notes \(required/), { target: { value: 'No smoke alarm' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Result' }));
    await waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent('Inspection recorded as failed. ann@example.com was emailed.'));
  });

  it('sends reminders, and leaves the question to the server', async () => {
    const path = '/api/permits/compliance-programs/send-reminders';
    serve({ [LIST]: [failed], [`POST ${path}`]: { sent_count: 1, skipped_count: 0 } });
    render(<ToastProvider><ComplianceProgramsPage /></ToastProvider>);
    await screen.findByRole('button', { name: 'Record inspection for 9 Elm' });
    fireEvent.click(screen.getByRole('button', { name: /Send 30-Day Reminders/ }));
    await waitFor(() => expect(callsTo(path, 'POST')).toHaveLength(1));
  });

  it('lets an administrator ask for a certificate without a pass, and the server asks why', async () => {
    serve({ [LIST]: [failed], [`POST ${CERT}`]: failed });
    render(<ComplianceProgramsPage me={{ permissions: ['*'] }} />);
    fireEvent.click(await screen.findByRole('button', { name: 'More actions for compliance program for 9 Elm' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: /certificate anyway/i }));
    await waitFor(() => expect(callsTo(CERT, 'POST')).toHaveLength(1));
  });

  it('shows other staff no certificate until the property passes', async () => {
    serve({ [LIST]: [failed, { ...failed, id: 4, property_address: '10 Elm', status: 'active', last_result: 'passed', certificate_state: 'passed', certificate_number: 'CMP-2' }] });
    render(<ComplianceProgramsPage me={{ permissions: ['permits.manage'] }} />);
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

  const PATH = '/api/permits/compliance-programs';
  const elm = {
    ...failed, parcel_id: '', owner_name: 'Ann Roe', local_agent_name: '', local_agent_phone: '', local_agent_email: '', cycle_months: 12,
    last_inspected_date: '', next_inspection_date: '', inspector: '', notes: '',
  };
  const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

  it('adds a property, with at least one unit and a year between inspections', async () => {
    serve({ [LIST]: [], [`POST ${PATH}`]: elm });
    render(<ToastProvider><ComplianceProgramsPage /></ToastProvider>);
    fireEvent.click(screen.getByRole('tab', { name: '+ Register Property' }));
    type('Property Address (required)', ' 9 Elm ');
    type('Units', '');
    type(/^Cycle/, '');
    fireEvent.submit(screen.getByLabelText('Units').closest('form'));
    await waitFor(() => expect(callsTo(PATH, 'POST')).toHaveLength(1));
    expect(bodyOf(callsTo(PATH, 'POST')[0])).toMatchObject({ property_address: '9 Elm', unit_count: 1, cycle_months: 12 });
    expect(await screen.findByText('Compliance program added')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /Registered Directory/ })).toHaveAttribute('aria-selected', 'true');
  });

  it('keeps what was typed when a result or a property is refused', async () => {
    serve({
      [LIST]: [failed],
      'POST /api/permits/compliance-programs': new Error('This property is already listed'),
      'POST /api/permits/compliance-programs/3/record-inspection': new Error('That day has not come yet'),
    });
    render(<ComplianceProgramsPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Record inspection for 9 Elm' }));
    fireEvent.change(screen.getByLabelText(/^Result/), { target: { value: 'passed' } });
    fireEvent.change(screen.getByLabelText(/^Notes/), { target: { value: 'Smoke alarm' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Result' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That day has not come yet');
    expect(screen.getByLabelText(/^Notes/)).toHaveValue('Smoke alarm');
    cleanup();

    render(<ComplianceProgramsPage />);
    fireEvent.click(screen.getByRole('tab', { name: '+ Register Property' }));
    const address = screen.getByLabelText(/^Property Address/);
    fireEvent.change(address, { target: { value: '11 Elm' } });
    fireEvent.submit(address.closest('form'));
    expect(await screen.findByRole('alert')).toHaveTextContent('This property is already listed');
    expect(address).toHaveValue('11 Elm');
  });

  it('sends only what was changed, and starts the next one empty', async () => {
    serve({ [LIST]: [elm], [`PATCH ${PATH}/3`]: elm });
    render(<ToastProvider><ComplianceProgramsPage /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'More actions for compliance program for 9 Elm' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: /Edit/ }));
    type('Units', '4');
    fireEvent.submit(screen.getByLabelText('Units').closest('form'));
    await waitFor(() => expect(callsTo(`${PATH}/3`, 'PATCH')).toHaveLength(1));
    expect(bodyOf(callsTo(`${PATH}/3`, 'PATCH')[0])).toEqual({ unit_count: 4 });
    expect(await screen.findByText('Compliance program updated')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: '+ Register Property' }));
    expect(screen.getByLabelText('Property Address (required)')).toHaveValue('');
  });

  it('says that it is loading, then what went wrong, and loads again', async () => {
    serve({ [LIST]: () => { throw new Error('No answer.'); } });
    render(<ComplianceProgramsPage />);
    expect(screen.getByText('Loading…')).toBeInTheDocument();
    expect(await screen.findByText('No answer.')).toBeInTheDocument();
    serve({ [LIST]: [elm] });
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('9 Elm')).toBeInTheDocument();
  });
});
