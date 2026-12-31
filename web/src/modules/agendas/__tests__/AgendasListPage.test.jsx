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
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { expectNumbersToMatchRows } from '../../../test/filters.js';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { ApiError } from '../../../core/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import AgendasListPage from '../AgendasListPage.jsx';
import { FeaturesContext } from '../../../core/features.js';
import { findRowAction, rowAction } from '../../../test/rowMenu.js';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

describe('filters', () => {
  const sampleAgenda = {
    id: 10,
    title: 'City Council Regular Meeting',
    body: 'City Council',
    meeting_date: '2026-12-15',
    meeting_time: '18:00',
    status: 'In-Progress Agendas',
    items: [
      { id: 1, position: 1, title: 'Call to Order', documents: [], minutes_roll_call: [] },
    ],
    activity_log: [],
  };
  const samplePrefs = {
    bodies: ['City Council'],
    sections: ['Call to Order', 'New Business'],
    categories: [
      { name: 'In-Progress Agendas', warn_on_leave: false },
      { name: 'Finalized Agendas', warn_on_leave: true },
    ],
  };

  beforeEach(() => {
    mockApi.mockReset();
    mockApi.mockImplementation((path) => {
      if (path === '/api/agendas/10') return Promise.resolve(sampleAgenda);
      if (path === '/api/agendas?limit=500&offset=0') {
        return Promise.resolve([
          { id: 10, title: 'Draft Council Meeting', body: 'City Council', meeting_date: '2026-12-15', status: 'In-Progress Agendas', item_count: 1 },
          { id: 11, title: 'Published Council Meeting', body: 'City Council', meeting_date: '2026-12-20', status: 'Finalized Agendas', finalized_at: '2026-12-10T00:00:00Z', item_count: 3 },
        ]);
      }
      if (path === '/api/agendas/preferences') return Promise.resolve(samplePrefs);
      if (path === '/api/agendas/10/comments') return Promise.resolve([]);
      return Promise.resolve([]);
    });
  });

  it('filters agendas by status pills and links to Boards & Templates on AgendasListPage', async () => {
    const onNavigate = vi.fn();
    render(<AgendasListPage onNavigate={onNavigate} />);

    await waitFor(() => {
      expect(screen.getByText('Draft Council Meeting')).toBeInTheDocument();
      expect(screen.getByText('Published Council Meeting')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Published \(1\)/ }));
    expect(screen.queryByText('Draft Council Meeting')).not.toBeInTheDocument();
    expect(screen.getByText('Published Council Meeting')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Boards & Templates' }));
    expect(onNavigate).toHaveBeenCalledWith('#preferences-agenda');
  });
});

describe('loading and due dates', () => {
  const CATEGORIES = [{ name: 'In-Progress Agendas', warn_on_leave: false }, { name: 'Finalized Agendas', warn_on_leave: true }];
  const agendas = [
    { id: 1, title: 'March Meeting', body: 'City Council', meeting_date: '2020-03-01', meeting_time: '18:00', status: 'In-Progress Agendas', item_count: 1 },
    { id: 2, title: 'April Meeting', body: 'City Council', meeting_date: '2099-04-01', meeting_time: '18:00', status: 'In-Progress Agendas', item_count: 1 },
  ];
  let routes;

  beforeEach(() => {
    mockApi.mockReset();
    window.confirm = vi.fn(() => true);
    routes = {
      'GET /api/agendas': () => agendas,
      'GET /api/agendas/preferences': () => ({
        bodies: ['City Council'], sections: ['Consent'], categories: CATEGORIES, posting_notice_hours: 72,
        meeting_time: 'half past six', city_name: 'Testville', include_page_numbers: true,
      }),
    };
    mockApi.mockImplementation(async (path, opts = {}) => {
      const route = routes[`${opts.method || 'GET'} ${path.replace('?limit=500&offset=0', '')}`];
      return route ? route(opts) : [];
    });
  });

  afterEach(() => { vi.useRealTimers(); });

  it('shows a load failure with a retry instead of an empty list', async () => {
    routes['GET /api/agendas'] = () => { throw new Error('Agendas offline'); };
    render(<AgendasListPage onNavigate={vi.fn()} />);
    expect(await screen.findByText('Agendas offline')).toBeInTheDocument();
    expect(screen.queryByText('No agendas in this category.')).not.toBeInTheDocument();
    routes['GET /api/agendas'] = () => agendas;
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByRole('button', { name: 'Open agenda March Meeting' })).toBeInTheDocument();
  });

  it('counts due todos by the local date', async () => {
    vi.useFakeTimers({ now: new Date(2026, 11, 20, 20, 0), toFake: ['Date'] });
    const utcDay = new Date().toISOString().slice(0, 10);
    routes['GET /api/agendas/backlog'] = () => [
      { id: 1, title: 'Today', target_date: '2026-12-20', documents: [] },
      { id: 2, title: 'Tomorrow', target_date: '2026-12-21', documents: [] },
    ];
    render(<AgendasListPage onNavigate={vi.fn()} />);
    await screen.findByRole('button', { name: 'Open agenda March Meeting' });
    fireEvent.click(screen.getByRole('tab', { name: 'Proposals' }));
    expect(await screen.findByText('To-do list (1 due)')).toBeInTheDocument();
    if (new Date().getTimezoneOffset() > 240) expect(utcDay).toBe('2026-12-21');
  });
});

