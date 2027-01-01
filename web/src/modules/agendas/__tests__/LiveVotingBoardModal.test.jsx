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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse, reply, stubFetch } from '../../../test/fetch.js';
import LiveVotingBoardModal from '../LiveVotingBoardModal.jsx';

describe('messages', () => {
  const row = (id, title, fields = {}) => ({ id, title, body: 'City Council', meeting_date: '2026-03-01', item_count: 1, minutes_status: 'draft', ...fields });
  let routes;

  beforeEach(() => {
    window.scrollTo = vi.fn();
    routes = { '/api/agendas/public': () => jsonResponse({ items: [row(1, 'March Meeting', { minutes_status: 'approved' }), row(2, 'April Meeting')] }) };
    vi.stubGlobal('fetch', vi.fn(async (path, opts) => (routes[path] ? routes[path](opts) : jsonResponse({ items: [] }))));
  });

  afterEach(() => { vi.unstubAllGlobals(); });

  it('says when votes will appear while the board is off', async () => {
    routes['/api/agendas/public/1/live-board'] = () => jsonResponse({
      agenda_title: 'March Meeting', live_board_active: false, active_item: { id: 1, position: 1, title: 'Item', minutes_roll_call: [] },
    });
    render(<LiveVotingBoardModal agendaId={1} onClose={vi.fn()} />);
    expect(await screen.findByText(/Votes appear here while the clerk is broadcasting/)).toBeInTheDocument();
  });

  it('shows readable text for a validation error', async () => {
    routes['/api/agendas/public/1/live-board'] = () => jsonResponse({ detail: [{ msg: 'Bad agenda id' }] }, 422);
    render(<LiveVotingBoardModal agendaId={1} onClose={vi.fn()} />);
    expect(await screen.findByText('Bad agenda id')).toBeInTheDocument();
  });
});

describe('updating by itself', () => {
  const URL = '/api/agendas/public/3/live-board';
  let answer;
  const asked = () => fetch.mock.calls.filter(([url]) => url === URL).length;
  const wait = (ms) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });

  beforeEach(async () => {
    vi.useFakeTimers();
    answer = () => jsonResponse({ active_item: { position: 1, title: 'Roll call', minutes_roll_call: [] } });
    vi.stubGlobal('fetch', vi.fn(async () => answer()));
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it('asks every three seconds, not while paused, and at once when resumed', async () => {
    render(<LiveVotingBoardModal agendaId={3} onClose={() => {}} />);
    await wait(100);
    expect(asked()).toBe(1);
    await wait(6000);
    expect(asked()).toBe(3);
    fireEvent.click(screen.getByRole('button', { name: 'Pause Auto-Update' }));
    await wait(9000);
    expect(asked()).toBe(3);
    fireEvent.click(screen.getByRole('button', { name: 'Resume Auto-Update' }));
    await wait(100);
    expect(asked()).toBe(4);
    await wait(3000);
    expect(asked()).toBe(5);
  });

  it('keeps the same alert while it tries again, and drops it when the board is back', async () => {
    const works = answer;
    answer = () => jsonResponse({ detail: 'Board offline' }, 500);
    render(<LiveVotingBoardModal agendaId={3} onClose={() => {}} />);
    await wait(100);
    const alert = screen.getByText('Board offline');
    let finish;
    answer = () => new Promise((resolve) => { finish = () => resolve(works()); });
    await wait(3000);
    expect(asked()).toBe(2);
    expect(screen.getByText('Board offline')).toBe(alert);
    await act(async () => { finish(); await vi.advanceTimersByTimeAsync(100); });
    expect(screen.getByText('Roll call')).toBeInTheDocument();
    expect(screen.queryByText('Board offline')).toBeNull();
  });
});

describe('announcements', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
    document.title = '';
  });

  it('announces the next item and each vote on the voting board', async () => {
    let board = { active_item: { position: 1, title: 'Roll call', minutes_roll_call: [] } };
    stubFetch({ '/api/agendas/public/3/live-board': () => reply(board) });
    render(<LiveVotingBoardModal agendaId={3} onClose={() => {}} />);
    const region = screen.getByTestId('board-announcement');
    await screen.findByText('Roll call');
    expect(region).toHaveTextContent('');
    board = { active_item: { position: 2, title: 'Budget', minutes_roll_call: [] } };
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Refresh' })); });
    await waitFor(() => expect(region).toHaveTextContent('Now on item 2: Budget.'));
    board = { active_item: { position: 2, title: 'Budget', minutes_roll_call: [{ member: 'Ng', vote: 'aye' }] } };
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Refresh' })); });
    await waitFor(() => expect(region).toHaveTextContent('Ng voted aye.'));
  });
});
