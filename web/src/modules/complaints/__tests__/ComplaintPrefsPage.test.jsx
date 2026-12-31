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
import ComplaintPrefsPage from '../ComplaintPrefsPage.jsx';

vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));

let routes;
let calls;

beforeEach(() => {
  routes = { 'GET /api/complaints/settings': () => reply({ ordinance_presets: ['Chapter 12 Signs'], max_compliance_days: 60, code_citation: 'Ch. 6', privacy_statute: '' }) };
  calls = serveFetch(routes, reply({ detail: 'Not found' }, 404));
});

const sent = (key) => calls.filter((c) => c.key === key);

describe('ComplaintPrefsPage', () => {
  it('cannot save until the settings load, then sends only the change', async () => {
    const load = routes['GET /api/complaints/settings'];
    routes['GET /api/complaints/settings'] = () => reply({ detail: 'Database unavailable' }, 500);
    routes['PUT /api/complaints/settings'] = () => reply({});
    const { container } = render(<ComplaintPrefsPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Database unavailable');
    expect(container.querySelector('form')).toBeNull();
    routes['GET /api/complaints/settings'] = load;
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    const days = await screen.findByDisplayValue('60');
    fireEvent.change(days, { target: { value: '45' } });
    fireEvent.submit(days.closest('form'));
    await waitFor(() => expect(sent('PUT /api/complaints/settings')).toHaveLength(1));
    expect(JSON.parse(sent('PUT /api/complaints/settings')[0].body)).toEqual({ max_compliance_days: 45 });
  });

  it('saves the hearing terms printed on a notice', async () => {
    routes['PUT /api/complaints/settings'] = () => reply({});
    render(<ComplaintPrefsPage />);
    fireEvent.change(await screen.findByLabelText('Who Hears Appeals of a Notice'), { target: { value: 'Board of Appeals' } });
    fireEvent.change(screen.getByLabelText(/^Days to Ask for a Hearing/), { target: { value: '21' } });
    fireEvent.change(screen.getByLabelText(/^How to Ask for a Hearing/), { target: { value: 'Write to the clerk.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Complaint Settings' }));
    await waitFor(() => expect(sent('PUT /api/complaints/settings')).toHaveLength(1));
    expect(JSON.parse(sent('PUT /api/complaints/settings')[0].body)).toEqual({
      hearing_body: 'Board of Appeals', hearing_request_days: 21, hearing_instructions: 'Write to the clerk.',
    });
  });

  it('shows the presets as the server keeps them, and keeps the typing when refused', async () => {
    routes['PUT /api/complaints/settings'] = () => reply({ detail: 'Try later' }, 500);
    render(<ComplaintPrefsPage />);
    const presets = await screen.findByLabelText(/^Ordinance \/ Category Presets/);
    fireEvent.change(presets, { target: { value: 'Noise\n\n  Signs ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Complaint Settings' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(presets).toHaveValue('Noise\n\n  Signs ');
    routes['PUT /api/complaints/settings'] = () => reply({ ordinance_presets: ['Noise', 'Signs'], max_compliance_days: 60 });
    fireEvent.click(screen.getByRole('button', { name: 'Save Complaint Settings' }));
    await waitFor(() => expect(presets).toHaveValue('Noise\nSigns'));
    expect(JSON.parse(sent('PUT /api/complaints/settings')[1].body)).toEqual({ ordinance_presets: ['Noise', 'Signs'] });
  });
});
