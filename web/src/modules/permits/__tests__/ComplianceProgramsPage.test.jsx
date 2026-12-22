import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, serveApi } from '../../../test/api.js';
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
    fireEvent.change(screen.getByLabelText(/^Notes \(replaces/), { target: { value: 'No smoke alarm' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Result' }));
    const path = '/api/permits/compliance-programs/3/record-inspection';
    await waitFor(() => expect(callsTo(path, 'POST')).toHaveLength(1));
    expect(bodyOf(callsTo(path, 'POST')[0])).toEqual({ result: 'failed', inspected_date: '2026-12-01', inspector: '', notes: 'No smoke alarm' });
  });
});
