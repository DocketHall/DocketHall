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

import React, { useState } from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { todayIso } from '../../../core/api.js';
import { hasUnsavedChanges } from '../../../core/unsavedChanges.js';
import LiveMeetingTab from '../LiveMeetingTab.jsx';
import { ToastProvider } from '../../../core/toast.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

describe('items and speaker timer', () => {
  const sampleAgenda = {
    id: 42,
    title: 'Regular City Council Meeting',
    items: [
      { id: 1, title: 'Call to Order', item_type: 'procedural', description: '' },
      { id: 2, title: 'Approve Consent Calendar', item_type: 'action', description: 'Routine items' },
    ],
  };

  beforeEach(() => {
    mockApi.mockReset();
    mockApi.mockResolvedValue([]);
  });

  it('renders current agenda item and advances to next item', async () => {
    render(<LiveMeetingTab agenda={sampleAgenda} onAgendaUpdated={vi.fn()} onSwitchTab={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText('Call to Order')).toBeInTheDocument();
    });

    const nextBtn = screen.getByRole('button', { name: /^Next Item/i });
    fireEvent.click(nextBtn);

    expect(screen.getByRole('heading', { name: /Approve Consent Calendar/i })).toBeInTheDocument();
  });

  it('renders 3-minute public comment speaker timer controls', async () => {
    render(<LiveMeetingTab agenda={sampleAgenda} onAgendaUpdated={vi.fn()} onSwitchTab={vi.fn()} />);
    await waitFor(() => {
      expect(screen.getByText('03:00')).toBeInTheDocument();
    });
  });
});

