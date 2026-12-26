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
import { reply, serveFetch } from '../../../test/fetch.js';
import ComplaintsFilePage from '../ComplaintsFilePage.jsx';

vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));

let routes;
let calls;

beforeEach(() => {
  routes = { 'GET /api/complaints/settings': () => reply({ ordinance_presets: ['Chapter 12 Signs'], max_compliance_days: 60, code_citation: 'Ch. 6', privacy_statute: '' }) };
  window.history.replaceState(null, '', '/app/complaints-file');
  calls = serveFetch(routes, reply({ detail: 'Not found' }, 404));
});

const sent = (key) => calls.filter((c) => c.key === key);

describe('filing a complaint', () => {
  it('warns that the description is published word for word', () => {
    render(<ComplaintsFilePage me={null} onNavigate={() => {}} />);
    expect(screen.getByLabelText(/Conduct/i)).toHaveAccessibleDescription(/published exactly as typed in the public Complaint Log Book/);
  });

  it('retries only the refused attachment, on the complaint already created', async () => {
    let attempts = 0;
    routes['POST /api/complaints'] = () => reply({ id: 9, complaint_number: 'COM-2026-0009', upload_token: 'tok' });
    routes['POST /api/complaints/9/documents'] = (init) => {
      attempts += 1;
      return init.body.get('file').name === 'big.jpg' && attempts < 3 ? reply({ detail: 'File is too large' }, 413) : reply({});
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
    fireEvent.click(screen.getByRole('button', { name: 'File Another Complaint' }));
    expect(await screen.findByLabelText(/Property \/ Location/i)).toHaveValue('');
    expect(screen.queryByText('Complaint Filed:')).toBeNull();
  });

  it('says what no contact details mean, and still takes the complaint', async () => {
    routes['POST /api/complaints'] = () => reply({ id: 9, complaint_number: 'COM-2026-0009', is_anonymous: true });
    render(<ComplaintsFilePage me={{ username: 'pat', email: 'pat@example.com' }} onNavigate={() => {}} />);
    expect(screen.queryByText(/we cannot reply to you/)).toBeNull();
    fireEvent.click(screen.getByLabelText(/File anonymously/));
    expect(screen.getByText(/we cannot reply to you/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Conduct/i), { target: { value: 'Tall grass' } });
    fireEvent.click(screen.getByRole('button', { name: /^Submit Complaint/ }));
    expect(await screen.findByText('COM-2026-0009')).toBeInTheDocument();
    expect(JSON.parse(sent('POST /api/complaints')[0].body)).toMatchObject({ is_anonymous: true, complainant_email: '' });
  });
});
