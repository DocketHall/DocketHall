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
import MyComplaintsPage from '../MyComplaintsPage.jsx';
import { resolveRoute } from '../../../core/shell/resolveRoute.js';
import complaintsModule from '../index.jsx';

vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));

let routes;

beforeEach(() => {
  routes = {};
  serveFetch(routes, reply({ detail: 'Not found' }, 404));
});

describe('MyComplaintsPage', () => {
  it('opens at the report an emailed link names', async () => {
    const page = (path) => resolveRoute(path, complaintsModule.routes, { permissions: ['*'] })?.component;
    expect(page('my-complaints/7')).toBe(page('my-complaints'));
    const report = (id) => ({ id, complaint_number: `CMP-${id}`, status: 'submitted', conduct_description: 'Grass', messages: [] });
    routes['GET /api/complaints/mine'] = () => reply({ items: [report(3), report(7)] });
    render(<MyComplaintsPage me={{ username: 'pat' }} onNavigate={() => {}} />, { at: '/app/my-complaints/7' });
    await waitFor(() => expect(screen.getByRole('heading', { name: /CMP-7/ })).toHaveFocus());
  });

  it('sends a reply once it says something, and keeps it when refused', async () => {
    const report = { id: 3, complaint_number: 'CMP-3', status: 'submitted', conduct_description: 'Grass', messages: [] };
    const bodies = [];
    let answer = reply({ detail: 'Try later' }, 500);
    routes['GET /api/complaints/mine'] = () => reply({ items: [report] });
    routes['POST /api/complaints/3/messages'] = ({ body }) => { bodies.push(JSON.parse(body)); return answer; };
    render(<MyComplaintsPage me={{ username: 'pat' }} onNavigate={() => {}} />);
    const box = await screen.findByLabelText('Reply to city staff on CMP-3');
    fireEvent.click(screen.getByRole('button', { name: 'Send reply on CMP-3' }));
    fireEvent.change(box, { target: { value: ' It is mowed ' } });
    fireEvent.click(await screen.findByRole('button', { name: 'Send reply on CMP-3' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(box).toHaveValue(' It is mowed ');
    answer = reply(report);
    fireEvent.click(screen.getByRole('button', { name: 'Send reply on CMP-3' }));
    await waitFor(() => expect(box).toHaveValue(''));
    expect(bodies).toEqual([{ body: 'It is mowed', is_internal: false }, { body: 'It is mowed', is_internal: false }]);
  });

  it('My Complaints reports a failed load', async () => {
    routes['GET /api/complaints/mine'] = () => reply({ detail: 'Database unavailable' }, 500);
    render(<MyComplaintsPage me={{ username: 'pat' }} onNavigate={() => {}} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Database unavailable');
  });

  it('lists 311 requests with their number, place and status', async () => {
    routes['GET /api/complaints/mine'] = () => reply({
      items: [],
      service_requests: [{ work_order_number: 'WO-2030-0001-AAAA', category: 'Streetlight', location: '4 Birch Rd', status: 'open' }],
    });
    render(<MyComplaintsPage me={{ username: 'pat' }} onNavigate={() => {}} />);
    expect(await screen.findByRole('heading', { name: 'WO-2030-0001-AAAA' })).toBeInTheDocument();
    expect(screen.getByText('Streetlight · 4 Birch Rd')).toBeInTheDocument();
    expect(screen.getByText(/open/i, { selector: '.badge' })).toBeInTheDocument();
  });

  it('has no 311 section without 311 requests', async () => {
    routes['GET /api/complaints/mine'] = () => reply({ items: [] });
    render(<MyComplaintsPage me={{ username: 'pat' }} onNavigate={() => {}} />);
    await screen.findByText('You have not filed any code complaints yet.');
    expect(screen.queryByRole('heading', { name: '311 Service Requests' })).toBeNull();
  });
});
