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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FoiaRequestsTab from '../FoiaRequestsTab.jsx';
import { useRecordLists } from '../useRecordLists.js';
import { rowAction } from '../../../test/rowMenu.js';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const REQUEST = {
  id: 3, request_number: 'PRR-3', requester_name: 'Pat', requester_email: 'pat@example.com',
  subject: 'Road contracts', status: 'submitted', assigned_to: '', due_date: '',
};

let rows; // what the server has

function Tab({ canManage = true, showToast = vi.fn(), setEditingFoia = vi.fn() }) {
  const { foiaList } = useRecordLists('foia');
  return <FoiaRequestsTab list={foiaList} canManage={canManage} showToast={showToast} setEditingFoia={setEditingFoia} />;
}

async function show(props) {
  render(<Tab {...props} />);
  await screen.findByText('PRR-3');
}

/** The server's answer to a change. */
function answers(answer) {
  mockApi.mockImplementation(async (path, opts) => {
    if (opts?.method) return answer;
    return path === '/api/records/requests' ? rows : { items: [], categories: [], expiring_count: 0 };
  });
}

beforeEach(() => {
  rows = [REQUEST];
  mockApi.mockReset();
  answers({});
});
afterEach(() => vi.restoreAllMocks());

describe('FoiaRequestsTab', () => {
  it('lets someone without permission read but not change requests', async () => {
    await show({ canManage: false });
    expect(screen.getByRole('combobox', { name: 'Status for FOIA request PRR-3' })).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'Edit FOIA request PRR-3' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Delete FOIA request PRR-3' })).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/^Upload Packet for /)).not.toBeInTheDocument();
  });

  it('saves a status as soon as it is chosen', async () => {
    answers({ ...REQUEST, status: 'fulfilled' });
    const showToast = vi.fn();
    await show({ showToast });
    const status = screen.getByRole('combobox', { name: 'Status for FOIA request PRR-3' });
    fireEvent.change(status, { target: { value: 'fulfilled' } });
    await waitFor(() => expect(showToast).toHaveBeenCalledWith('FOIA request updated', 'ok'));
    expect(mockApi).toHaveBeenCalledWith('/api/records/requests/3', { method: 'PATCH', body: '{"status":"fulfilled"}' });
    expect(status).toHaveValue('fulfilled');
  });

  it('says whether the requester was emailed about a new status', async () => {
    answers({ ...REQUEST, status: 'denied', told: 'lee@example.com was emailed.' });
    const showToast = vi.fn();
    await show({ showToast });
    const status = screen.getByRole('combobox', { name: 'Status for FOIA request PRR-3' });
    fireEvent.change(status, { target: { value: 'denied' } });
    await waitFor(() => expect(status).toHaveValue('denied'));
    expect(showToast).toHaveBeenCalledWith('FOIA request updated. lee@example.com was emailed.', 'ok');
  });

  it('uploads a fulfillment packet and links to it', async () => {
    answers({ ...REQUEST, fulfillment_filename: 'packet.pdf' });
    await show();
    const file = new File(['%PDF-1.7'], 'packet.pdf', { type: 'application/pdf' });
    fireEvent.change(screen.getByLabelText(/^Upload Packet for /), { target: { files: [file] } });
    expect(await screen.findByRole('link', { name: /^packet\.pdf\s*\(opens in new tab\)$/ }))
      .toHaveAttribute('href', '/api/records/requests/3/fulfillment-file');
    const [path, opts] = mockApi.mock.calls.find(([url]) => url.endsWith('/fulfillment-file'));
    expect(path).toBe('/api/records/requests/3/fulfillment-file');
    expect(opts.body.get('file').name).toBe('packet.pdf');
  });

  it('takes a deleted request out of the list', async () => {
    answers({});
    await show();
    rows = [];
    fireEvent.click(rowAction('Delete FOIA request PRR-3'));
    expect(await screen.findByText('No FOIA / public data requests submitted yet.')).toBeInTheDocument();
    expect(mockApi).toHaveBeenCalledWith('/api/records/requests/3', { method: 'DELETE' });
  });

  it('exports from the server, which has every request and logs the download', async () => {
    await show();
    expect(screen.getByRole('link', { name: 'Export FOIA CSV' })).toHaveAttribute('href', '/api/records/requests/export.csv');
  });
});
