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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { reply, serveFetch, stubFetch } from '../../../test/fetch.js';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { forgetKnownContact } from '../../../core/contactPrefill.js';
import RecordsPublicTab from '../RecordsPublicTab.jsx';
import site from '../site.jsx';

vi.mock('../../../core/ConfirmDialog.jsx', async (original) => ({ ...(await original()), confirmAction: vi.fn() }));

describe('records requests', () => {
  let routes;
  let calls;
  const EMAIL_ERROR = { detail: [{ loc: ['body', 'email'], msg: 'value is not a valid email address', type: 'value_error' }] };

  beforeEach(() => {
    routes = {
      'GET /api/records/public': () => reply([]),
    };
    calls = serveFetch(routes);
    forgetKnownContact();
    confirmAction.mockReset().mockResolvedValue(true);
  });

  const sent = (key) => calls.filter((c) => c.key === key);

  it('records request shows a readable message and is sent once', async () => {
    let finish;
    routes['POST /api/records/requests/public'] = () => new Promise((resolve) => { finish = resolve; });
    render(<RecordsPublicTab />);
    fireEvent.click(screen.getByRole('button', { name: /Request Public Record/ }));
    const form = screen.getByLabelText(/^Your Name/).closest('form');
    fireEvent.change(screen.getByLabelText(/^Records Subject/), { target: { value: 'Paving bids' } });
    fireEvent.submit(form);
    fireEvent.submit(form);
    await waitFor(() => expect(sent('POST /api/records/requests/public')).toHaveLength(1));
    expect(confirmAction).toHaveBeenCalledTimes(1);
    await act(async () => finish(reply(EMAIL_ERROR, 422)));
    expect(await screen.findByRole('alert')).toHaveTextContent(/valid email address/);
  });

  it('names the law on public records only as the city does', async () => {
    const page = render(<RecordsPublicTab />);
    fireEvent.click(screen.getByRole('button', { name: '+ Request Public Record' }));
    expect(screen.getByRole('heading', { name: 'Request a Public Record' })).toBeInTheDocument();
    expect(document.body).not.toHaveTextContent(/FOIA/);
    page.rerender(<RecordsPublicTab {...site.tabs[0].props({ branding: { records_law_name: 'Open Records Act' } })} />);
    expect(screen.getByRole('heading', { name: 'Request a Public Record (Open Records Act)' })).toBeInTheDocument();
    expect(site.footer[0].label).toBe('Public Records');
  });

  it('says that a record has no file, and nothing about one that has', async () => {
    const file = { id: 5, filename: 'lease.pdf', size_bytes: 10 };
    routes['GET /api/records/public'] = () => reply([
      { id: 1, title: 'Dock lease', category: 'Contract', files: [] }, { id: 2, title: 'Mower lease', category: 'Contract', files: [file] },
    ]);
    render(<RecordsPublicTab />);
    const card = async (name) => within((await screen.findByRole('heading', { name })).closest('article'));
    expect((await card('Dock lease')).getByText('No file is available online. Contact City Hall for a copy.')).toBeInTheDocument();
    expect((await card('Mower lease')).queryByText(/No file is available/)).toBeNull();
  });

  function ask(contact = {}) {
    render(<RecordsPublicTab />);
    fireEvent.click(screen.getByRole('button', { name: /Request Public Record/ }));
    fireEvent.change(screen.getByLabelText(/^Records Subject/), { target: { value: 'Paving bids' } });
    for (const [label, value] of Object.entries(contact)) fireEvent.change(screen.getByLabelText(label), { target: { value } });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Request' }));
  }

  it('repeats the request before sending, and keeps it when the person goes back', async () => {
    confirmAction.mockResolvedValue(false);
    ask({ 'Email (optional)': 'pat@example.com', 'Phone (optional)': '555-0100' });
    await waitFor(() => expect(confirmAction).toHaveBeenCalled());
    expect(confirmAction.mock.calls[0][0].message).toBe('You are asking for “Paving bids”. The city will reply to pat@example.com or 555-0100.');
    expect(sent('POST /api/records/requests/public')).toHaveLength(0);
    expect(screen.getByLabelText(/^Records Subject/)).toHaveValue('Paving bids');
  });

  it('keeps a request that was refused, also while its panel is closed, and the contact details for the next one', async () => {
    routes['POST /api/records/requests/public'] = () => reply({ detail: 'Try again later' }, 503);
    ask({ 'Email (optional)': 'pat@example.com' });
    expect(await screen.findByRole('alert')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Hide Data Request' }));
    expect(screen.queryByLabelText(/^Records Subject/)).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: /Request Public Record/ }));
    expect(screen.getByLabelText(/^Records Subject/)).toHaveValue('Paving bids');
    routes['POST /api/records/requests/public'] = () => reply({ request_number: 'PRR-9', due_date: '2030-02-01' }, 201);
    fireEvent.click(screen.getByRole('button', { name: 'Submit Request' }));
    expect(await screen.findByText(/Request received/)).toBeInTheDocument();
    expect(sent('POST /api/records/requests/public')).toHaveLength(2);
    expect(screen.getByLabelText(/^Records Subject/)).toHaveValue('');
    expect(screen.getByLabelText('Email (optional)')).toHaveValue('pat@example.com');
  });

  it('takes a request with no contact details, and shows its answer from the number alone', async () => {
    const number = 'PRR-2030-0001-ABCDEF012345';
    routes['POST /api/records/requests/public'] = () => reply({ request_number: number, due_date: '2030-02-01' }, 201);
    routes[`GET /api/records/requests/public-lookup?request_number=${number}`] = () => reply({
      request_number: number, status: 'fulfilled', due_date: '2030-02-01', response_notes: 'Two bids were received.', fulfillment_filename: 'bids.pdf',
    });
    ask();
    expect(await screen.findByText(/it is the only way to see the answer/)).toBeInTheDocument();
    expect(confirmAction.mock.calls[0][0].message).toMatch(/we cannot reply to you/);
    fireEvent.click(screen.getByRole('button', { name: 'Check Status' }));
    expect(await screen.findByText(/Two bids were received/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^Download bids\.pdf/ })).toHaveAttribute('href', `/api/records/requests/public-download/${number}`);
  });
});