describe('agenda actions', () => {
  const SUBS = '/api/agendas/council/submissions';
  const row = (id, title, fields = {}) => ({
    id, title, body: 'Town Council', meeting_date: '2090-06-01', meeting_time: '18:00', status: 'In-Progress Agendas', finalized_at: null,
    updated_at: '2026-01-01T12:00:00+00:00', item_count: 1, ...fields,
  });
  const proposal = (id, title, fields = {}) => ({
    id, title, description: '', section: '', recommended_motion: '', fiscal_impact: '', submitted_username: 'sam', status: 'pending',
    target_agenda_id: null, target_agenda_title: null, target_agenda_date: null, target_date: null, target_note: '', documents: [], ...fields,
  });
  let agendas;
  let subs;
  let routes;
  let onNavigate;

  beforeEach(() => {
    mockApi.mockReset();
    localStorage.clear();
    window.history.replaceState(null, '', '/');
    onNavigate = vi.fn();
    agendas = [
      row(1, 'June Meeting'),
      row(2, 'July Meeting', { meeting_date: '2090-07-01' }),
      row(3, 'Plat Hearing', { body: 'Planning Board', meeting_date: '2090-08-01' }),
      row(4, 'May Meeting', { meeting_date: '2090-05-01', status: 'Finalized Agendas', finalized_at: '2090-04-20T00:00:00Z' }),
    ];
    subs = [
      proposal(20, 'Fix the park', { target_date: '2090-07-01' }),
      proposal(21, 'Elm St lights', { status: 'accepted', accepted_agenda_title: 'June Meeting', documents: [{ id: 30, filename: 'lights.pdf', approval_status: 'pending' }] }),
    ];
    routes = {
      '/api/agendas': () => agendas,
      '/api/agendas/preferences': {
        bodies: ['Town Council', 'Planning Board'], proposal_bodies: ['Town Council'], sections: [], posting_notice_hours: 72, meeting_time: '18:00',
        categories: [{ name: 'In-Progress Agendas', warn_on_leave: false }, { name: 'Finalized Agendas', warn_on_leave: true }],
      },
      '/api/agendas/templates': [{ id: 5, name: 'Hearing', body: 'Planning Board', meeting_time: '19:30', item_count: 4 }],
      '/api/agendas/backlog': [],
      [SUBS]: () => subs,
    };
    serveApi(mockApi, routes, { anyQuery: true });
  });

  const button = (name) => rowAction(name);
  const fill = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  const open = async (initialTab, ready) => {
    render(<ToastProvider><AgendasListPage onNavigate={onNavigate} initialTab={initialTab} /></ToastProvider>);
    await findRowAction(ready);
  };
  const answer = async (name) => {
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  };
  const listed = () => screen.queryAllByRole('button', { name: /^Open agenda / }).map((b) => b.getAttribute('aria-label').replace('Open agenda ', ''));

  it('says why no agenda matches when the dates are the wrong way round', async () => {
    await open('agendas', 'Open agenda June Meeting');
    const hint = /From Date is after To Date/;
    fill('From Date', '2090-07-01');
    fill('To Date', '2090-07-01');
    expect(screen.queryByText(hint)).not.toBeInTheDocument();
    fill('To Date', '2090-06-01');
    expect(screen.getByText(hint)).toHaveAttribute('role', 'status');
  });

  it('narrows the list by text, body, category and dates, and clears the filters', async () => {
    await open('agendas', 'Open agenda June Meeting');
    fill('Search', 'planning');
    expect(listed()).toEqual(['Plat Hearing']);
    fireEvent.click(button('Clear Filters'));
    fireEvent.click(screen.getByRole('checkbox', { name: 'Planning Board', hidden: true }));
    expect(listed()).toEqual(['Plat Hearing']);
    fireEvent.click(button('Clear Filters'));
    fireEvent.click(screen.getByRole('checkbox', { name: 'Finalized Agendas', hidden: true }));
    expect(listed()).toEqual(['May Meeting']);
    fireEvent.click(button('Clear Filters'));
    fill('From Date', '2090-06-01');
    fill('To Date', '2090-07-01');
    expect(listed()).toEqual(['June Meeting', 'July Meeting']);
    fireEvent.click(button('Clear Filters'));
    expect(listed()).toHaveLength(4);
  });

  it('clones an agenda and opens the copy, or says why not', async () => {
    routes['POST /api/agendas/1/clone'] = new ApiError('Agenda not found', 404);
    await open('agendas', 'Open agenda June Meeting');
    fireEvent.click(button('Clone agenda June Meeting'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Agenda not found');
    expect(onNavigate).not.toHaveBeenCalled();
    routes['POST /api/agendas/1/clone'] = { id: 9, rental_warning: 'Hall is rented then (RES-7)' };
    fireEvent.click(button('Clone agenda June Meeting'));
    await waitFor(() => expect(onNavigate).toHaveBeenCalledWith('#agendas/9'));
    expect(await screen.findByText('Saved, but Hall is rented then (RES-7). Contact the renter or move the meeting.')).toBeInTheDocument();
  });

  it('deletes an agenda and says where its items went', async () => {
    routes['DELETE /api/agendas/1'] = () => { agendas = agendas.slice(1); return { moved_to_backlog: 2, folder: 'From: June Meeting' }; };
    await open('agendas', 'Open agenda June Meeting');
    fireEvent.click(button('Delete agenda June Meeting'));
    expect(await screen.findByText('Removed agenda; moved 2 unique items to Backlog folder "From: June Meeting"')).toBeInTheDocument();
    await waitFor(() => expect(listed()).not.toContain('June Meeting'));
  });

  it('shows that only an administrator may delete a finalized agenda', async () => {
    routes['DELETE /api/agendas/4'] = new ApiError('Only an administrator can delete a published agenda or approved minutes', 403);
    await open('agendas', 'Open agenda May Meeting');
    fireEvent.click(button('Delete agenda May Meeting'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Only an administrator can delete a published agenda');
    expect(listed()).toContain('May Meeting');
  });

  it('shows when to post each draft, and which are late', async () => {
    agendas[0].post_by = '2090-05-29T18:00:00Z';
    agendas[1].post_by = '2020-05-29T18:00:00Z';
    await open('agendas', 'Open agenda June Meeting');
    const rowOf = (title) => button(`Open agenda ${title}`).closest('tr');
    expect(rowOf('June Meeting')).toHaveTextContent('Monday, 29 May 2090');
    expect(rowOf('June Meeting')).not.toHaveTextContent('Late');
    expect(rowOf('July Meeting')).toHaveTextContent('Late');
    expect(screen.getAllByRole('columnheader', { name: 'Post By' })).toHaveLength(1);
  });

  describe('a new agenda', () => {
    const NEXT = '/api/agendas/next-meeting';
    const NOTHING = { title: '', meeting_date: '', meeting_time: '18:00', items_from: '', items: [], minutes: null };
    const MET = {
      title: 'August Meeting', meeting_date: '2090-08-05', meeting_time: '6:00 PM', items_from: 'May Meeting',
      minutes: { id: 4, title: 'May Meeting', meeting_date: '2090-05-01' },
      items: [
        { id: 31, title: 'Call to Order', section: '', standing: true }, { id: 32, title: 'Approve minutes', section: 'Consent', standing: true },
        { id: 33, title: 'Dog park', section: '', standing: false },
      ],
    };
    const start = async (council = NOTHING, planning = NOTHING) => {
      routes[`${NEXT}?body=Town%20Council`] = council;
      routes[`${NEXT}?body=Planning%20Board`] = planning;
      await open('agendas', 'Open agenda June Meeting');
      fireEvent.click(button('New Agenda'));
      await screen.findByRole('dialog', { name: 'New Agenda' });
      await waitFor(() => expect(button('Create Agenda')).not.toHaveAttribute('aria-disabled'));
    };
    const name = (title = 'Plat Hearing', date = '2090-09-01') => {
      fill('Meeting Name (required)', title);
      fill('Meeting Date (required)', date);
    };

    it('starts with the items that come back, and adds the last minutes', async () => {
      routes[`POST ${NEXT}`] = { id: 12 };
      routes['POST /api/agendas/4/minutes/send-for-approval'] = {};
      await start(MET);
      expect(screen.getByLabelText('Call to Order')).toBeChecked();
      expect(screen.getByLabelText(/^Approve minutes/)).not.toBeChecked();
      expect(screen.getByLabelText('Dog park')).not.toBeChecked();
      fireEvent.click(screen.getByLabelText('Dog park'));
      fireEvent.click(button('Create Agenda'));
      await waitFor(() => expect(onNavigate).toHaveBeenCalledWith('#agendas/12'));
      expect(sentBodies(mockApi, 'POST', NEXT)).toEqual([{
        title: 'August Meeting', body: 'Town Council', meeting_date: '2090-08-05', meeting_time: '18:00', item_ids: [31, 33],
      }]);
      expect(sentBodies(mockApi, 'POST', '/api/agendas/4/minutes/send-for-approval')).toEqual([{ target_agenda_id: 12 }]);
    });

    it('opens the agenda, and says when the minutes were not added', async () => {
      routes[`POST ${NEXT}`] = { id: 12 };
      routes['POST /api/agendas/4/minutes/send-for-approval'] = new ApiError('No minutes', 409);
      await start(MET);
      fireEvent.click(button('Create Agenda'));
      expect(await screen.findByText('The agenda was created, but the minutes were not added: No minutes')).toBeInTheDocument();
      expect(onNavigate).toHaveBeenCalledWith('#agendas/12');
    });

    it('points to the agenda that the board has for that day, and lets another be made', async () => {
      routes[`POST ${NEXT}`] = { id: 12 };
      await start({ ...MET, minutes: null });
      expect(screen.queryByRole('button', { name: 'Open It' })).not.toBeInTheDocument();
      fill('Meeting Date (required)', '2090-06-01');
      expect(screen.getByText(/Town Council already has an agenda for this day: June Meeting/)).toBeInTheDocument();
      fireEvent.click(button('Open It'));
      expect(onNavigate).toHaveBeenCalledWith('#agendas/1');
      fireEvent.click(button('Create Agenda'));
      await waitFor(() => expect(onNavigate).toHaveBeenCalledWith('#agendas/12'));
    });

    it('is made for a board that has not met, blank', async () => {
      routes['POST /api/agendas'] = { id: 12 };
      await start(MET);
      fill('Governing Body (required)', 'Planning Board');
      await waitFor(() => expect(button('Create Agenda')).not.toHaveAttribute('aria-disabled'));
      expect(screen.getByLabelText('Meeting Name (required)')).toHaveValue('');
      expect(screen.queryByLabelText('Call to Order')).not.toBeInTheDocument();
      name(' Plat Hearing ');
      fireEvent.click(button('Create Agenda'));
      await waitFor(() => expect(onNavigate).toHaveBeenCalledWith('#agendas/12'));
      expect(sentBodies(mockApi, 'POST', '/api/agendas')).toEqual([{
        title: 'Plat Hearing', body: 'Planning Board', meeting_date: '2090-09-01', meeting_time: '18:00', template_id: null,
      }]);
    });

    it('takes the items and time of a template of that board instead of the last meeting', async () => {
      routes['POST /api/agendas'] = { id: 12 };
      await start(MET, { ...MET, minutes: null });
      expect(screen.queryByRole('option', { name: /Hearing/ })).not.toBeInTheDocument();
      fill('Governing Body (required)', 'Planning Board');
      await waitFor(() => expect(screen.getByLabelText('Start With')).toHaveValue('last'));
      fill('Start With', '5');
      expect(screen.queryByLabelText('Call to Order')).not.toBeInTheDocument();
      fireEvent.click(button('Create Agenda'));
      await waitFor(() => expect(onNavigate).toHaveBeenCalledWith('#agendas/12'));
      expect(sentBodies(mockApi, 'POST', '/api/agendas')).toEqual([{
        title: 'August Meeting', body: 'Planning Board', meeting_date: '2090-08-05', meeting_time: '19:30', template_id: 5,
      }]);
    });

    it('keeps what was typed when the board or the template changes, until a time is cleared', async () => {
      await start(MET, MET);
      name('Special');
      fill('Meeting Time', '17:15');
      fill('Governing Body (required)', 'Planning Board');
      await waitFor(() => expect(screen.getByLabelText('Start With')).toHaveValue('last'));
      fill('Start With', '5');
      expect(screen.getByLabelText('Meeting Name (required)')).toHaveValue('Special');
      expect(screen.getByLabelText('Meeting Time')).toHaveValue('17:15');
      fill('Meeting Time', '');
      expect(screen.getByLabelText('Meeting Time')).toHaveValue('');
      fill('Start With', '5');
      expect(screen.getByLabelText('Meeting Time')).toHaveValue('19:30');
    });

    it('can still be made when the last meeting did not load', async () => {
      routes['POST /api/agendas'] = { id: 12 };
      await start(new Error('Suggestions offline'));
      expect(screen.getByText('Suggestions offline')).toBeInTheDocument();
      name();
      fireEvent.click(button('Create Agenda'));
      await waitFor(() => expect(onNavigate).toHaveBeenCalledWith('#agendas/12'));
    });

    it('says when the new meeting takes a place that is rented', async () => {
      routes['POST /api/agendas'] = { id: 12, rental_warning: 'Hall is rented then (RES-7)' };
      await start();
      name();
      fireEvent.click(button('Create Agenda'));
      expect(await screen.findByText('Saved, but Hall is rented then (RES-7). Contact the renter or move the meeting.')).toBeInTheDocument();
    });

    it('keeps what was typed when the server refuses', async () => {
      routes['POST /api/agendas'] = new ApiError('Body must be one of the configured agenda bodies', 400);
      await start();
      name();
      fireEvent.click(button('Create Agenda'));
      expect(await screen.findByRole('alert')).toHaveTextContent('Body must be one of the configured agenda bodies');
      expect(screen.getByLabelText('Meeting Name (required)')).toHaveValue('Plat Hearing');
      expect(onNavigate).not.toHaveBeenCalled();
    });

    it('has its own address, and leaves the list when it closes', async () => {
      routes[`${NEXT}?body=Town%20Council`] = NOTHING;
      await open('create', 'Create Agenda');
      fireEvent.click(button('Close'));
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
      expect(button('Open agenda June Meeting')).toBeInTheDocument();
    });
  });

  describe('council proposals', () => {
    const ACCEPT = 'Accept & Add: Fix the park';
    const target = 'Assign agenda for Fix the park';

    it('suggests the agenda of the requested date and offers only open meetings of bodies that take proposals', async () => {
      await open('queue', ACCEPT);
      const select = screen.getByLabelText(target);
      expect(select).toHaveValue('2');
      expect(within(select).getAllByRole('option').map((o) => o.value)).toEqual(['1', '2', '__new__']);
      expect(within(select).getByRole('option', { name: /July Meeting/ })).toHaveTextContent('1 Jul 2090 · July Meeting (Town Council)');
      expect(screen.getByText('1 Jul 2090', { selector: 'td' })).toBeInTheDocument();
      expect(screen.queryByText(/There is no open agenda/)).not.toBeInTheDocument();
    });

    it('says when no agenda is open on the requested day, and who asked', async () => {
      Object.assign(subs[0], { target_date: '2090-08-09', submitted_name: 'Sam Field' });
      await open('queue', ACCEPT);
      expect(screen.getByText('There is no open agenda for 9 Aug 2090.')).toBeInTheDocument();
      expect(screen.getByText('Sam Field')).toBeInTheDocument();
      fill(target, '__new__');
      expect(screen.queryByText(/There is no open agenda/)).not.toBeInTheDocument();
    });

    it('offers the next meeting first when none was requested', async () => {
      // The server lists the newest meeting first.
      agendas = [row(2, 'July Meeting', { meeting_date: '2090-07-01' }), row(1, 'June Meeting'), row(5, 'Old Meeting', { meeting_date: '2020-01-01' })];
      subs[0].target_date = null;
      await open('queue', ACCEPT);
      expect(screen.getByLabelText(target)).toHaveValue('1');
    });

    it('sends the agenda it shows when the requested one has been finalized since', async () => {
      Object.assign(subs[0], { target_agenda_id: 4, target_agenda_title: 'May Meeting', target_date: null });
      routes[`POST ${SUBS}/20/accept`] = {};
      await open('queue', ACCEPT);
      expect(screen.getByLabelText(target)).toHaveValue('1');
      fireEvent.click(button(ACCEPT));
      await waitFor(() => expect(sentBodies(mockApi, 'POST', `${SUBS}/20/accept`)).toEqual([{ agenda_id: 1 }]));
    });

    it('adds the proposal to the chosen agenda', async () => {
      routes[`POST ${SUBS}/20/accept`] = () => { subs = subs.slice(1); return {}; };
      await open('queue', ACCEPT);
      fill(target, '1');
      fireEvent.click(button(ACCEPT));
      expect(await screen.findByText('Added "Fix the park" to agenda')).toBeInTheDocument();
      expect(sentBodies(mockApi, 'POST', `${SUBS}/20/accept`)).toEqual([{ agenda_id: 1 }]);
      await waitFor(() => expect(screen.queryByRole('button', { name: ACCEPT })).not.toBeInTheDocument());
    });

    it('can create a new agenda for the proposal, and keeps the choice when refused', async () => {
      routes[`POST ${SUBS}/20/accept`] = new ApiError('Submission has already been reviewed', 400);
      await open('queue', ACCEPT);
      fill(target, '__new__');
      fill('New agenda title for Fix the park', ' Special Meeting ');
      fill('Meeting date of the new agenda for Fix the park', '2090-07-15');
      fireEvent.click(button(ACCEPT));
      expect(await screen.findByRole('alert')).toHaveTextContent('Submission has already been reviewed');
      expect(sentBodies(mockApi, 'POST', `${SUBS}/20/accept`)).toEqual([{ new_agenda_title: 'Special Meeting', new_agenda_date: '2090-07-15' }]);
      expect(screen.getByLabelText('New agenda title for Fix the park')).toHaveValue(' Special Meeting ');
    });

    it.each([
      ['Decline Fix the park', `${SUBS}/20/decline`],
      ['Decline lights.pdf', `${SUBS}/21/documents/30/decline`],
    ])('asks before "%s"', async (name, path) => {
      routes[`POST ${path}`] = () => { subs = []; return {}; };
      await open('queue', name);
      fireEvent.click(button(name));
      await answer('Cancel');
      expect(apiCalls(mockApi, 'POST', path)).toHaveLength(0);
      await waitFor(() => expect(button(name)).not.toHaveAttribute('aria-disabled'));
      fireEvent.click(button(name));
      fireEvent.change(await screen.findByLabelText(/^Reason/), { target: { value: 'No money' } });
      await answer('Decline');
      expect(await screen.findByText('No proposals are waiting.')).toBeInTheDocument();
      expect(apiCalls(mockApi, 'POST', path)).toHaveLength(1);
    });

    it.each([
      ['a proposal', 'Decline Fix the park', `${SUBS}/20/decline`],
      ['one late file', 'Decline lights.pdf', `${SUBS}/21/documents/30/decline`],
    ])('sends the reason for declining %s', async (_, name, path) => {
      routes[`POST ${path}`] = () => { subs = []; return {}; };
      await open('queue', name);
      fireEvent.click(button(name));
      fireEvent.change(await screen.findByLabelText(/^Reason/), { target: { value: ' Already funded ' } });
      await answer('Decline');
      await screen.findByText('No proposals are waiting.');
      expect(sentBodies(mockApi, 'POST', path)).toEqual([{ review_note: 'Already funded' }]);
    });

    it('declines a proposal only with a reason', async () => {
      await open('queue', ACCEPT);
      fireEvent.click(button('Decline Fix the park'));
      expect(await screen.findByLabelText(/^Reason, sent with the email/)).toBeRequired();
    });

    it('folds the to-do list away while proposals wait, unless it was asked for', async () => {
      const list = () => screen.getByRole('tablist', { name: 'Backlog filter tabs', hidden: true }).closest('details');
      await open('queue', ACCEPT);
      expect(list().open).toBe(false);
      cleanup();
      window.history.replaceState(null, '', '/app/agendas/queue/add');
      await open('queue', ACCEPT);
      expect(list().open).toBe(true);
      cleanup();
      window.history.replaceState(null, '', '/app/agendas/queue');
      subs = [];
      render(<ToastProvider><AgendasListPage onNavigate={onNavigate} initialTab="queue" /></ToastProvider>);
      await screen.findByText('No proposals are waiting.');
      expect(list().open).toBe(true);
    });

    it('opens the files of a proposal', async () => {
      await open('queue', ACCEPT);
      expect(screen.getByRole('link', { name: /lights\.pdf/ })).toHaveAttribute('href', `${SUBS}/21/documents/30/download`);
    });

    it('offers only to decline a file whose agenda item was removed', async () => {
      subs[1].item_removed = true;
      await open('queue', 'Decline lights.pdf');
      expect(screen.getByText(/The agenda item was removed/)).toBeInTheDocument();
      expect(screen.queryByRole('button', { name: 'Approve lights.pdf' })).not.toBeInTheDocument();
    });

    it('approves an attachment of an accepted proposal', async () => {
      const path = `${SUBS}/21/documents/30/approve`;
      routes[`POST ${path}`] = () => { subs = subs.slice(0, 1); return {}; };
      await open('queue', 'Approve lights.pdf');
      expect(screen.getByText('On June Meeting')).toBeInTheDocument();
      fireEvent.click(button('Approve lights.pdf'));
      expect(await screen.findByText('Approved "lights.pdf"')).toBeInTheDocument();
      expect(apiCalls(mockApi, 'POST', path)).toHaveLength(1);
      await waitFor(() => expect(screen.queryByRole('button', { name: 'Approve lights.pdf' })).not.toBeInTheDocument());
    });

    it('shows why the proposals did not load and tries again', async () => {
      routes[SUBS] = new Error('Proposals offline');
      render(<ToastProvider><AgendasListPage onNavigate={onNavigate} initialTab="queue" /></ToastProvider>);
      const alert = (await screen.findByText('Proposals offline')).closest('[role="alert"]');
      routes[SUBS] = subs;
      fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
      expect(await screen.findByRole('button', { name: ACCEPT })).toBeInTheDocument();
    });
  });

  it('keeps the getting started card dismissed', async () => {
    await open('agendas', 'Open agenda June Meeting');
    fireEvent.click(button('Dismiss getting started'));
    expect(screen.queryByText('New here?')).not.toBeInTheDocument();
    expect(localStorage.getItem('dockethall.agendasQuickStartDismissed')).toBe('1');
  });
});

describe('switched-off agenda features', () => {
  beforeEach(() => {
    window.history.replaceState(null, '', '/app/agendas');
    mockApi.mockReset();
    mockApi.mockImplementation(async (path) => (path === '/api/agendas/preferences' ? { bodies: ['City Council'] } : []));
  });

  const show = (agendas, initialTab) => render(
    <FeaturesContext.Provider value={{ agendas }}>
      <AgendasListPage initialTab={initialTab} onNavigate={() => {}} />
    </FeaturesContext.Provider>,
  );
  const asked = (path) => mockApi.mock.calls.some(([p]) => p.split('?')[0] === path);

  it('shows only council proposals when the backlog is off', async () => {
    show({ backlog: false }, 'queue');
    expect(await screen.findByRole('heading', { level: 1, name: 'Proposals' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Proposals' })).toBeInTheDocument();
    expect(screen.queryByRole('tablist', { name: 'Backlog filter tabs' })).not.toBeInTheDocument();
    expect(asked('/api/agendas/backlog')).toBe(false);
  });

  it('drops the tab when the backlog and council proposals are both off', async () => {
    show({ backlog: false, council_submissions: false }, 'queue');
    expect(await screen.findByRole('tab', { name: /^Agendas/ })).toHaveAttribute('aria-selected', 'true');
    expect(screen.queryByRole('tab', { name: /Backlog|Proposals/ })).not.toBeInTheDocument();
    expect(asked('/api/agendas/backlog')).toBe(false);
    expect(asked('/api/agendas/council/submissions')).toBe(false);
  });
});

describe('numbers', () => {
  const agenda = (id, title, rest) => ({ id, title, body: 'City Council', meeting_date: '2026-12-15', status: 'Drafts', item_count: 1, ...rest });
  const backlog = [
    { id: 1, title: 'Late', todo_status: 'open', target_date: '2020-01-01' },
    { id: 2, title: 'Every meeting', todo_status: 'open', target_date: null, recurrence: 'every_agenda' },
    { id: 3, title: 'Done', todo_status: 'done', target_date: '2020-01-01' },
  ];

  it('lists as many agendas as each status says, and counts the queue as the menu does', async () => {
    serveApi(mockApi, {
      '/api/agendas': [
        agenda(1, 'Budget draft'), agenda(2, 'Budget final', { status: 'Finals', finalized_at: '2026-12-10T00:00:00Z' }), agenda(3, 'Parks'),
      ],
      '/api/agendas/preferences': { bodies: ['City Council'], sections: [], categories: [{ name: 'Drafts', warn_on_leave: false }, { name: 'Finals', warn_on_leave: true }] },
      '/api/agendas/backlog': backlog,
      '/api/agendas/templates': [],
      '/api/agendas/council/submissions': [1, 2].map((id) => ({ id, title: `Bench ${id}`, status: 'pending', documents: [] })),
    }, { anyQuery: true });
    const onBadge = vi.fn();
    render(<AgendasListPage onNavigate={vi.fn()} onBadge={onBadge} />);
    await screen.findByText('Budget draft');
    const shown = () => ['Budget draft', 'Budget final', 'Parks'].filter((title) => screen.queryByText(title)).length;
    const group = screen.getByRole('group', { name: 'Agenda status filter' });
    await expectNumbersToMatchRows(group, shown);
    fireEvent.change(screen.getByLabelText('Search'), { target: { value: 'budget' } });
    await expectNumbersToMatchRows(group, shown);
    expect(onBadge).toHaveBeenCalledWith('council_submissions', 2);
    expect(screen.getByRole('tab', { name: /^Proposals ?2$/ })).toBeInTheDocument();
  });
});
