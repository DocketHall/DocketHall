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

import React, { useState } from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FoiaRequestsTab from '../FoiaRequestsTab.jsx';
import { api } from '../../../core/api.js';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import { downloadCsv } from '../../../core/csv.js';
import { rowAction } from '../../../test/rowMenu.js';

vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: vi.fn() }));
vi.mock('../../../core/csv.js', async (importOriginal) => ({ ...(await importOriginal()), downloadCsv: vi.fn() }));

const REQUEST = {
  id: 3, request_number: 'PRR-3', requester_name: 'Pat', requester_email: 'pat@example.com',
  subject: 'Road contracts', status: 'submitted', assigned_to: '', due_date: '',
};

function Tab({ canManage = true, initial = [REQUEST], showToast = vi.fn(), setEditingFoia = vi.fn() }) {
  const [items, setItems] = useState(initial);
  const list = { items, setItems, hasMore: false, loading: false, error: '', reload: vi.fn(), loadMore: vi.fn() };
  return <FoiaRequestsTab list={list} canManage={canManage} showToast={showToast} setEditingFoia={setEditingFoia} />;
}

beforeEach(() => {
  vi.mocked(api).mockReset();
  vi.mocked(downloadCsv).mockReset();
});
afterEach(() => vi.restoreAllMocks());

