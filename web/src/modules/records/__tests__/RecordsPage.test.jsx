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
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import RecordsPage from '../RecordsPage.jsx';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import { FeaturesContext } from '../../../core/features.js';

const mockApi = vi.fn();
const mockDownload = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));
vi.mock('../../../core/csv.js', () => ({ downloadCsv: (...args) => mockDownload(...args) }));
vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));
vi.mock('../../../core/PdfComplianceButton.jsx', () => ({ default: () => null }));

describe('editing and listing records', () => {
  const admin = { username: 'clerk', role: 'admin', permissions: ['records.manage'] };
  const record = { id: 4, title: 'Paving contract', category: 'Contract', status: 'active', notes: 'Keep me', files: [], renewal_notice_days: 30 };
  let handlers;

  beforeEach(() => {
    handlers = { 'GET /api/records': () => ({ items: [record] }) };
    window.history.replaceState(null, '', '/app/records-repo');
    mockDownload.mockReset();
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts = {}) => {
      const handler = handlers[`${opts.method || 'GET'} ${path}`];
      return handler ? handler(opts) : {};
    });
  });

  const calls = (method, path) => mockApi.mock.calls.filter(([p, o]) => p === path && (o?.method || 'GET') === method);

  it.each([['records.manage', 1], ['records.view', 0]])('lists the records requests for %s only with the right to answer them', async (permission, asked) => {
    window.history.replaceState(null, '', '/app/records-repo/foia');
    render(<RecordsPage me={{ username: 'pat', role: 'non_admin_staff', permissions: [permission] }} initialTab="foia" />);
    await waitFor(() => expect(calls('GET', '/api/records')).toHaveLength(1));
    await waitFor(() => expect(calls('GET', '/api/records/requests')).toHaveLength(asked));
    expect(screen.queryAllByRole('tab', { name: /FOIA/ })).toHaveLength(asked);
  });

  it('opens the request that an email links to', async () => {
    window.history.replaceState(null, '', '/app/records-repo/foia?edit=request-7');
    handlers['GET /api/records/requests'] = () => [{ id: 7, request_number: 'PRR-7', subject: 'Budget', status: 'received', assigned_to: 'Lee' }];
    render(<RecordsPage me={admin} initialTab="foia" />);
    const dialog = await screen.findByRole('dialog', { name: /PRR-7/ });
    expect(within(dialog).getByDisplayValue('Lee')).toBeInTheDocument();
  });

  it.each([[true, 'Hidden: expired'], [false, 'Public']])('marks a public record that has expired as hidden only when it is (%s)', async (hidden, badge) => {
    handlers['GET /api/records'] = () => ({ items: [{ ...record, is_public: true, hidden_as_expired: hidden }] });
    render(<RecordsPage me={admin} />);
    expect(await screen.findByText(badge)).toBeInTheDocument();
  });

  const options = (name) => within(screen.getByRole('combobox', { name })).getAllByRole('option').map((o) => o.textContent);

  it('filters by every category the records have, and keeps the one of an imported record', async () => {
    const imported = { ...record, category: 'Public Notice' };
    handlers['GET /api/records'] = () => ({ items: [imported], categories: ['Contract', 'Newsletter', 'Public Notice'] });
    render(<RecordsPage me={admin} />);
    await waitFor(() => expect(options('Filter records by category')).toEqual(
      ['All Categories', 'Contract', 'Resolution', 'Ordinance', 'Agreement', 'Easement', 'Policy', 'Other', 'Newsletter', 'Public Notice'],
    ));
    fireEvent.click(await screen.findByText('Paving contract'));
    await waitFor(() => expect(document.querySelector('select[name="category"]')).toHaveValue('Public Notice'));
  });

  it('shows the category of an open record even if the list of them lacks it', async () => {
    handlers['GET /api/records'] = () => ({ items: [{ ...record, category: 'Planning' }] });
    render(<RecordsPage me={admin} />);
    fireEvent.click(await screen.findByText('Paving contract'));
    await waitFor(() => expect(document.querySelector('select[name="category"]')).toHaveValue('Planning'));
  });

  const PUBLISH = 'Publish to public repository endpoint';
  const answer = async (name) => fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name }));

  it('warns before a new record with no file is published', async () => {
    handlers['POST /api/records'] = () => ({ ...record, id: 9, title: 'Budget' });
    render(<><ConfirmDialogHost /><RecordsPage me={admin} initialTab="add" /></>);
    fireEvent.change(screen.getByLabelText(/^Title/), { target: { value: 'Budget' } });
    fireEvent.click(screen.getByLabelText(PUBLISH));
    fireEvent.click(screen.getByRole('button', { name: 'Save Record' }));
    expect(await screen.findByRole('dialog')).toHaveTextContent('This record has no file attached.');
    await answer('Cancel');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(calls('POST', '/api/records')).toHaveLength(0);
    fireEvent.click(screen.getByRole('button', { name: 'Save Record' }));
    await answer('Publish without a file');
    await waitFor(() => expect(calls('POST', '/api/records')).toHaveLength(1));
  });

  it.each([[[], 1], [[{ id: 1, filename: 'a.pdf', title: 'a', size_bytes: 1, created_at: '2026-01-01' }], 0]])(
    'warns before a saved record is published only while it has no file', async (files, asked) => {
      handlers['GET /api/records'] = () => ({ items: [{ ...record, files }] });
      handlers['PATCH /api/records/4'] = ({ body }) => ({ ...record, files, ...JSON.parse(body) });
      render(<><ConfirmDialogHost /><RecordsPage me={admin} /></>);
      fireEvent.click(await screen.findByRole('button', { name: 'Paving contract' }));
      fireEvent.click(screen.getByRole('checkbox', { name: /Publicly visible/ }));
      fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
      if (asked) await answer('Publish without a file');
      await waitFor(() => expect(calls('PATCH', '/api/records/4')).toHaveLength(1));
      expect(screen.queryByRole('dialog')).toBeNull();
    },
  );

  it('sends only the edited field, so notes are left alone', async () => {
    handlers['PATCH /api/records/4'] = ({ body }) => ({ ...record, ...JSON.parse(body) });
    render(<RecordsPage me={admin} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Paving contract' }));
    expect(screen.getByLabelText('Notes')).toHaveValue('Keep me');
    fireEvent.change(screen.getByLabelText('Tags'), { target: { value: 'roads' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    await waitFor(() => expect(calls('PATCH', '/api/records/4')).toHaveLength(1));
    expect(JSON.parse(calls('PATCH', '/api/records/4')[0][1].body)).toEqual({ tags: 'roads' });
  });

  it('opens a linked record that is not in the list, and stays closed after Close', async () => {
    window.history.replaceState(null, '', '/app/records-repo/50');
    handlers['GET /api/records/50'] = () => ({ ...record, id: 50, title: 'Old lease' });
    const { rerender } = render(<RecordsPage me={admin} initialId={50} />);
    expect(await screen.findByRole('heading', { name: 'Old lease' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    rerender(<RecordsPage me={admin} initialId={null} />);
    await act(async () => { window.dispatchEvent(new Event('dockethall:ai-action')); });
    expect(screen.queryByRole('heading', { name: 'Old lease' })).not.toBeInTheDocument();
    expect(window.location.pathname).toBe('/app/records-repo');
  });

  it('asks before another record replaces an edited one, and keeps the edit when told to stay', async () => {
    handlers['GET /api/records'] = () => ({ items: [record, { ...record, id: 5, title: 'Lease' }] });
    window.confirm = vi.fn(() => false);
    render(<RecordsPage me={admin} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Paving contract' }));
    fireEvent.change(screen.getByLabelText('Notes'), { target: { value: 'Half-typed' } });
    fireEvent.click(screen.getByRole('button', { name: 'Lease' }));
    await waitFor(() => expect(window.confirm).toHaveBeenCalledTimes(1));
    expect(screen.getByLabelText('Notes')).toHaveValue('Half-typed');
    window.confirm.mockReturnValue(true);
    fireEvent.click(screen.getByRole('button', { name: 'Lease' }));
    expect(await screen.findByRole('heading', { name: 'Lease' })).toBeInTheDocument();
    expect(screen.getByLabelText('Notes')).toHaveValue('Keep me');
  });

  it('asks before an edited FOIA dialog closes', async () => {
    handlers['GET /api/records/requests'] = () => [{ id: 7, request_number: 'PRR-2026-0007', requester_name: 'Alex', status: 'in_review' }];
    window.confirm = vi.fn(() => false);
    render(<RecordsPage me={admin} />);
    fireEvent.click(screen.getByRole('tab', { name: /FOIA/ }));
    const open = async () => fireEvent.click(await screen.findByRole('button', { name: 'Edit FOIA request PRR-2026-0007' }));
    await open();
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }));
    expect(window.confirm).not.toHaveBeenCalled();
    await open();
    fireEvent.change(await screen.findByLabelText('Assigned To'), { target: { value: 'Lee' } });
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(window.confirm).toHaveBeenCalledTimes(1));
    expect(screen.getByLabelText('Assigned To')).toHaveValue('Lee');
  });

  it('says when the list is cut off and loads the next page', async () => {
    const page = Array.from({ length: 200 }, (_, i) => ({ ...record, id: i + 1, title: `Record ${i + 1}` }));
    handlers['GET /api/records'] = () => ({ items: page });
    handlers['GET /api/records?offset=200'] = () => ({ items: [{ ...record, id: 201, title: 'Record 201' }] });
    render(<RecordsPage me={admin} />);
    fireEvent.change(await screen.findByLabelText('Rows per page'), { target: { value: '100' } });
    expect(screen.getByText('Showing 1–100 of 200+')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Next/ }));
    fireEvent.click(screen.getByRole('button', { name: /Next/ }));
    expect(await screen.findByRole('tab', { name: 'Document Repository (201)' })).toBeInTheDocument();
    expect(await screen.findByText('Showing 201–201 of 201')).toBeInTheDocument();
  });

  it('lets an administrator override the PDF policy with a reason', async () => {
    const { ApiError } = await vi.importActual('../../../core/api.js');
    handlers['POST /api/records/4/files'] = ({ body }) => {
      if (!body.get('override_reason')) throw new ApiError('Strict PDF accessibility policy blocks publishing', 422);
      return record;
    };
    render(<RecordsPage me={admin} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Paving contract' }));
    fireEvent.change(screen.getByLabelText('Upload record files'), { target: { files: [new File(['x'], 'scan.pdf')] } });
    fireEvent.change(await screen.findByLabelText(/Reason for publishing/i), { target: { value: 'Signed original' } });
    fireEvent.click(screen.getByRole('button', { name: 'Publish anyway' }));
    await waitFor(() => expect(calls('POST', '/api/records/4/files')).toHaveLength(2));
    expect(calls('POST', '/api/records/4/files')[1][1].body.get('override_reason')).toBe('Signed original');
  });

  it('exports every request and links staff to the staff download', async () => {
    const row = { id: 7, request_number: 'PRR-2026-0007', requester_name: '=cmd', status: 'in_review', fulfillment_filename: 'packet.pdf' };
    handlers['GET /api/records/requests'] = () => [row];
    const full = Array.from({ length: 500 }, (_, i) => ({ ...row, id: i }));
    handlers['GET /api/records/requests?limit=500&offset=0'] = () => full;
    handlers['GET /api/records/requests?limit=500&offset=500'] = () => [{ ...row, id: 500 }];
    render(<RecordsPage me={admin} />);
    fireEvent.click(screen.getByRole('tab', { name: /FOIA/ }));
    expect(await screen.findByRole('link', { name: /packet\.pdf/ })).toHaveAttribute('href', '/api/records/requests/7/fulfillment-file');
    fireEvent.click(screen.getByRole('button', { name: 'Export FOIA CSV' }));
    await waitFor(() => expect(mockDownload).toHaveBeenCalled());
    expect(mockDownload.mock.calls[0][1]).toHaveLength(502);
  });

  it('reports a failed FOIA load', async () => {
    handlers['GET /api/records/requests'] = () => { throw new Error('Service unavailable'); };
    render(<RecordsPage me={admin} />);
    fireEvent.click(screen.getByRole('tab', { name: /FOIA/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Service unavailable');
    expect(screen.queryByText(/No FOIA/)).not.toBeInTheDocument();
  });
});

describe('FOIA requests', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  it('loads FOIA requests, updates status to in_review, and fulfills request', async () => {
    const foiaRow = {
      id: 7,
      request_number: 'PRR-2026-0007',
      requester_name: 'Alex Reporter',
      requester_email: 'alex@news.example',
      subject: '2026 Paving Bids',
      department: 'Public Works',
      status: 'submitted',
      due_date: '2026-12-15',
      fee_estimate: '',
      response_notes: '',
      fulfillment_filename: '',
      assigned_to: '',
    };

    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/records') return { items: [], expiring_soon_count: 0 };
      if (path === '/api/records/requests') return [foiaRow];
      if (path === '/api/records/requests/7' && opts?.method === 'PATCH') {
        const body = JSON.parse(opts.body);
        return { ...foiaRow, ...body };
      }
      return {};
    });

    render(<RecordsPage me={{ username: 'clerk', role: 'admin', permissions: ['records.manage'] }} />);

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: /FOIA \/ Data Requests/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('tab', { name: /FOIA \/ Data Requests/i }));

    await waitFor(() => {
      expect(screen.getByText('PRR-2026-0007')).toBeInTheDocument();
      expect(screen.getByText('2026 Paving Bids')).toBeInTheDocument();
    });

    const statusSelect = screen.getByDisplayValue('Submitted');
    fireEvent.change(statusSelect, { target: { value: 'fulfilled' } });

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/records/requests/7',
        expect.objectContaining({
          method: 'PATCH',
          body: JSON.stringify({ status: 'fulfilled' }),
        }),
      );
    });
  });
});

describe('switched-off FOIA requests', () => {
  beforeEach(() => {
    window.history.replaceState(null, '', '/app/records-repo');
    mockApi.mockReset();
    mockApi.mockImplementation(async () => ({ items: [] }));
  });

  it('has no FOIA tab and asks for no requests', async () => {
    render(
      <FeaturesContext.Provider value={{ records: { foia_requests: false } }}>
        <RecordsPage me={{ role: 'admin', permissions: ['records.manage'] }} initialTab="foia" />
      </FeaturesContext.Provider>,
    );
    expect(await screen.findByRole('tab', { name: /Document Repository/ })).toHaveAttribute('aria-selected', 'true');
    expect(screen.queryByRole('tab', { name: /FOIA/ })).not.toBeInTheDocument();
    expect(mockApi.mock.calls.some(([path]) => path.startsWith('/api/records/requests'))).toBe(false);
  });
});
