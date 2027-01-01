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
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useApi } from '../../../core/useApi.js';
import AgendaMinutesTab from '../AgendaMinutesTab.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

describe('drafting, uploading and approving', () => {
  const baseAgenda = {
    id: 10,
    title: 'City Council Regular Meeting',
    minutes_attendance: '',
    minutes_notes: '',
    minutes_status: 'draft',
    has_uploaded_minutes: false,
    uploaded_minutes_name: '',
    items: [
      {
        id: 101,
        title: 'Approve Street Paving Contract',
        section: 'New Business',
        minutes_action: '',
        minutes_motion_by: '',
        minutes_second_by: '',
        minutes_vote: '',
        minutes_notes: '',
        minutes_roll_call: [],
        ordinance_number: '',
      },
    ],
  };

  beforeEach(() => {
    mockApi.mockReset();
    global.confirm = vi.fn(() => true);
  });

  it('supports recording attendance, auto-generating draft, approving minutes, and item votes', async () => {
    const onAgendaUpdated = vi.fn();
    mockApi.mockImplementation(async (path, opts) => {
      if (path.startsWith('/api/agendas/council-members')) {
        return { members: ['Mayor Lee', 'Member Patel'] };
      }
      if (path === '/api/agendas/10/generate-minutes-draft') {
        return { ...baseAgenda, minutes_notes: 'DRAFT MINUTES — City Council Regular Meeting', minutes_status: 'draft' };
      }
      if (path === '/api/agendas/10' && opts?.method === 'PATCH') {
        const body = JSON.parse(opts.body);
        return { ...baseAgenda, ...body };
      }
      if (path === '/api/agendas/10/items/101' && opts?.method === 'PATCH') {
        const body = JSON.parse(opts.body);
        return {
          ...baseAgenda,
          items: [{ ...baseAgenda.items[0], ...body }],
        };
      }
      return {};
    });

    render(<AgendaMinutesTab agenda={baseAgenda} onAgendaUpdated={onAgendaUpdated} />);

    await waitFor(() => {
      expect(screen.getByText('Mayor Lee')).toBeInTheDocument();
    });

    // 1. Auto-generate draft minutes
    fireEvent.click(screen.getByRole('button', { name: /Auto-Generate Draft Minutes/i }));
    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/agendas/10/generate-minutes-draft', { method: 'POST' });
    });

    // 2. Record attendance and approve minutes
    fireEvent.change(screen.getByLabelText(/Attendance \/ Roll Call/i), {
      target: { value: 'Present: Mayor Lee, Member Patel' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Approve Minutes' }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/agendas/10', expect.objectContaining({
        method: 'PATCH',
      }));
    });

    // 3. Record roll-call vote on item and save item minutes
    const ayeButtons = screen.getAllByRole('button', { name: /^Aye:/ });
    fireEvent.click(ayeButtons[0]);
    fireEvent.click(ayeButtons[1]);
    fireEvent.click(screen.getByRole('button', { name: /Save Item Minutes/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/agendas/10/items/101', expect.objectContaining({
        method: 'PATCH',
      }));
    });
  });

  it('supports uploading a pre-made minutes PDF and reverting to generated minutes', async () => {
    const AgendaOnScreen = () => { useApi('/api/agendas/10'); return null; };
    const agendaAsked = () => mockApi.mock.calls.filter(([path, opts]) => path === '/api/agendas/10' && !opts?.method).length;
    mockApi.mockImplementation(async (path, opts) => {
      if (path.startsWith('/api/agendas/council-members')) return { members: [] };
      if (path === '/api/agendas/10/minutes-pdf' && opts?.method === 'DELETE') {
        return { has_uploaded_minutes: false, uploaded_minutes_name: '' };
      }
      return {};
    });
    const { rerender } = render(
      <><AgendaOnScreen /><AgendaMinutesTab agenda={baseAgenda} onAgendaUpdated={vi.fn()} /></>,
    );

    await act(async () => {}); // the agenda is here

    const fileInput = document.querySelector('input[type="file"]');
    const pdfFile = new File(['%PDF-1.4\n'], 'signed_minutes.pdf', { type: 'application/pdf' });
    fireEvent.change(fileInput, { target: { files: [pdfFile] } });

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/agendas/10/minutes-pdf',
        expect.objectContaining({ method: 'POST', body: expect.any(FormData) }),
      );
      expect(agendaAsked()).toBe(2);
    });

    // Re-render with uploaded minutes active and revert
    rerender(
      <>
        <AgendaOnScreen />
        <AgendaMinutesTab
          agenda={{ ...baseAgenda, has_uploaded_minutes: true, uploaded_minutes_name: 'signed_minutes.pdf' }}
          onAgendaUpdated={vi.fn()}
        />
      </>,
    );
    expect(screen.getByText('Pre-Made Minutes PDF')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Revert to Generated Minutes/i }));
    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/agendas/10/minutes-pdf', { method: 'DELETE' });
      expect(agendaAsked()).toBe(3);
    });
  });

  it('sends draft minutes to a subsequent agenda for approval', async () => {
    const onNavigate = vi.fn();
    let refusal = 'That agenda is published.';
    mockApi.mockImplementation(async (path, opts) => {
      if (path.startsWith('/api/agendas/council-members')) return { members: [] };
      if (/^\/api\/agendas(\?|$)/.test(path)) {
        return [
          { id: 10, title: 'City Council Regular Meeting', meeting_date: '2026-08-12' },
          { id: 12, title: 'Published Meeting', meeting_date: '2026-08-19', finalized_at: '2026-08-15T12:00:00Z' },
          { id: 11, title: 'Next Council Meeting', meeting_date: '2026-09-09', status: 'In-Progress Agendas' },
        ];
      }
      if (path === '/api/agendas/preferences') return { sections: ['Call to Order', 'Consent Agenda'] };
      if (path === '/api/agendas/10/minutes/send-for-approval' && opts?.method === 'POST') {
        if (refusal) throw new Error(refusal);
        return {
          ok: true,
          target_agenda_id: 11,
          target_agenda_title: 'Next Council Meeting',
          item_id: 55,
          item_title: 'Approve Minutes — City Council Regular Meeting (2026-08-12)',
        };
      }
      return {};
    });

    render(
      <AgendaMinutesTab agenda={baseAgenda} onAgendaUpdated={vi.fn()} onNavigate={onNavigate} />,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Send to Agenda for Approval' }));

    await waitFor(() => {
      expect(screen.getByRole('dialog', { name: 'Send Minutes to Agenda for Approval' })).toBeInTheDocument();
      expect([...screen.getByLabelText('Target Agenda (required)').options].map((o) => o.value)).toEqual(['11']); // a finalized one takes no item
      expect(screen.getByRole('button', { name: 'Add to Agenda' })).not.toBeDisabled();
    });

    fireEvent.change(screen.getByLabelText('Recommended Motion'), { target: { value: 'Approve them' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add to Agenda' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That agenda is published.');
    expect(screen.getByLabelText('Recommended Motion')).toHaveValue('Approve them');

    refusal = '';
    fireEvent.click(screen.getByRole('button', { name: 'Add to Agenda' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    const bodies = mockApi.mock.calls.filter(([, opts]) => opts?.method === 'POST').map(([, opts]) => JSON.parse(opts.body));
    expect(bodies[1]).toMatchObject({ target_agenda_id: 11, section: 'Consent Agenda', recommended_motion: 'Approve them' });

    const openLink = await screen.findByRole('button', { name: /Open Target Agenda/i });
    fireEvent.click(openLink);
    expect(onNavigate).toHaveBeenCalledWith('#agendas/11');
  });
});

describe('votes and unsaved notes', () => {
  const sent = (method) => mockApi.mock.calls
    .filter(([, opts]) => opts?.method === method)
    .map(([path, opts]) => [path, typeof opts.body === 'string' ? JSON.parse(opts.body) : opts.body]);
  const sentOpened = () => mockApi.mock.calls.filter(([, opts]) => opts?.method === 'PATCH').map(([, opts]) => opts.opened);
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

  const card = (title) => screen.getByRole('heading', { name: title }).closest('.card');
  const fill = (label, value, scope = screen) => fireEvent.change(scope.getByLabelText(label), { target: { value } });

  const press = (title, name, index) => fireEvent.click(within(card(title)).getAllByRole('button', { name })[index]);

  it('fills in the attendance, and gives everyone who was there an aye', async () => {
    render(<Harness>{(props) => <AgendaMinutesTab {...props} />}</Harness>);
    fireEvent.click(await screen.findByRole('button', { name: 'Everyone Present' }));
    expect(screen.getByLabelText(/^Attendance/)).toHaveValue('Present: Lee, Patel, Ruiz. Absent: none.');
    expect(screen.queryByRole('button', { name: 'Everyone Present' })).not.toBeInTheDocument();
    expect(screen.getByLabelText(/^Attendance/)).toHaveFocus();
    fill(/^Attendance/, 'Present: Lee, Patel. Absent: Ruiz.');
    fireEvent.click(screen.getByRole('button', { name: 'All Ayes: item 1' }));
    const first = within(card('1. Item 1'));
    expect(first.getByRole('button', { name: 'Aye: Lee, item 1' })).toHaveAttribute('aria-pressed', 'true');
    expect(first.getByRole('button', { name: 'Absent: Ruiz, item 1' })).toHaveAttribute('aria-pressed', 'true');
    expect(first.getByLabelText('Vote Tally')).toHaveValue('2-0 · 1 Absent');
    expect(first.getByLabelText('Action Taken')).toHaveValue('Passed');
  });

  describe('saving by itself', () => {
    beforeEach(() => { vi.useFakeTimers({ shouldAdvanceTime: true }); });
    afterEach(() => { vi.useRealTimers(); });
    const show = async () => {
      render(<Harness>{(props) => <AgendaMinutesTab {...props} />}</Harness>);
      await screen.findAllByText('Ruiz');
    };
    const pause = () => act(() => vi.advanceTimersByTimeAsync(1600));

    it('saves a draft after a pause, but not in the middle of a sentence', async () => {
      await show();
      fill(/^Attendance/, 'Present: Lee ');
      await pause();
      expect(sent('PATCH')).toEqual([]);
      fill(/^Attendance/, 'Present: Lee');
      await pause();
      expect(sent('PATCH')).toEqual([['/api/agendas/10', { minutes_attendance: 'Present: Lee' }]]);
      await pause();
      expect(sent('PATCH')).toHaveLength(1);
    });

    it('saves an item when the clerk leaves it', async () => {
      await show();
      const notes = within(card('1. Item 1')).getByLabelText('Minutes / Discussion Notes');
      fireEvent.change(notes, { target: { value: 'Talked it over ' } });
      fireEvent.blur(notes, { relatedTarget: document.body });
      await waitFor(() => expect(sent('PATCH')).toEqual([['/api/agendas/10/items/1', { minutes_notes: 'Talked it over' }]]));
    });

    it('does not send again what was refused', async () => {
      routes['PATCH /api/agendas/10'] = () => { throw new Error('Too long'); };
      await show();
      fill(/^Attendance/, 'Present: Lee');
      await pause();
      expect(await screen.findByText('Too long')).toBeInTheDocument();
      await pause();
      expect(sent('PATCH')).toHaveLength(1);
    });

    it.each([
      ['the attendance', 'PATCH /api/agendas/10', () => screen.getByLabelText(/^Attendance/)],
      ['an item', 'PATCH /api/agendas/10/items/1', () => within(card('1. Item 1')).getByLabelText('Minutes / Discussion Notes')],
    ])('says that %s was refused, and leaves the clerk where they type', async (_name, address, field) => {
      routes[address] = () => { throw new Error('Too long'); };
      await show();
      field().focus();
      fireEvent.change(field(), { target: { value: 'Present: Lee' } });
      await pause();
      expect(await screen.findByRole('alert')).toHaveTextContent('Too long');
      await pause();
      expect(document.activeElement).toBe(field());
    });

    it.each([/Save Attendance/, 'Auto-Generate Draft Minutes'])('leaves the clerk at the refusal of a press on %s, and does not send it again', async (name) => {
      routes['PATCH /api/agendas/10'] = () => { throw new Error('Too long'); };
      await show();
      fill(/^Attendance/, 'Present: Lee');
      fireEvent.click(screen.getByRole('button', { name }));
      await waitFor(() => expect(screen.getByRole('alert')).toHaveFocus());
      await pause();
      await pause();
      expect(document.activeElement).toBe(screen.getByRole('alert'));
      expect(sent('PATCH')).toHaveLength(1);
    });

    it('takes the clerk to the refusal of a pressed Save, also after one that came by itself', async () => {
      routes['PATCH /api/agendas/10'] = () => { throw new Error('Too long'); };
      await show();
      const field = screen.getByLabelText(/^Attendance/);
      field.focus();
      fireEvent.change(field, { target: { value: 'Present: Lee' } });
      await pause();
      await pause();
      expect(document.activeElement).toBe(field);
      fireEvent.click(screen.getByRole('button', { name: /Save Attendance/ }));
      await pause();
      await pause();
      await waitFor(() => expect(screen.getByRole('alert')).toHaveFocus());
      expect(field).toHaveValue('Present: Lee');
    });

    it('leaves approved minutes alone until a button is pressed', async () => {
      agenda.minutes_status = 'approved';
      await show();
      fill(/^Attendance/, 'Present: Lee');
      await pause();
      expect(sent('PATCH')).toEqual([]);
      fireEvent.click(screen.getByRole('button', { name: 'Back to Draft' }));
      await waitFor(() => expect(sent('PATCH')).toEqual([['/api/agendas/10', { minutes_attendance: 'Present: Lee', minutes_status: 'draft' }]]));
    });
  });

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
      ['/api/agendas/10/items/1', {
        minutes_roll_call: [], minutes_vote: '', minutes_action: '',
      }],
    ]));
    expect(sentOpened()).toMatchObject([{ minutes_roll_call: [{ member: 'Lee', vote: 'aye' }], minutes_vote: '1-0', minutes_action: 'Passed' }]);
  });

  it('says what an item held when the clerk began, even after a later copy of the agenda arrives', async () => {
    render(<Harness>{(props) => <AgendaMinutesTab {...props} />}</Harness>);
    await screen.findAllByText('Ruiz');
    const first = within(card('1. Item 1'));
    fill('Motion By', 'Lee', first);
    // Another clerk records item 1; saving item 2 brings back the agenda with their entry.
    agenda.items[0] = item(1, { minutes_motion_by: 'Ruiz' });
    fill('Motion By', 'Patel', within(card('2. Item 2')));
    fireEvent.click(screen.getByRole('button', { name: 'Save Item Minutes: item 2' }));
    await waitFor(() => expect(sent('PATCH')).toHaveLength(1));
    await waitFor(() => expect(within(card('2. Item 2')).getByText('Saved.')).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: 'Save Item Minutes: item 1' }));
    await waitFor(() => expect(sent('PATCH')[1]).toEqual(
      ['/api/agendas/10/items/1', { minutes_motion_by: 'Lee' }],
    ));
    expect(sentOpened()[1]).toMatchObject({ minutes_motion_by: '' });
  });

  const spoken = () => document.getElementById('cd-announcer-polite');
  // "Saved." is also in the screen reader region once the attendance is saved.
  const onPage = { ignore: 'script, style, [data-announcer] > *' };

  it('saving one item keeps unsaved text in the others and confirms the save', async () => {
    render(<Harness>{(props) => <AgendaMinutesTab {...props} />}</Harness>);
    fill('Motion By', 'Lee', within(card('1. Item 1')));
    fill('Motion By', 'Patel', within(card('2. Item 2')));
    fill(/Attendance/, 'Present: all');
    fireEvent.click(within(card('1. Item 1')).getByRole('button', { name: /^Save Item Minutes:/ }));
    expect(await within(card('1. Item 1')).findByText('Saved.')).toBeInTheDocument();
    await waitFor(() => expect(spoken()).toHaveTextContent('Minutes saved for item 1'));
    expect(within(card('2. Item 2')).getByLabelText('Motion By')).toHaveValue('Patel');
    expect(screen.getByLabelText(/Attendance/)).toHaveValue('Present: all');
    fireEvent.click(screen.getByRole('button', { name: /Save Attendance/ }));
    await waitFor(() => expect(screen.getAllByText('Saved.', onPage)).toHaveLength(2));
    await waitFor(() => expect(spoken()).toHaveTextContent('Saved.'));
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
