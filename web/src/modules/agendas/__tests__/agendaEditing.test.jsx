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
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import AgendaDetailPage from '../AgendaDetailPage.jsx';
import AgendaMinutesTab from '../AgendaMinutesTab.jsx';
import LiveMeetingTab from '../LiveMeetingTab.jsx';

const mockApi = vi.fn();
const toast = vi.fn();

vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (...args) => mockApi(...args),
}));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => toast }));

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
  if (key === 'GET /api/agendas/council-members') return { members: ['Lee', 'Patel', 'Ruiz'] };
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
  toast.mockReset();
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

const card = (title) => screen.getByRole('heading', { name: title }).closest('.card');
const fill = (label, value, scope = screen) => fireEvent.change(scope.getByLabelText(label), { target: { value } });

describe('live clerk console', () => {
  it('saves only the changed fields to the item', async () => {
    render(<Harness>{(props) => <LiveMeetingTab {...props} />}</Harness>);
    fireEvent.click(await screen.findByRole('button', { name: 'Lee: vote aye' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save Vote & Action' }));
    await waitFor(() => expect(sent('PATCH')).toEqual([
      ['/api/agendas/10/items/1', { minutes_roll_call: [{ member: 'Lee', vote: 'aye' }], minutes_vote: '1-0' }],
    ]));
  });

  it('lists the whole roster when only some votes are recorded', async () => {
    agenda.items[0].minutes_roll_call = [{ member: 'Patel', vote: 'nay' }];
    render(<Harness>{(props) => <LiveMeetingTab {...props} />}</Harness>);
    expect(await screen.findByRole('button', { name: 'Lee: vote aye' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Ruiz: vote aye' })).toBeInTheDocument();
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

  it('reports a failed broadcast instead of showing it as on', async () => {
    routes['PATCH /api/agendas/10/live-board'] = () => { throw new Error('Offline'); };
    render(<Harness>{(props) => <LiveMeetingTab {...props} />}</Harness>);
    fireEvent.click(screen.getByRole('button', { name: 'Broadcast Board' }));
    expect(await screen.findByText(/Live Voting Board: Offline/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Broadcast Board' })).toBeEnabled();
  });
});

describe('minutes tab', () => {
  const press = (title, name, index) => fireEvent.click(within(card(title)).getAllByRole('button', { name })[index]);

  it('recalculates the outcome with every vote until the clerk types one', async () => {
    render(<Harness>{(props) => <AgendaMinutesTab {...props} />}</Harness>);
    await screen.findAllByText('Ruiz');
    const first = within(card('1. Item 1'));
    press('1. Item 1', /^Aye:/, 0);
    expect(first.getByLabelText('Action Taken')).toHaveValue('Passed');
    press('1. Item 1', /^Nay:/, 1);
    press('1. Item 1', /^Nay:/, 2);
    expect(first.getByLabelText('Action Taken')).toHaveValue('Failed');
    expect(first.getByLabelText('Vote Tally')).toHaveValue('1-2');
    fill('Action Taken', 'Tabled', first);
    press('1. Item 1', /^Aye:/, 1);
    expect(first.getByLabelText('Action Taken')).toHaveValue('Tabled');
  });

  it('clears the tally and outcome when every vote is removed', async () => {
    agenda.items[0] = item(1, {
      minutes_roll_call: [{ member: 'Lee', vote: 'aye' }], minutes_vote: '1-0', minutes_action: 'Passed',
    });
    render(<Harness>{(props) => <AgendaMinutesTab {...props} />}</Harness>);
    await screen.findAllByText('Ruiz');
    press('1. Item 1', /^Aye:/, 0);
    fireEvent.click(within(card('1. Item 1')).getByRole('button', { name: /^Save Item Minutes:/ }));
    await waitFor(() => expect(sent('PATCH')).toEqual([
      ['/api/agendas/10/items/1', { minutes_roll_call: [], minutes_vote: '', minutes_action: '' }],
    ]));
  });

  it('saving one item keeps unsaved text in the others and confirms the save', async () => {
    render(<Harness>{(props) => <AgendaMinutesTab {...props} />}</Harness>);
    fill('Motion By', 'Lee', within(card('1. Item 1')));
    fill('Motion By', 'Patel', within(card('2. Item 2')));
    fill(/Attendance/, 'Present: all');
    fireEvent.click(within(card('1. Item 1')).getByRole('button', { name: /^Save Item Minutes:/ }));
    expect(await within(card('1. Item 1')).findByText('Saved.')).toBeInTheDocument();
    expect(within(card('2. Item 2')).getByLabelText('Motion By')).toHaveValue('Patel');
    expect(screen.getByLabelText(/Attendance/)).toHaveValue('Present: all');
    fireEvent.click(screen.getByRole('button', { name: /Save Attendance/ }));
    await waitFor(() => expect(screen.getAllByText('Saved.')).toHaveLength(2));
    expect(sent('PATCH')[1]).toEqual(['/api/agendas/10', { minutes_attendance: 'Present: all' }]);
  });

  it('saves typed notes before generating a draft', async () => {
    routes['POST /api/agendas/10/generate-minutes-draft'] = () => ({ ...agenda, minutes_notes: `${agenda.minutes_notes}\nDRAFT` });
    render(<Harness>{(props) => <AgendaMinutesTab {...props} />}</Harness>);
    fill(/General Meeting Notes/, 'Called to order at 6:30 PM');
    fireEvent.click(screen.getByRole('button', { name: /Auto-Generate/ }));
    await waitFor(() => expect(screen.getByLabelText(/General Meeting Notes/)).toHaveValue('Called to order at 6:30 PM\nDRAFT'));
  });
});

describe('agenda page', () => {
  const open = async () => {
    render(<AgendaDetailPage agendaId={10} onNavigate={vi.fn()} />);
    await screen.findByLabelText('Meeting Date (required)');
  };

  it('lists public comments and asks before deleting one', async () => {
    routes['GET /api/agendas/10/comments'] = () => [{ id: 5, author_name: 'Resident A', body: 'Please fix it', status: 'approved' }];
    await open();
    expect(await screen.findByText('Please fix it')).toBeInTheDocument();
    window.confirm.mockReturnValue(false);
    fireEvent.click(screen.getByRole('button', { name: /Delete comment by/ }));
    await waitFor(() => expect(window.confirm).toHaveBeenCalled());
    expect(sent('DELETE')).toEqual([]);
    window.confirm.mockReturnValue(true);
    fireEvent.click(screen.getByRole('button', { name: /Delete comment by/ }));
    await waitFor(() => expect(sent('DELETE')[0][0]).toBe('/api/agendas/10/comments/5'));
  });

  it('shows a comment load failure with a retry', async () => {
    routes['GET /api/agendas/10/comments'] = () => { throw new Error('Comments offline'); };
    await open();
    const alert = (await screen.findByText('Comments offline')).closest('[role="alert"]');
    delete routes['GET /api/agendas/10/comments'];
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText(/No online public comments/)).toBeInTheDocument();
  });

  it('keeps an unreadable stored time and sends only what changed', async () => {
    agenda.meeting_time = 'after the workshop';
    agenda.body = 'Retired Board';
    await open();
    expect(screen.getByText(/after the workshop/)).toBeInTheDocument();
    fill('Meeting Date (required)', '2099-02-01');
    fireEvent.click(screen.getByRole('button', { name: 'Save Details' }));
    await screen.findByText('Saved.');
    expect(sent('PATCH')).toEqual([['/api/agendas/10', { meeting_date: '2099-02-01' }]]);
  });

  it('keeps unsaved details when something else on the agenda is saved', async () => {
    await open();
    fill('Meeting Date (required)', '2099-02-01');
    fireEvent.change(screen.getAllByLabelText(/^Revision status:/)[0], { target: { value: 'revised' } });
    await waitFor(() => expect(sent('PATCH')).toHaveLength(1));
    expect(screen.getByLabelText('Meeting Date (required)')).toHaveValue('2099-02-01');
  });

  it('shows why the agenda did not load', async () => {
    routes['GET /api/agendas/10'] = () => { throw new Error('Server busy'); };
    render(<AgendaDetailPage agendaId={10} onNavigate={vi.fn()} />);
    expect(await screen.findByText('Server busy')).toBeInTheDocument();
  });

  it('gives the forms of each item their own field ids', async () => {
    await open();
    const ids = [...document.querySelectorAll('[id]')].map((el) => el.id);
    expect(ids.filter((id, i) => ids.indexOf(id) !== i)).toEqual([]);
  });

  it('names the files that failed and keeps the ones that uploaded', async () => {
    routes['POST /api/agendas/10/items/1/documents'] = ({ body }) => {
      if (body.get('file').name === 'bad.exe') throw new Error('Type not allowed');
      return { ...agenda, items: [item(1, { documents: [{ id: 9, position: 1, title: 'Good doc', filename: 'good.txt', size_bytes: 1, doc_type: 'TXT' }] }), item(2)] };
    };
    await open();
    const files = [new File(['x'], 'good.txt'), new File(['x'], 'bad.exe'), new File(['x'], 'also.txt')];
    fireEvent.drop(document.querySelector('.item-card'), { dataTransfer: { files, types: ['Files'] } });
    expect(await screen.findByText(/Uploaded 2 of 3 files\. Not uploaded: "bad\.exe": Type not allowed/)).toBeInTheDocument();
    expect(screen.getByText('Good doc')).toBeInTheDocument();
  });

  it('adds an item once when the form is submitted twice', async () => {
    routes['POST /api/agendas/10/items'] = () => agenda;
    await open();
    fill('Item Title (required)', 'New item');
    const form = screen.getByLabelText('Item Title (required)').closest('form');
    fireEvent.submit(form);
    fireEvent.submit(form);
    await waitFor(() => expect(screen.getByLabelText('Item Title (required)')).toHaveValue(''));
    expect(sent('POST')).toHaveLength(1);
  });
});