describe('FoiaRequestsTab', () => {
  it('lets someone without permission read but not change requests', () => {
    render(<Tab canManage={false} />);
    expect(screen.getByRole('combobox', { name: 'Status for FOIA request PRR-3' })).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'Edit FOIA request PRR-3' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Delete FOIA request PRR-3' })).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/^Upload Packet for /)).not.toBeInTheDocument();
  });

  it('saves a status as soon as it is chosen', async () => {
    vi.mocked(api).mockResolvedValue({ ...REQUEST, status: 'fulfilled' });
    const showToast = vi.fn();
    render(<Tab showToast={showToast} />);
    const status = screen.getByRole('combobox', { name: 'Status for FOIA request PRR-3' });
    fireEvent.change(status, { target: { value: 'fulfilled' } });
    await waitFor(() => expect(showToast).toHaveBeenCalledWith('FOIA request updated', 'ok'));
    expect(api).toHaveBeenCalledWith('/api/records/requests/3', { method: 'PATCH', body: '{"status":"fulfilled"}' });
    expect(status).toHaveValue('fulfilled');
  });

  it('asks before a request is denied with no reason written', async () => {
    vi.mocked(api).mockResolvedValue({ ...REQUEST, status: 'denied' });
    render(<><Tab /><ConfirmDialogHost /></>);
    const status = screen.getByRole('combobox', { name: 'Status for FOIA request PRR-3' });
    fireEvent.change(status, { target: { value: 'denied' } });
    fireEvent.click(await screen.findByRole('button', { name: 'Go Back' }));
    expect(status).toHaveValue('submitted');
    expect(api).not.toHaveBeenCalled();
    fireEvent.change(status, { target: { value: 'denied' } });
    fireEvent.click(await screen.findByRole('button', { name: 'Deny Without a Reason' }));
    await waitFor(() => expect(status).toHaveValue('denied'));
  });

  it('denies at once when the reason is written', async () => {
    vi.mocked(api).mockResolvedValue({ ...REQUEST, status: 'denied' });
    render(<Tab initial={[{ ...REQUEST, response_notes: 'Not a city record.' }]} />);
    fireEvent.change(screen.getByRole('combobox', { name: 'Status for FOIA request PRR-3' }), { target: { value: 'denied' } });
    await waitFor(() => expect(api).toHaveBeenCalled());
  });

  it('uploads a fulfillment packet and links to it', async () => {
    vi.mocked(api).mockImplementation(async (url) => (url.endsWith('/check')
      ? { refused: '', problems: [] }
      : { ...REQUEST, fulfillment_filename: 'packet.pdf' }));
    render(<Tab />);
    const file = new File(['%PDF-1.7'], 'packet.pdf', { type: 'application/pdf' });
    fireEvent.change(screen.getByLabelText(/^Upload Packet for /), { target: { files: [file] } });
    expect(await screen.findByRole('link', { name: /^packet\.pdf\s*\(opens in new tab\)$/ }))
      .toHaveAttribute('href', '/api/records/requests/3/fulfillment-file');
    const [path, opts] = vi.mocked(api).mock.calls.find(([url]) => url.endsWith('/fulfillment-file'));
    expect(path).toBe('/api/records/requests/3/fulfillment-file');
    expect(opts.body.get('file').name).toBe('packet.pdf');
  });

  it('shows what is wrong with a response file before it is sent', async () => {
    vi.mocked(api).mockImplementation(async (url) => (url.endsWith('/check')
      ? { refused: '', problems: ['It has no tags.'] }
      : { ...REQUEST, fulfillment_filename: 'packet.pdf' }));
    render(<><Tab /><ConfirmDialogHost /></>);
    const file = new File(['%PDF-1.7'], 'packet.pdf', { type: 'application/pdf' });
    const choose = () => fireEvent.change(screen.getByLabelText(/^Upload Packet for /), { target: { files: [file] } });
    const sent = () => vi.mocked(api).mock.calls.filter(([url]) => url.endsWith('/fulfillment-file')).length;

    choose();
    expect(await screen.findByText('packet.pdf: It has no tags.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Go Back' }));
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Go Back' })).not.toBeInTheDocument());
    expect(sent()).toBe(0);

    choose();
    fireEvent.click(await screen.findByRole('button', { name: 'Send Anyway' }));
    await waitFor(() => expect(sent()).toBe(1));
  });

  it('says why a file will be refused, and does not offer to send it', async () => {
    vi.mocked(api).mockResolvedValue({ refused: 'This PDF is damaged and cannot be opened.', problems: [] });
    const showToast = vi.fn();
    render(<><Tab showToast={showToast} /><ConfirmDialogHost /></>);
    const file = new File(['%PDF-1.7'], 'packet.pdf', { type: 'application/pdf' });
    fireEvent.change(screen.getByLabelText(/^Upload Packet for /), { target: { files: [file] } });
    await waitFor(() => expect(showToast).toHaveBeenCalledWith('packet.pdf was not sent. This PDF is damaged and cannot be opened.', 'error'));
    expect(screen.queryByRole('button', { name: 'Send Anyway' })).toBeNull();
    expect(vi.mocked(api)).toHaveBeenCalledTimes(1);
  });

  it('lets staff send a file that could not be checked', async () => {
    vi.mocked(api).mockImplementation(async (url) => {
      if (url.endsWith('/check')) throw new Error('The checker is busy.');
      return { ...REQUEST, fulfillment_filename: 'packet.pdf' };
    });
    render(<><Tab /><ConfirmDialogHost /></>);
    fireEvent.change(screen.getByLabelText(/^Upload Packet for /), { target: { files: [new File(['%PDF-1.7'], 'packet.pdf')] } });
    expect(await screen.findByText('packet.pdf: It could not be checked. The checker is busy.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Send Anyway' }));
    expect(await screen.findByRole('link', { name: /^packet\.pdf/ })).toBeInTheDocument();
  });

  it('deletes only after the question is answered yes', async () => {
    vi.mocked(api).mockResolvedValue({});
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
    render(<Tab />);
    fireEvent.click(rowAction('Delete FOIA request PRR-3'));
    await waitFor(() => expect(confirm).toHaveBeenCalledTimes(1));
    expect(api).not.toHaveBeenCalled();
    confirm.mockReturnValue(true);
    fireEvent.click(rowAction('Delete FOIA request PRR-3'));
    expect(await screen.findByText('No FOIA / public data requests submitted yet.')).toBeInTheDocument();
    expect(api).toHaveBeenCalledWith('/api/records/requests/3', { method: 'DELETE' });
  });

  it('exports every request the server has, not only those on screen', async () => {
    vi.mocked(api).mockResolvedValue([REQUEST, { ...REQUEST, id: 4, request_number: 'PRR-4' }]);
    render(<Tab />);
    fireEvent.click(screen.getByRole('button', { name: 'Export FOIA CSV' }));
    await waitFor(() => expect(downloadCsv).toHaveBeenCalledTimes(1));
    const [filename, rows] = vi.mocked(downloadCsv).mock.calls[0];
    expect(filename).toBe('foia-requests.csv');
    expect(rows.map((row) => row[0])).toEqual(['Request #', 'PRR-3', 'PRR-4']);
  });

  it('says when an export fails', async () => {
    vi.mocked(api).mockRejectedValue(new Error('Server busy'));
    const showToast = vi.fn();
    render(<Tab showToast={showToast} />);
    fireEvent.click(screen.getByRole('button', { name: 'Export FOIA CSV' }));
    await waitFor(() => expect(showToast).toHaveBeenCalledWith('Server busy', 'error'));
    expect(downloadCsv).not.toHaveBeenCalled();
  });
});
