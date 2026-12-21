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
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import ComplaintsPublicTab from '../ComplaintsPublicTab.jsx';
import { PermitsPublicTab, RecordsPublicTab, TransparencyPublicTab } from '../CivicRecordsPublicTabs.jsx';
import { DirectoryPublicTab, NoticesPublicTab } from '../DirectoryAndNoticesPublicTabs.jsx';

let routes;
let calls;
const reply = (status, data) => ({ ok: status < 400, status, json: async () => data });
const EMAIL_ERROR = { detail: [{ loc: ['body', 'email'], msg: 'value is not a valid email address', type: 'value_error' }] };

beforeEach(() => {
  calls = [];
  routes = {
    'GET /api/complaints/public-log': () => reply(200, { items: [] }),
    'GET /api/records/public': () => reply(200, []),
  };
  global.fetch = vi.fn(async (url, init = {}) => {
    const key = `${init.method || 'GET'} ${url}`;
    calls.push({ key, body: init.body });
    return routes[key] ? routes[key](init) : reply(500, { detail: 'Service unavailable' });
  });
});
const sent = (key) => calls.filter((c) => c.key === key);

describe('public forms', () => {
  it('311 form shows a readable validation message', async () => {
    routes['POST /api/complaints/work-orders/public'] = () => reply(422, EMAIL_ERROR);
    render(<ComplaintsPublicTab onRequireAuth={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: '+ 311 Service Request' }));
    fireEvent.submit(screen.getByLabelText(/Maintenance Issue/).closest('form'));
    expect(await screen.findByRole('alert')).toHaveTextContent(/valid email address/);
  });

  it('records request shows a readable message and is sent once', async () => {
    let finish;
    routes['POST /api/records/requests/public'] = () => new Promise((resolve) => { finish = resolve; });
    render(<RecordsPublicTab />);
    fireEvent.click(screen.getByRole('button', { name: /Request Public Record/ }));
    const form = screen.getByLabelText('Your Name *').closest('form');
    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(sent('POST /api/records/requests/public')).toHaveLength(1);
    await act(async () => finish(reply(422, EMAIL_ERROR)));
    expect(await screen.findByRole('alert')).toHaveTextContent(/valid email address/);
  });

  it('a failed attachment is reported and retried on the same complaint', async () => {
    let ok = false;
    routes['POST /api/complaints/public'] = () => reply(200, { id: 5, complaint_number: 'COM-2026-0005', upload_token: 't' });
    routes['POST /api/complaints/5/documents'] = () => (ok ? reply(200, {}) : reply(413, null));
    render(<ComplaintsPublicTab onRequireAuth={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: /File a Complaint/ }));
    expect(screen.getByText(/City staff review attachments before anyone else/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Specific Conduct/), { target: { value: 'Noise' } });
    fireEvent.change(screen.getByLabelText('Complaint latitude (optional)'), { target: { value: '45.1' } });
    fireEvent.change(screen.getByLabelText(/Supporting Photos/), { target: { files: [new File(['x'], 'a.jpg')] } });
    fireEvent.submit(screen.getByLabelText(/Specific Conduct/).closest('form'));
    expect(await screen.findByText(/a\.jpg: The file was not accepted/)).toBeInTheDocument();
    ok = true;
    fireEvent.click(screen.getByRole('button', { name: /Try the Attachments Again/ }));
    expect(await screen.findByText(/COM-2026-0005 filed at no cost/)).toBeInTheDocument();
    expect(sent('POST /api/complaints/public')).toHaveLength(1);
    expect(sent('POST /api/complaints/5/documents')[0].body.get('is_confidential')).toBe('false');
    expect(screen.getByLabelText('Complaint latitude (optional)')).toHaveValue('');
  });
});

describe('public lists', () => {
  it.each([
    ['complaint log', () => <ComplaintsPublicTab onRequireAuth={() => {}} />, 'GET /api/complaints/public-log'],
    ['records', () => <RecordsPublicTab />, 'GET /api/records/public'],
    ['permits', () => <PermitsPublicTab />, null],
    ['transparency', () => <TransparencyPublicTab />, null],
    ['directory', () => <DirectoryPublicTab />, null],
    ['notices', () => <NoticesPublicTab />, null],
  ])('%s: a failed load offers a retry instead of looking empty', async (_name, ui, route) => {
    if (route) delete routes[route];
    render(ui());
    expect(await screen.findByRole('alert')).toHaveTextContent('Service unavailable');
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument();
    expect(screen.queryByText(/^No /)).not.toBeInTheDocument();
  });

  it('opens a linked complaint that is older than the loaded log', async () => {
    routes['GET /api/complaints/public-lookup?number=COM-2020-0001'] = () => reply(200, {
      id: 1, complaint_number: 'COM-2020-0001', status: 'resolved', conduct_description: 'Old case', documents: [{ id: 2, filename: 'r.pdf' }],
    });
    render(<ComplaintsPublicTab onRequireAuth={() => {}} initialItemId="COM-2020-0001" onItemChange={() => {}} />);
    await waitFor(() => expect(screen.getByRole('link', { name: /r\.pdf/ })).toHaveAttribute(
      'href', '/api/complaints/documents/2/download?complaint_number=COM-2020-0001',
    ));
  });
});
