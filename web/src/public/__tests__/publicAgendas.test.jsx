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
import AgendasPublicTab from '../AgendasPublicTab.jsx';
import LiveVotingBoardModal from '../LiveVotingBoardModal.jsx';

const json = (data, status = 200) => new Response(JSON.stringify(data), { status });
const row = (id, title, fields = {}) => ({ id, title, body: 'City Council', meeting_date: '2026-03-01', item_count: 1, minutes_status: 'draft', ...fields });
let routes;

beforeEach(() => {
  window.scrollTo = vi.fn();
  routes = { '/api/agendas/public': () => json({ items: [row(1, 'March Meeting', { minutes_status: 'approved' }), row(2, 'April Meeting')] }) };
  vi.stubGlobal('fetch', vi.fn(async (path, opts) => (routes[path] ? routes[path](opts) : json({ items: [] }))));
});
afterEach(() => { vi.unstubAllGlobals(); });

describe('public agendas', () => {
  it('shows a load failure with a retry instead of "none published"', async () => {
    const working = routes['/api/agendas/public'];
    routes['/api/agendas/public'] = () => json({ detail: 'Try later' }, 503);
    render(<AgendasPublicTab />);
    expect(await screen.findByText('Try later')).toBeInTheDocument();
    expect(screen.queryByText(/No finalized agendas/)).not.toBeInTheDocument();
    routes['/api/agendas/public'] = working;
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('March Meeting')).toBeInTheDocument();
  });

  it('links minutes only once they are approved', async () => {
    render(<AgendasPublicTab />);
    expect(await screen.findByRole('link', { name: /^Minutes\s*for March Meeting/ })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Minutes.*April Meeting/ })).not.toBeInTheDocument();
  });

  it('lets the commenter see and change the public name before posting', async () => {
    let sent;
    routes['/api/agendas/public/1'] = () => json(row(1, 'March Meeting', { items: [], comments: [] }));
    routes['/api/agendas/public/1/comments'] = (opts) => {
      sent = JSON.parse(opts.body);
      return json({ id: 9, author_name: sent.author_name, body: sent.body, created_at: '2026-03-01T00:00:00Z' }, 201);
    };
    render(<AgendasPublicTab initialItemId="1" me={{ id: 5, username: 'pat@example.com', first_name: 'Pat', last_name: 'Doe', role: 'applicant' }} />);
    const name = await screen.findByLabelText('Name shown publicly');
    expect(name).toHaveValue('Pat Doe');
    fireEvent.change(screen.getByLabelText('Public comment for the record'), { target: { value: 'Fix the road' } });
    fireEvent.change(name, { target: { value: '' } });
    expect(screen.getByRole('button', { name: 'Submit Public Comment' })).toBeDisabled();
    fireEvent.change(name, { target: { value: 'P. Doe' } });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Public Comment' }));
    await waitFor(() => expect(sent).toMatchObject({ author_name: 'P. Doe', body: 'Fix the road' }));
  });

  it('shows the calendar date of the meeting and ignores a late answer for another agenda', async () => {
    let finishFirst;
    routes['/api/agendas/public/1'] = () => new Promise((resolve) => { finishFirst = () => resolve(json(row(1, 'March Meeting', { items: [] }))); });
    routes['/api/agendas/public/2'] = () => json(row(2, 'April Meeting', { meeting_date: '2026-04-01', items: [] }));
    const { rerender } = render(<AgendasPublicTab initialItemId="1" />);
    await waitFor(() => expect(finishFirst).toBeTruthy());
    rerender(<AgendasPublicTab initialItemId="2" />);
    expect(await screen.findByRole('heading', { name: 'April Meeting' })).toBeInTheDocument();
    finishFirst();
    await new Promise((r) => { setTimeout(r, 0); });
    expect(screen.getByRole('heading', { name: 'April Meeting' })).toBeInTheDocument();
    expect(screen.getByText(`City Council · ${new Date(2026, 3, 1).toLocaleDateString()}`)).toBeInTheDocument();
  });
});

describe('live voting board', () => {
  it('says when votes will appear while the board is off', async () => {
    routes['/api/agendas/public/1/live-board'] = () => json({
      agenda_title: 'March Meeting', live_board_active: false, active_item: { id: 1, position: 1, title: 'Item', minutes_roll_call: [] },
    });
    render(<LiveVotingBoardModal agendaId={1} open onClose={vi.fn()} />);
    expect(await screen.findByText(/Votes appear here while the clerk is broadcasting/)).toBeInTheDocument();
  });

  it('shows readable text for a validation error', async () => {
    routes['/api/agendas/public/1/live-board'] = () => json({ detail: [{ msg: 'Bad agenda id' }] }, 422);
    render(<LiveVotingBoardModal agendaId={1} open onClose={vi.fn()} />);
    expect(await screen.findByText('Bad agenda id')).toBeInTheDocument();
  });
});
