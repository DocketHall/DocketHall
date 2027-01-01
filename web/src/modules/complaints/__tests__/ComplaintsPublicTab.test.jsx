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
import { reply, serveFetch, stubFetch } from '../../../test/fetch.js';
import { accountContact, loadKnownContact, saveKnownContact } from '../../../core/contactPrefill.js';
import { hasUnsavedChanges } from '../../../core/unsavedChanges.js';
import ComplaintsPublicTab from '../ComplaintsPublicTab.jsx';

let routes;
let calls;
const EMAIL_ERROR = { detail: [{ loc: ['body', 'email'], msg: 'value is not a valid email address', type: 'value_error' }] };

beforeEach(() => {
  routes = {
    'GET /api/complaints/public-log': () => reply({ items: [] }),
  };
  calls = serveFetch(routes);
});

const sent = (key) => calls.filter((c) => c.key === key);

describe('filing', () => {
  it('311 form shows a readable validation message', async () => {
    routes['POST /api/complaints/work-orders/public'] = () => reply(EMAIL_ERROR, 422);
    render(<ComplaintsPublicTab onRequireAuth={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: 'Request a City Service (311)' }));
    fireEvent.submit(screen.getByLabelText(/Maintenance Issue/).closest('form'));
    expect(await screen.findByRole('alert')).toHaveTextContent(/valid email address/);
  });

  it('no longer says that a request was sent when the next one is refused', async () => {
    routes['POST /api/complaints/work-orders/public'] = () => reply({ work_order_number: 'WO-1', category: 'Other' }, 201);
    render(<ComplaintsPublicTab onRequireAuth={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: 'Request a City Service (311)' }));
    const form = screen.getByLabelText(/Maintenance Issue/).closest('form');
    fireEvent.submit(form);
    await screen.findByText(/Request sent/);
    routes['POST /api/complaints/work-orders/public'] = () => reply(EMAIL_ERROR, 422);
    fireEvent.submit(form);
    await screen.findByRole('alert');
    expect(screen.queryByText(/Request sent/)).not.toBeInTheDocument();
  });

  it('leaves a name with the request it was typed for', async () => {
    routes['POST /api/complaints/work-orders/public'] = () => reply({ work_order_number: 'WO-1', category: 'Other' }, 201);
    const { unmount } = render(<ComplaintsPublicTab onRequireAuth={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: 'Request a City Service (311)' }));
    fireEvent.change(screen.getByLabelText(/^Your Name/), { target: { value: 'Pat Doe' } });
    fireEvent.submit(screen.getByLabelText(/Maintenance Issue/).closest('form'));
    await screen.findByText(/Request sent/);
    unmount();
    expect(loadKnownContact().name).toBe('');
    saveKnownContact({ name: 'Pat Doe', email: 'pat@example.org' }); // by another form
    expect(accountContact(null)).toEqual({ name: '', email: '', phone: '', address: '', organization: '' });
    render(<ComplaintsPublicTab onRequireAuth={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: 'File a Code Complaint' }));
    expect(screen.getByLabelText(/^Your Name/)).toHaveValue('');
  });

  it('takes only the account when the server says late who is signed in', () => {
    saveKnownContact({ name: 'Sam Roe', phone: '651-555-0100' }); // by another form
    const { rerender } = render(<ComplaintsPublicTab onRequireAuth={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: 'File a Code Complaint' }));
    rerender(<ComplaintsPublicTab me={{ email: 'pat@example.org' }} onRequireAuth={() => {}} />);
    expect(screen.getByLabelText(/^Email/)).toHaveValue('pat@example.org');
    expect(screen.getByLabelText(/^Your Name/)).toHaveValue('');
  });

  it('311 form sends a photo after the request, and says when it is refused', async () => {
    routes['POST /api/complaints/work-orders/public'] = () => reply({ work_order_number: 'WO-1', category: 'Other' }, 201);
    routes['POST /api/complaints/work-orders/public/photo'] = () => reply({ detail: 'Too large' }, 413);
    render(<ComplaintsPublicTab onRequireAuth={() => {}} />);
    fireEvent.change(screen.getByLabelText('Photo (optional)'), { target: { files: [new File(['x'], 'a.jpg')] } });
    fireEvent.submit(screen.getByLabelText(/Maintenance Issue/).closest('form'));
    expect(await screen.findByText(/Your request was sent, but the photo was not added: Too large/)).toBeInTheDocument();
    expect(sent('POST /api/complaints/work-orders/public/photo')[0].body.get('work_order_number')).toBe('WO-1');
  });

  it('311 form offers saved addresses, chooses none, and sends the one picked', async () => {
    const me = { email: 'pat@example.org', addresses: [
      { id: 1, label: 'Home', line1: '12 Elm St', line2: '', city: 'Fairview', state: 'OH', zip_code: '43000', is_mailing: true },
    ] };
    routes['POST /api/complaints/work-orders/public'] = () => reply({ work_order_number: 'WO-1', category: 'Other' }, 201);
    render(<ComplaintsPublicTab me={me} onRequireAuth={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: 'Request a City Service (311)' }));
    const picker = screen.getByLabelText('Which address is this about?');
    expect(picker).toHaveValue('');
    fireEvent.change(picker, { target: { value: '1' } });
    fireEvent.change(screen.getByLabelText(/Maintenance Issue/), { target: { value: 'Streetlight out' } });
    fireEvent.submit(picker.closest('form'));
    await waitFor(() => expect(sent('POST /api/complaints/work-orders/public')).toHaveLength(1));
    expect(JSON.parse(sent('POST /api/complaints/work-orders/public')[0].body).location).toMatch(/^12 Elm St/);
  });

  it('a failed attachment is reported and retried on the same complaint', async () => {
    let ok = false;
    routes['POST /api/complaints/public'] = () => reply({ id: 5, complaint_number: 'COM-2026-0005', upload_token: 't' });
    routes['POST /api/complaints/5/documents'] = () => (ok ? reply({}) : reply(null, 413));
    render(<ComplaintsPublicTab onRequireAuth={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: 'File a Code Complaint' }));
    expect(screen.getByText(/City staff review attachments before anyone else/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Specific Conduct/), { target: { value: 'Noise' } });
    fireEvent.change(screen.getByLabelText('Latitude (optional)'), { target: { value: '45.1' } });
    fireEvent.change(screen.getByLabelText('Longitude (optional)'), { target: { value: '-92.9' } });
    fireEvent.change(screen.getByLabelText(/Supporting Photos/), { target: { files: [new File(['x'], 'a.jpg')] } });
    fireEvent.submit(screen.getByLabelText(/Specific Conduct/).closest('form'));
    expect(await screen.findByText(/a\.jpg: The file is too large/)).toBeInTheDocument();
    ok = true;
    fireEvent.click(screen.getByRole('button', { name: /Try the Attachments Again/ }));
    expect(await screen.findByText(/COM-2026-0005 filed at no cost/)).toBeInTheDocument();
    expect(sent('POST /api/complaints/public')).toHaveLength(1);
    expect(sent('POST /api/complaints/5/documents')[0].body.get('is_confidential')).toBe('false');
    expect(screen.getByLabelText('Latitude (optional)')).toHaveValue('');
  });
});

