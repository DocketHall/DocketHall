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
    render(<ComplaintLogPage />, { at: '/app/complaints-log/3' });
    const link = await screen.findByRole('link', { name: /report\.pdf/ });
    expect(link).toHaveAttribute('href', '/api/complaints/documents/8/download?complaint_number=COM-2026-0003');
    expect(screen.getByRole('button', { name: 'Request an accessible version of report.pdf (complaint COM-2026-0003)' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    expect(screen.queryByRole('link', { name: /report\.pdf/ })).not.toBeInTheDocument();
    expect(window.location.pathname).toBe('/app/complaints-log');
  });

  it.each([
    ['2026-01-05T14:30', /^Date of Violation: 5 Jan 2026, 2:30 PM$/],
    ['2026-01-05', /^Date of Violation: 5 Jan 2026$/],
    ['', null],
  ])('shows when the violation happened: "%s"', async (happened, shown) => {
    routes['GET /api/complaints/public-log'] = () => reply({
      items: [{ id: 3, complaint_number: 'COM-2026-0003', status: 'notice_of_violation', conduct_description: 'x', documents: [], created_at: '2026-01-06T09:00:00Z', nov_issued_at: '2026-01-07T18:00:00Z', nov_issuing_official: 'Officer', nov_compliance_deadline: '2026-02-05', nov_violation_datetime: happened }],
    });
    render(<ComplaintLogPage />, { at: '/app/complaints-log/3' });
    expect(await screen.findByText(/^Compliance Deadline: /)).toBeInTheDocument();
    if (shown) expect(screen.getByText(shown)).toBeInTheDocument();
    else expect(screen.queryByText(/Date of Violation/)).not.toBeInTheDocument();
  });
});
