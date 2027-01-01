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
import { ToastProvider } from '../../../core/toast.jsx';
import { FeaturesContext } from '../../../core/features.js';
import { refresh } from '../../../core/loaded.js';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));
vi.mock('../../../core/PdfComplianceButton.jsx', () => ({ default: () => null }));

describe('editing and listing records', () => {
  const admin = { username: 'clerk', role: 'admin', permissions: ['records.manage'] };
  const record = { id: 4, title: 'Paving contract', category: 'Contract', status: 'active', notes: 'Keep me', files: [], renewal_notice_days: 30 };
  let handlers;

  beforeEach(() => {
    handlers = { 'GET /api/records': () => ({ items: [record] }) };
    window.history.replaceState(null, '', '/app/records-repo');
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts = {}) => {
      const handler = handlers[`${opts.method || 'GET'} ${path}`];
      return handler ? handler(opts) : {};
    });
  });

  const calls = (method, path) => mockApi.mock.calls.filter(([p, o]) => p === path && (o?.method || 'GET') === method);

  it.each([['records.manage', 1], ['records.view', 0]])('lists the records requests for %s only with the right to answer them', async (permission, asked) => {
    window.history.replaceState(null, '', '/app/records-repo/foia');
    render(<RecordsPage me={{ username: 'pat', role: 'non_admin_staff', permissions: [permission] }} />, { at: '/app/records-repo/foia' });
    await waitFor(() => expect(calls('GET', '/api/records')).toHaveLength(1));
    await waitFor(() => expect(calls('GET', '/api/records/requests')).toHaveLength(asked));
    expect(screen.queryAllByRole('tab', { name: /FOIA/ })).toHaveLength(asked);
  });

  it('opens the request that an email links to', async () => {
    handlers['GET /api/records/requests'] = () => [{ id: 7, request_number: 'PRR-7', subject: 'Budget', status: 'in_review', assigned_to: 'Lee' }];
    render(<RecordsPage me={admin} />, { at: '/app/records-repo/foia?edit=request-7' });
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

  it('keeps the edits of a record that could not be saved, and asks nothing once they are', async () => {
    handlers['GET /api/records'] = () => ({ items: [record, { ...record, id: 5, title: 'Lease' }] });
    handlers['PATCH /api/records/4'] = () => { throw new Error('The record is locked'); };
    window.confirm = vi.fn(() => false);
    render(<RecordsPage me={admin} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Paving contract' }));
    fireEvent.change(screen.getByLabelText('Notes'), { target: { value: 'Signed' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('The record is locked');
    expect(screen.getByLabelText('Notes')).toHaveValue('Signed');
    handlers['PATCH /api/records/4'] = ({ body }) => ({ ...record, ...JSON.parse(body) });
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    await waitFor(() => expect(calls('PATCH', '/api/records/4')).toHaveLength(2));
    expect(calls('PATCH', '/api/records/4')[1][1].opened).toMatchObject({ notes: 'Keep me', title: 'Paving contract' });
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull());
    fireEvent.click(await screen.findByRole('button', { name: 'Lease' }));
    expect(await screen.findByRole('heading', { name: 'Lease' })).toBeInTheDocument();
    expect(window.confirm).not.toHaveBeenCalled();
  });

  it('opens a linked record that is not in the list, and stays closed after Close', async () => {
    handlers['GET /api/records/50'] = () => ({ ...record, id: 50, title: 'Old lease' });
    render(<RecordsPage me={admin} />, { at: '/app/records-repo/50' });
    expect(await screen.findByRole('heading', { name: 'Old lease' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    await act(async () => { refresh(); });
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

  it('makes a record with everything that was typed', async () => {
    window.history.replaceState(null, '', '/app/records-repo/add');
    handlers['POST /api/records'] = ({ body }) => ({ ...record, ...JSON.parse(body), id: 9 });
    render(<RecordsPage me={admin} />, { at: '/app/records-repo/add' });
    const typed = {
      doc_number: 'RES-14', category: 'Resolution', title: 'Snow routes', counterparty: 'County', effective_date: '2026-01-05',
      expiration_date: '2027-01-05', renewal_notice_days: '45', status: 'pending', tags: 'roads, winter', notes: 'Signed copy at the desk',
    };
    const box = (name) => document.querySelector(`[name="${name}"]`);
    await screen.findByRole('heading', { name: 'New Repository Record' });
    for (const [name, value] of Object.entries(typed)) fireEvent.change(box(name), { target: { value } });
    expect(box('is_public')).not.toBeChecked();
    fireEvent.click(screen.getByLabelText('Publish to public repository endpoint'));
    fireEvent.click(screen.getByLabelText(/Auto-unpublish/));
    fireEvent.click(screen.getByRole('button', { name: 'Save Record' }));
    await waitFor(() => expect(calls('POST', '/api/records')).toHaveLength(1));
    expect(JSON.parse(calls('POST', '/api/records')[0][1].body)).toEqual({ ...typed, renewal_notice_days: 45, is_public: true, auto_unpublish_on_expire: true });
    expect(await screen.findByRole('heading', { name: 'Snow routes' })).toBeInTheDocument();
  });

  it('keeps what was typed when a new record is refused', async () => {
    window.history.replaceState(null, '', '/app/records-repo/add');
    handlers['POST /api/records'] = () => { throw new Error('That number is taken'); };
    render(<RecordsPage me={admin} />, { at: '/app/records-repo/add' });
    fireEvent.change(await screen.findByLabelText(/^Title/), { target: { value: 'Snow routes' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Record' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That number is taken');
    expect(screen.getByLabelText(/^Title/)).toHaveValue('Snow routes');
    expect(screen.getByRole('button', { name: 'Save Record' })).toBeEnabled();
  });

  it('names a file that was refused, and goes on with the others', async () => {
    handlers['POST /api/records/4/files'] = ({ body }) => {
      const { name } = body.get('file');
      if (name === 'locked.csv') throw new Error('It needs a password');
      return { ...record, files: [{ id: 9, title: name, filename: name, size_bytes: 1 }] };
    };
    render(<ToastProvider><RecordsPage me={admin} /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Paving contract' }));
    fireEvent.change(screen.getByLabelText('Upload record files'), { target: { files: [new File(['x'], 'locked.csv'), new File(['x'], 'plan.csv')] } });
    expect(await screen.findByText('Not uploaded: "locked.csv": It needs a password')).toBeInTheDocument();
    expect(screen.getByText('1 file uploaded')).toBeInTheDocument();
    expect(calls('POST', '/api/records/4/files')).toHaveLength(2);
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
    (await screen.findByLabelText('Assigned To')).focus();
    fireEvent.change(screen.getByLabelText('Assigned To'), { target: { value: 'Lee' } });
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(window.confirm).toHaveBeenCalledTimes(1));
    expect(screen.getByLabelText('Assigned To')).toHaveValue('Lee');
  });

  it('saves only what was changed in a request, and keeps the typing when it is refused', async () => {
    const row = { id: 7, request_number: 'PRR-7', status: 'in_review', assigned_to: 'Lee', due_date: '2026-12-15', fee_estimate: '', response_notes: '' };
    handlers['GET /api/records/requests'] = () => [row];
    handlers['PATCH /api/records/requests/7'] = () => { throw new Error('Enter one amount'); };
    render(<RecordsPage me={admin} />, { at: '/app/records-repo/foia?edit=request-7' });
    fireEvent.change(await screen.findByLabelText('Fee Estimate'), { target: { value: 'some' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Details' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter one amount');
    expect(screen.getByLabelText('Fee Estimate')).toHaveValue('some');
    handlers['PATCH /api/records/requests/7'] = ({ body }) => ({ ...row, ...JSON.parse(body) });
    fireEvent.change(screen.getByLabelText('Fee Estimate'), { target: { value: '$25.00' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Details' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    const { body, opened } = calls('PATCH', '/api/records/requests/7')[1][1];
    expect(JSON.parse(body)).toEqual({ fee_estimate: '$25.00' });
    expect(opened).toEqual({ assigned_to: 'Lee', due_date: '2026-12-15', fee_estimate: '', response_notes: '' });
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

  it('links staff to the staff download and the export', async () => {
    const row = { id: 7, request_number: 'PRR-2026-0007', requester_name: 'Alex', status: 'in_review', fulfillment_filename: 'packet.pdf' };
    handlers['GET /api/records/requests'] = () => [row];
    render(<RecordsPage me={admin} />);
    fireEvent.click(screen.getByRole('tab', { name: /FOIA/ }));
    expect(await screen.findByRole('link', { name: /packet\.pdf/ })).toHaveAttribute('href', '/api/records/requests/7/fulfillment-file');
    expect(screen.getByRole('link', { name: 'Export FOIA CSV' })).toHaveAttribute('href', '/api/records/requests/export.csv');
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
      if (path === '/api/records') return { items: [] };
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
        <RecordsPage me={{ role: 'admin', permissions: ['records.manage'] }} />
      </FeaturesContext.Provider>, { at: '/app/records-repo/foia' });
    expect(await screen.findByRole('tab', { name: /Document Repository/ })).toHaveAttribute('aria-selected', 'true');
    expect(screen.queryByRole('tab', { name: /FOIA/ })).not.toBeInTheDocument();
    expect(mockApi.mock.calls.some(([path]) => path.startsWith('/api/records/requests'))).toBe(false);
  });
});
