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
import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { reply, serveFetch } from '../../../test/fetch.js';
import ComplaintLogPage from '../ComplaintLogPage.jsx';

vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));

let routes;

beforeEach(() => {
  routes = {};
  serveFetch(routes, reply({ detail: 'Not found' }, 404));
});

describe('ComplaintLogPage', () => {
  it('log document links carry the complaint number, and Close stays closed', async () => {
    window.history.replaceState(null, '', '/app/complaints-log/3');
    routes['GET /api/complaints/public-log'] = () => reply({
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