describe('live clerk console', () => {
  const sent = (method) => mockApi.mock.calls
    .filter(([, opts]) => opts?.method === method)
    .map(([path, opts]) => [path, typeof opts.body === 'string' ? JSON.parse(opts.body) : opts.body]);
  const item = (id, fields = {}) => ({
    id, position: id, title: `Item ${id}`, section: '', documents: [], minutes_action: '', minutes_motion_by: '',
    minutes_second_by: '', minutes_vote: '', minutes_notes: '', minutes_roll_call: [], ordinance_number: '', ...fields,
  });
  let agenda;
  let routes;

  /** Minimal server: PATCH merges into the agenda and returns a new copy of it. */
  function handle(path, opts = {}) {
    const key = `${opts.method || 'GET'} ${path}`;
    if (key in routes) return routes[key](opts);
    if (key === 'GET /api/agendas/council-members?body=City%20Council') return { members: ['Lee', 'Patel', 'Ruiz'] };
    if (key === 'GET /api/agendas/preferences') {
      return {
        bodies: ['City Council'], sections: [], posting_notice_hours: 72, meeting_time: '18:00',
        categories: [{ name: 'In-Progress Agendas', warn_on_leave: false }, { name: 'Finalized Agendas', warn_on_leave: true }],
      };
    }
    if (key === 'GET /api/agendas/10') return agenda;
    if (opts.method === 'PATCH') {
      const body = JSON.parse(opts.body);
      const itemId = path.match(/items\/(\d+)$/)?.[1];
      agenda = itemId
        ? { ...agenda, items: agenda.items.map((i) => (i.id === Number(itemId) ? { ...i, ...body } : { ...i })) }
        : { ...agenda, ...body, items: agenda.items.map((i) => ({ ...i })) };
      return path.endsWith('/live-board') ? body : agenda;
    }
    return [];
  }

  function Harness({ children }) {
    const [current, setCurrent] = useState(agenda);
    const [shown, setShown] = useState(true);
    return (
      <>
        <button type="button" onClick={() => setShown(!shown)}>switch tab</button>
        {shown && children({ agenda: current, onAgendaUpdated: setCurrent, onSwitchTab: vi.fn() })}
      </>
    );
  }

  beforeEach(() => {
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts) => handle(path, opts));
    routes = {};
    window.confirm = vi.fn(() => true);
    agenda = {
      id: 10, title: 'Regular Meeting', body: 'City Council', meeting_date: '2099-01-05', meeting_time: '18:00',
      status: 'In-Progress Agendas', minutes_attendance: '', minutes_notes: '', minutes_status: 'draft',
      activity_log: [], items: [item(1), item(2)],
    };
  });

  const fill = (label, value, scope = screen) => fireEvent.change(scope.getByLabelText(label), { target: { value } });

  it('saves only the changed fields to the item', async () => {
    agenda.minutes_notes = 'Meeting called to order at 6:00 PM.';
    render(<Harness>{(props) => <LiveMeetingTab {...props} />}</Harness>);
    fireEvent.click(await screen.findByRole('button', { name: 'Lee: vote aye' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save Vote & Action' }));
    await waitFor(() => expect(sent('PATCH')).toEqual([
      ['/api/agendas/10/items/1', {
        minutes_roll_call: [{ member: 'Lee', vote: 'aye' }], minutes_vote: '1-0',
      }],
    ]));
    expect(mockApi.mock.calls.find(([, o]) => o?.method === 'PATCH')[1].opened).toEqual({ minutes_roll_call: [], minutes_vote: '' });
  });

  it('counts votes made only with buttons as unsaved until they are saved', async () => {
    agenda.minutes_notes = 'Meeting called to order at 6:00 PM.';
    render(<Harness>{(props) => <LiveMeetingTab {...props} />}</Harness>);
    const vote = await screen.findByRole('button', { name: 'Lee: vote aye' });
    expect(hasUnsavedChanges()).toBe(false);
    fireEvent.click(vote);
    expect(hasUnsavedChanges('/app/agendas')).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Save Vote & Action' }));
    await waitFor(() => expect(hasUnsavedChanges()).toBe(false));
  });

  it('saves no vote before the meeting is called to order', async () => {
    render(<Harness>{(props) => <LiveMeetingTab {...props} />}</Harness>);
    fireEvent.click(await screen.findByRole('button', { name: 'Lee: vote aye' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save Vote & Action' }));
    expect(await screen.findByText(/Select Call to Order before recording/)).toBeInTheDocument();
    expect(sent('PATCH')).toEqual([]);
  });

  it('asks before a meeting of another day is called to order', async () => {
    window.confirm.mockReturnValueOnce(false);
    render(<Harness>{(props) => <LiveMeetingTab {...props} />}</Harness>);
    const call = await screen.findByRole('button', { name: 'Call to Order' });
    fireEvent.click(call);
    await waitFor(() => expect(window.confirm).toHaveBeenCalledTimes(1));
    expect(window.confirm.mock.calls[0][0]).toContain('This meeting is set for 5 Jan 2099, not today.');
    await waitFor(() => expect(call).not.toBeDisabled());
    expect(sent('PATCH')).toEqual([]);
    fireEvent.click(call);
    await waitFor(() => expect(agenda.minutes_notes).toMatch(/called to order/));
  });

  it("calls today's meeting to order without asking", async () => {
    agenda.meeting_date = todayIso();
    render(<Harness>{(props) => <LiveMeetingTab {...props} />}</Harness>);
    fireEvent.click(await screen.findByRole('button', { name: 'Call to Order' }));
    await waitFor(() => expect(agenda.minutes_notes).toMatch(/called to order/));
    expect(window.confirm).not.toHaveBeenCalled();
  });

  it('lists the whole roster when only some votes are recorded', async () => {
    agenda.items[0].minutes_roll_call = [{ member: 'Patel', vote: 'nay' }];
    render(<Harness>{(props) => <LiveMeetingTab {...props} />}</Harness>);
    expect(await screen.findByRole('button', { name: 'Lee: vote aye' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Ruiz: vote aye' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 4, name: 'Roll-Call Vote' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Patel: vote nay' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('keeps unsaved notes when the agenda is updated and when stepping between items', async () => {
    render(<Harness>{(props) => <LiveMeetingTab {...props} />}</Harness>);
    fill(/Item Discussion/, 'Unsaved note');
    fireEvent.click(screen.getByRole('button', { name: 'Call to Order' }));
    await waitFor(() => expect(agenda.minutes_notes).toMatch(/called to order/));
    expect(screen.getByLabelText(/Item Discussion/)).toHaveValue('Unsaved note');
    fireEvent.click(screen.getByRole('button', { name: /^Next Item/ }));
    expect(screen.getByLabelText(/Item Discussion/)).toHaveValue('');
    fireEvent.click(screen.getByRole('button', { name: /Prev Item/ }));
    expect(screen.getByLabelText(/Item Discussion/)).toHaveValue('Unsaved note');
  });

  it('still shows the broadcast as on, at the same item, after leaving the tab', async () => {
    render(<Harness>{(props) => <LiveMeetingTab {...props} />}</Harness>);
    fireEvent.click(screen.getByRole('button', { name: /^Next Item/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Broadcast Board' }));
    await screen.findByRole('button', { name: /Live Board On/ });
    fireEvent.click(screen.getByRole('button', { name: 'switch tab' }));
    fireEvent.click(screen.getByRole('button', { name: 'switch tab' }));
    expect(await screen.findByRole('button', { name: /Live Board On/ })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /Item 2/ })).toBeInTheDocument();
  });

  it.each([
    ['In-Progress Agendas', 'Live Board is on, but residents see nothing until the agenda is finalized'],
    ['Finalized Agendas', 'Live Voting Board is broadcasting'],
  ])('says who can see the board when it is turned on for an agenda in %s', async (status, words) => {
    agenda.status = status;
    render(<ToastProvider><Harness>{(props) => <LiveMeetingTab {...props} />}</Harness></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Broadcast Board' }));
    expect((await screen.findAllByText(words)).length).toBeGreaterThan(0);
  });

  it('adjourns only a meeting that has been called to order', async () => {
    render(<Harness>{(props) => <LiveMeetingTab {...props} />}</Harness>);
    const adjourn = await screen.findByRole('button', { name: 'Adjourn' });
    expect(adjourn).toHaveAttribute('aria-disabled', 'true');
    expect(adjourn).toHaveAccessibleDescription('Call the meeting to order before adjourning.');
    fireEvent.click(adjourn);
    expect(sent('PATCH')).toEqual([]);
    fireEvent.click(screen.getByRole('button', { name: 'Call to Order' }));
    await waitFor(() => expect(adjourn).not.toHaveAttribute('aria-disabled'));
    fireEvent.click(adjourn);
    await waitFor(() => expect(agenda.minutes_notes).toMatch(/called to order[\s\S]*adjourned/));
  });

  it('says that the voting board needs a finalized agenda, and opens it once it is', async () => {
    const view = render(<Harness>{(props) => <LiveMeetingTab {...props} />}</Harness>);
    const open = await screen.findByRole('button', { name: 'Open Voting Board' });
    expect(open).toHaveAttribute('aria-disabled', 'true');
    expect(open).toHaveAccessibleDescription(/once the agenda is finalized/);
    fireEvent.click(open);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    view.unmount();

    agenda.status = 'Finalized Agendas';
    vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { headers: { 'Content-Type': 'application/json' } })));
    render(<Harness>{(props) => <LiveMeetingTab {...props} />}</Harness>);
    const enabled = await screen.findByRole('button', { name: 'Open Voting Board' });
    expect(enabled).not.toHaveAttribute('aria-disabled');
    fireEvent.click(enabled);
    expect(await screen.findByRole('dialog')).toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it('reports a failed broadcast instead of showing it as on', async () => {
    routes['PATCH /api/agendas/10/live-board'] = () => { throw new Error('Offline'); };
    render(<Harness>{(props) => <LiveMeetingTab {...props} />}</Harness>);
    fireEvent.click(screen.getByRole('button', { name: 'Broadcast Board' }));
    expect(await screen.findByText(/Live Voting Board: Offline/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Broadcast Board' })).toBeEnabled();
  });
});
