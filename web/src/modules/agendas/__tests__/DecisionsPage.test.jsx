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
import { beforeEach, expect, it, vi } from 'vitest';
import { FeaturesContext } from '../../../core/features.js';
import { ToastProvider } from '../../../core/toast.jsx';
import DecisionsPage from '../DecisionsPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const decision = (fields) => ({
  agenda_id: 9, item_id: 1, motion_id: null, agenda_title: 'June', body: 'City Council', meeting_date: '2026-06-09', number: '2026-14', title: 'Snow contract',
  motion: 'Hire Woodchuck', minutes_action: 'Passed', minutes_motion_by: 'Ann Lee', minutes_second_by: 'Cy Ode', minutes_vote: '2-1', votes: 'Aye: Ann Lee',
  minutes_approved: true, follow_ups: [], ...fields,
});

beforeEach(() => {
  mockApi.mockReset();
  mockApi.mockImplementation(async (path) => {
    const asked = new URL(path, 'http://localhost').searchParams;
    if (asked.get('q') === 'nothing') return [];
    if (asked.get('body')) return [decision({ item_id: 2, title: 'Trees', body: 'Parks Committee' })];
    return [decision({ follow_ups: [{ title: 'Mail a notice', assigned_to: 'Pat', target_date: '2026-07-01', todo_status: 'in_progress' }] }), decision({ item_id: 2, title: 'Trees', body: 'Parks Committee', votes: '', minutes_approved: false })];
  });
});

it('lists the decisions, and narrows them on the server', async () => {
  render(<ToastProvider><DecisionsPage /></ToastProvider>);
  expect(await screen.findByText('Snow contract')).toBeInTheDocument();
  expect(screen.getAllByText('Moved by Ann Lee, seconded by Cy Ode')).toHaveLength(2);
  expect(screen.getByText('Not recorded by member')).toBeInTheDocument();
  expect(screen.getByRole('link', { name: /^Minutes \(Draft\) of June/ })).toHaveAttribute('href', '/api/agendas/9/minutes.pdf');
  expect(screen.getByRole('list', { name: 'Follow-ups of Snow contract' })).toHaveTextContent('Mail a notice In Progress Pat, due 1 Jul 2026');
  fireEvent.change(screen.getByLabelText('Board'), { target: { value: 'Parks Committee' } });
  await waitFor(() => expect(screen.queryByText('Snow contract')).toBeNull());
  expect(screen.getByRole('option', { name: 'City Council' })).toBeInTheDocument();
  fireEvent.click(screen.getByLabelText('Only with a follow-up that is not done'));
  await waitFor(() => expect(mockApi.mock.calls.at(-1)[0]).toContain('unfinished=true'));
  fireEvent.click(screen.getByLabelText('Only where the vote of each member is not recorded'));
  await waitFor(() => expect(mockApi.mock.calls.at(-1)[0]).toContain('unnamed=true'));
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'nothing' } });
  expect(await screen.findByText('No decisions match.')).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Download Spreadsheet' }).getAttribute('href')).toContain('q=nothing');
});

it('leads to a new spending approval, for those who may add one', async () => {
  const show = (features, permissions) => render(
    <FeaturesContext.Provider value={features}><ToastProvider><DecisionsPage me={{ permissions }} /></ToastProvider></FeaturesContext.Provider>,
  );
  const shown = show({ spending: {} }, ['agendas.manage', 'spending.manage']);
  const link = await screen.findByRole('link', { name: /^Add Spending Approval\s*for Snow contract$/ });
  const address = new URL(link.getAttribute('href'), 'http://localhost');
  expect(address.pathname).toBe('/app/spending');
  expect(Object.fromEntries(address.searchParams)).toEqual({ purpose: 'Snow contract', decided_on: '2026-06-09', reference: '2026-14, June, City Council' });
  shown.unmount();
  for (const [features, permissions] of [[{}, ['spending.manage']], [{ spending: {} }, ['agendas.manage']]]) {
    const other = show(features, permissions);
    expect(await screen.findByText('Snow contract')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Add Spending Approval/ })).toBeNull();
    other.unmount();
  }
});