describe('public record files', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
    document.title = '';
  });

  const file = (id, extra) => ({ id, filename: `file${id}.pdf`, size_bytes: 10, web_page_url: '', web_only: false, archived: false, ...extra });
  const page = (id) => `/api/pdf/public/companions/record/${id}?format=html`;

  it('puts the web page first, hides a retired PDF and sends archived files to the archive and marks updating ones', async () => {
    stubFetch({
      '/api/records/public/filters': { categories: [], years: [] },
      '/api/records/public': [{
        id: 1,
        category: 'Policy',
        title: 'Policy',
        files: [file(1, { web_page_url: page(1) }), file(2, { web_page_url: page(2), web_only: true }), file(3, { archived: true, archive_url: '/entry-3' }), file(4)],
      }],
      '/api/pdf/public/companions': { items: [], updating: [{ source_type: 'record', source_id: 4 }] },
    });
    render(<RecordsPublicTab />);
    expect(await screen.findByText('Accessible version being updated')).toBeInTheDocument();
    const hrefs = screen.getAllByRole('link').map((a) => a.getAttribute('href'));
    expect(hrefs.indexOf(page(1))).toBeLessThan(hrefs.indexOf('/api/records/public/files/1/download'));
    expect(hrefs).toContain(page(2));
    expect(screen.getByRole('link', { name: /^Read file1 as a web page/ })).toHaveAttribute('href', page(1));
    expect(hrefs).not.toContain('/api/records/public/files/2/download');
    expect(screen.getByRole('link', { name: /file3\.pdf in the document archive/ })).toHaveAttribute('href', '/entry-3');
    expect(screen.getByRole('link', { name: 'Document archive' })).toHaveAttribute('href', '/api/pdf/public/archive?format=html');
  });
});

describe('an emailed records link', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('checks the status of the request it names', async () => {
    const calls = serveFetch({ 'GET /api/records/public': () => reply([]) });
    render(<RecordsPublicTab initialItemId="PRR-2031-0004-ABCDEF123456" />);
    await waitFor(() => expect(calls.some((c) => c.key.includes('/api/records/requests/public-lookup')
      && c.key.includes('PRR-2031-0004-ABCDEF123456'))).toBe(true));
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Check on a request' })).toHaveFocus());
  });

  it('searches for the record it names', async () => {
    const calls = serveFetch({ 'GET /api/records/public': () => reply([]) });
    render(<RecordsPublicTab initialItemId="RES-2031-12" />);
    await waitFor(() => expect(calls.some((c) => c.key.includes('q=RES-2031-12'))).toBe(true));
  });
});
