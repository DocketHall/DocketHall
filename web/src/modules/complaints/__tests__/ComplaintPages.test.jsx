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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import ComplaintLogPage from '../ComplaintLogPage.jsx';
import ComplaintPrefsPage from '../ComplaintPrefsPage.jsx';
import ComplaintsFilePage from '../ComplaintsFilePage.jsx';
import MyComplaintsPage from '../MyComplaintsPage.jsx';

vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));

let routes;
let calls;
const reply = (status, data) => ({ ok: status < 400, status, headers: new Headers({ 'content-type': 'application/json' }), json: async () => data, text: async () => JSON.stringify(data) });

beforeEach(() => {
  calls = [];
  routes = { 'GET /api/complaints/settings': () => reply(200, { ordinance_presets: ['Chapter 12 Signs'], max_compliance_days: 60, code_citation: 'Ch. 6', privacy_statute: '' }) };
  window.history.replaceState(null, '', '/app/complaints-file');
  global.fetch = vi.fn(async (url, init = {}) => {
    const key = `${init.method || 'GET'} ${url}`;
    calls.push({ key, body: init.body });
    return routes[key] ? routes[key](init) : reply(404, { detail: 'Not found' });
  });
});
const sent = (key) => calls.filter((c) => c.key === key);

describe('filing a complaint', () => {
  it('retries only the refused attachment, on the complaint already created', async () => {
    let attempts = 0;
    routes['POST /api/complaints'] = () => reply(200, { id: 9, complaint_number: 'COM-2026-0009', upload_token: 'tok' });
    routes['POST /api/complaints/9/documents'] = (init) => {
      attempts += 1;
      return init.body.get('file').name === 'big.jpg' && attempts < 3 ? reply(413, { detail: 'File is too large' }) : reply(200, {});
    };
    const { container } = render(<ComplaintsFilePage me={{ username: 'pat', email: 'pat@example.com' }} onNavigate={() => {}} />);
    expect(screen.getByText(/City staff review attachments before anyone else/i)).toBeInTheDocument();
    await waitFor(() => expect(container.querySelector('datalist option[value="Chapter 12 Signs"]')).not.toBeNull());
    const location = screen.getByLabelText(/Property \/ Location/i);
    fireEvent.change(location, { target: { value: '1 Main St' } });
    fireEvent.change(screen.getByLabelText(/Conduct/i), { target: { value: 'Tall grass' } });
    fireEvent.change(screen.getByLabelText(/Supporting Photos/i), {
      target: { files: [new File(['a'], 'ok.jpg'), new File(['b'], 'big.jpg')] },
    });
    fireEvent.click(screen.getByLabelText(/Keep my attachments confidential/i));
    fireEvent.submit(container.querySelector('form'));
    expect(await screen.findByText(/big\.jpg: File is too large/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Try the Attachments Again/i }));
    expect(await screen.findByText('COM-2026-0009')).toBeInTheDocument();
    expect(sent('POST /api/complaints')).toHaveLength(1);
    const uploads = sent('POST /api/complaints/9/documents').map((c) => c.body);
    expect(uploads.map((b) => b.get('file').name)).toEqual(['ok.jpg', 'big.jpg', 'big.jpg']);
    expect(uploads.every((b) => b.get('is_confidential') === 'true' && b.get('upload_token') === 'tok')).toBe(true);
    expect(await screen.findByLabelText(/Property \/ Location/i)).toHaveValue('');
  });
});

describe('ComplaintPrefsPage', () => {
  it('cannot save until the settings load, then sends only the change', async () => {
    const load = routes['GET /api/complaints/settings'];
    routes['GET /api/complaints/settings'] = () => reply(500, { detail: 'Database unavailable' });
    routes['PUT /api/complaints/settings'] = () => reply(200, {});
    const { container } = render(<ComplaintPrefsPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Database unavailable');
    expect(container.querySelector('form')).toBeNull();
    routes['GET /api/complaints/settings'] = load;
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    const days = await screen.findByDisplayValue('60');
    fireEvent.change(days, { target: { value: '45' } });
    fireEvent.submit(days.closest('form'));
    await waitFor(() => expect(sent('PUT /api/complaints/settings')).toHaveLength(1));
    expect(JSON.parse(sent('PUT /api/complaints/settings')[0].body)).toEqual({ max_compliance_days: 45 });
  });
});

describe('complaint lists', () => {
  it('My Complaints reports a failed load', async () => {
    routes['GET /api/complaints/mine'] = () => reply(500, { detail: 'Database unavailable' });
    render(<MyComplaintsPage me={{ username: 'pat' }} onNavigate={() => {}} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Database unavailable');
  });

  it('log document links carry the complaint number, and Close stays closed', async () => {
    window.history.replaceState(null, '', '/app/complaints-log/3');
    routes['GET /api/complaints/public-log'] = () => reply(200, {
      items: [{ id: 3, complaint_number: 'COM-2026-0003', status: 'resolved', conduct_description: 'x', documents: [{ id: 8, filename: 'report.pdf' }], created_at: '2026-12-01T09:00:00Z' }],
    });
    render(<ComplaintLogPage initialId={3} />);
    const link = await screen.findByRole('link', { name: /report\.pdf/ });
    expect(link).toHaveAttribute('href', '/api/complaints/documents/8/download?complaint_number=COM-2026-0003');
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    expect(screen.queryByRole('link', { name: /report\.pdf/ })).not.toBeInTheDocument();
    expect(window.location.pathname).toBe('/app/complaints-log');
  });
});