describe('typing', () => {
  it('stays while the other views are looked at, and after a refusal', async () => {
    routes['POST /api/complaints/public'] = () => reply({ detail: 'Try later' }, 500);
    routes['GET /api/complaints/settings'] = () => reply({ ordinance_presets: [] });
    render(<ComplaintsPublicTab onRequireAuth={() => {}} />);
    fireEvent.change(screen.getByLabelText(/Maintenance Issue/), { target: { value: 'Pothole' } });
    fireEvent.click(screen.getByRole('button', { name: 'File a Code Complaint' }));
    fireEvent.change(screen.getByLabelText(/Specific Conduct/), { target: { value: 'Noise' } });
    fireEvent.change(screen.getByLabelText(/^Your Name/), { target: { value: 'Pat Doe' } });
    fireEvent.click(screen.getByRole('button', { name: 'Request a City Service (311)' }));
    expect(screen.getByLabelText(/Maintenance Issue/)).toHaveValue('Pothole');
    fireEvent.click(screen.getByRole('button', { name: 'File a Code Complaint' }));
    expect(screen.getByLabelText(/Specific Conduct/)).toHaveValue('Noise');
    fireEvent.click(screen.getByRole('button', { name: /^Submit Complaint/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(screen.getByLabelText(/Specific Conduct/)).toHaveValue('Noise');
    routes['POST /api/complaints/public'] = () => reply({ id: 5, complaint_number: 'COM-2026-0005' });
    fireEvent.click(screen.getByRole('button', { name: /^Submit Complaint/ }));
    expect(await screen.findByText(/COM-2026-0005 filed at no cost/)).toBeInTheDocument();
    // Who complains stays for the next complaint.
    expect(screen.getByLabelText(/Specific Conduct/)).toHaveValue('');
    expect(screen.getByLabelText(/^Your Name/)).toHaveValue('Pat Doe');
  });

  it('is not what the account fills in, also when that comes late', async () => {
    const me = { email: 'pat@example.org', first_name: 'Pat', addresses: [
      { id: 1, label: 'Home', line1: '12 Elm St', line2: '', city: 'Fairview', state: 'OH', zip_code: '43000', is_mailing: false },
    ] };
    const { rerender } = render(<ComplaintsPublicTab onRequireAuth={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: 'File a Code Complaint' }));
    rerender(<ComplaintsPublicTab me={me} onRequireAuth={() => {}} />);
    await waitFor(() => expect(screen.getByLabelText('Your address (private)')).toHaveValue('1'));
    expect(screen.getByLabelText(/^Your Name/)).toHaveValue('Pat');
    expect(hasUnsavedChanges('/permits')).toBe(false);
  });

  it('is asked about on the way to another page, not to another view', () => {
    render(<ComplaintsPublicTab onRequireAuth={() => {}} />);
    fireEvent.change(screen.getByLabelText(/Maintenance Issue/), { target: { value: 'Pothole' } });
    expect(hasUnsavedChanges('/complaints/report')).toBe(false);
    expect(hasUnsavedChanges('/permits')).toBe(true);
  });
});

describe('where the page starts', () => {
  it('opens on the request form, the first button', () => {
    render(<ComplaintsPublicTab onRequireAuth={() => {}} />);
    expect(screen.getByRole('button', { name: 'Request a City Service (311)' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('opens on the complaint form where the city takes no service requests', () => {
    render(<ComplaintsPublicTab onRequireAuth={() => {}} features={{ work_orders: false }} />);
    expect(screen.getByRole('button', { name: 'File a Code Complaint' })).toHaveAttribute('aria-pressed', 'true');
  });
});

describe('a link to a service request', () => {
  it('shows where that request stands', async () => {
    routes['GET /api/complaints/work-orders/public-lookup?work_order_number=WO-2026-0001-AB'] = () => reply({
      work_order_number: 'WO-2026-0001-AB', status: 'in_progress', category: 'Streetlight',
    });
    render(<ComplaintsPublicTab onRequireAuth={() => {}} initialItemId="WO-2026-0001-AB" onItemChange={() => {}} />);
    expect(await screen.findByText(/In Progress/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Track 311 Work Order #/)).toHaveValue('WO-2026-0001-AB');
    // The status is below an empty form, so the page goes there.
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Check on a 311 request' })).toHaveFocus());
    expect(screen.getByRole('button', { name: 'Request a City Service (311)' })).toHaveAttribute('aria-pressed', 'true');
  });
});

describe('complaint log', () => {
  it('opens a linked complaint that is older than the loaded log', async () => {
    routes['GET /api/complaints/public-lookup?number=COM-2020-0001'] = () => reply({
      id: 1, complaint_number: 'COM-2020-0001', status: 'resolved', conduct_description: 'Old case', documents: [{ id: 2, filename: 'r.pdf' }],
    });
    render(<ComplaintsPublicTab onRequireAuth={() => {}} initialItemId="COM-2020-0001" onItemChange={() => {}} />);
    await waitFor(() => expect(screen.getByRole('link', { name: /r\.pdf/ })).toHaveAttribute(
      'href', '/api/complaints/documents/2/download?complaint_number=COM-2020-0001',
    ));
  });
});

describe('complaint panel focus', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
    document.title = '';
  });

  it('focuses the complaint panel and returns to the complaint on close', async () => {
    stubFetch({
      '/api/complaints/public-log': { items: [{ id: 5, complaint_number: 'COM-1', status: 'submitted', conduct_description: 'Noise' }] },
    });
    render(<ComplaintsPublicTab me={null} onRequireAuth={() => {}} initialItemId="log" />);
    const trigger = await screen.findByRole('button', { name: 'COM-1' });
    trigger.focus();
    fireEvent.click(trigger);
    await waitFor(() => expect(screen.getByRole('heading', { name: 'COM-1' })).toHaveFocus());
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'COM-1' })).toHaveFocus());
  });
});
