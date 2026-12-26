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
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { browserRejections } from '../../../test/unhandled.js';
import { ApiError } from '../../../core/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import AgendaDetailPage from '../AgendaDetailPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

describe('lifecycle stages', () => {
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
      if (path === '/api/agendas') {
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

  it('renders 3 lifecycle stages on AgendaDetailPage and switches Meeting & Minutes modes', async () => {
    const onNavigate = vi.fn();
    const { rerender } = render(
      <AgendaDetailPage agendaId={10} tab="edit" onNavigate={onNavigate} />
    );

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: '1. Build & Items' })).toBeInTheDocument();
    });
    expect(screen.getByRole('tab', { name: '2. Packet & Publish' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: '3. Meeting & Minutes' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: '2. Packet & Publish' }));
    expect(onNavigate).toHaveBeenCalledWith('#agendas/10/contents');

    rerender(<AgendaDetailPage agendaId={10} tab="contents" onNavigate={onNavigate} />);
    expect(screen.getByText('Packet & Publishing')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^Full Packet PDF/i })).toBeInTheDocument();

    rerender(<AgendaDetailPage agendaId={10} tab="live" onNavigate={onNavigate} />);
    expect(screen.getByRole('button', { name: 'Live Clerk Console' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Full Minutes & PDF' }));
    expect(onNavigate).toHaveBeenCalledWith('#agendas/10/minutes');
  });
});

describe('editing and comments', () => {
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

  const open = async () => {
    render(<AgendaDetailPage agendaId={10} onNavigate={vi.fn()} />);
    await screen.findByLabelText('Meeting Date (required)');
  };

  it.each([
    [72, 'Posted 72h before meeting (Meets 72h notice)'],
    [71.5, 'Posted 71h before meeting (Under 72h notice)'],
    [0.5, 'Posted 0h before meeting (Under 72h notice)'],
    [-0.5, 'Posted after meeting start'],
  ])('says whether a meeting posted %s hours ahead met the notice period', async (hours, badge) => {
    const start = new Date('2099-01-05T18:00:00').getTime();
    Object.assign(agenda, { status: 'Finalized Agendas', finalized_at: new Date(start - hours * 3600000).toISOString() });
    render(<AgendaDetailPage agendaId={10} onNavigate={vi.fn()} />);
    expect(await screen.findByText(badge)).toBeInTheDocument();
  });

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
    fireEvent.click(within(alert).getByRole('button', { name: 'Try again' }));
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

describe('running an agenda from its page', () => {
  const PAGE = '/api/agendas/10';
  const suggestion = (id, title, fields = {}) => ({
    id, title, recurrence: 'none', recurrence_month: null, target_date: null, assigned_to: '', section: '', documents: [], ...fields,
  });
  let agenda;
  let routes;
  let restore;
  let onNavigate;

  beforeEach(() => {
    mockApi.mockReset();
    onNavigate = vi.fn();
    restore = browserRejections();
    agenda = {
      id: 10, title: 'June Meeting', body: 'Town Council', meeting_date: '2090-06-20', meeting_time: '18:00',
      status: 'In-Progress Agendas', finalized_at: null, amended_at: null, media_url: '', media_type: '', media_transcript: '',
      media_captions_name: '', media_captions_confirmed: false, has_uploaded_packet: false, has_uploaded_minutes: false,
      minutes_status: 'draft', activity_log: [], items: [],
    };
    routes = {
      [PAGE]: () => agenda,
      '/api/agendas/preferences': {
        bodies: ['Town Council', 'Planning Board'], sections: [], posting_notice_hours: 72, meeting_time: '18:00',
        categories: [{ name: 'In-Progress Agendas', warn_on_leave: false }, { name: 'Finalized Agendas', warn_on_leave: true }],
      },
      '/api/agendas': [],
      '/api/agendas/backlog': [],
      '/api/agendas/backlog/for-agenda/10': [],
      [`${PAGE}/comments`]: [],
    };
    serveApi(mockApi, routes);
  });
  afterEach(() => restore());

  /** Answer a PATCH the way the server does: with the changed agenda. */
  const acceptChanges = () => {
    routes[`PATCH ${PAGE}`] = ({ body }) => { agenda = { ...agenda, ...JSON.parse(body) }; return agenda; };
  };
  const finalize = () => Object.assign(agenda, { status: 'Finalized Agendas', finalized_at: new Date(2090, 5, 10, 18, 0).toISOString() });
  const button = (name) => screen.getByRole('button', { name });
  const fill = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  const open = async (tab) => {
    render(<ToastProvider><AgendaDetailPage agendaId={10} tab={tab} onNavigate={onNavigate} /></ToastProvider>);
    await screen.findByLabelText('Agenda Category');
  };
  const answer = async (name) => {
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  };
  const more = (name) => {
    fireEvent.click(button('More Actions'));
    return within(screen.getByRole('region', { name: 'More agenda actions' })).getByRole('button', { name });
  };

  it('offers the way back and another try when the agenda did not load', async () => {
    routes[PAGE] = new Error('Agenda not found');
    render(<AgendaDetailPage agendaId={10} onNavigate={onNavigate} />);
    expect(await screen.findByText('Agenda not found')).toBeInTheDocument();
    fireEvent.click(button(/Back to Agendas/));
    expect(onNavigate).toHaveBeenCalledWith('#agendas');
    routes[PAGE] = agenda;
    fireEvent.click(button('Try again'));
    expect(await screen.findByLabelText('Agenda Category')).toBeInTheDocument();
  });

  it('renames the meeting', async () => {
    acceptChanges();
    await open();
    fireEvent.click(button('June Meeting. Click to edit meeting name'));
    fill('Meeting name', 'Special Meeting');
    fireEvent.keyDown(screen.getByLabelText('Meeting name'), { key: 'Enter' });
    // The typed words show while saving. "Saved" comes once the server's answer is in.
    await waitFor(() => expect(document.getElementById('cd-announcer-polite')).toHaveTextContent('Saved'));
    expect(await screen.findByRole('button', { name: 'Special Meeting. Click to edit meeting name' })).toBeInTheDocument();
    expect(sentBodies(mockApi, 'PATCH', PAGE)).toEqual([{ title: 'Special Meeting' }]);
  });

  describe('category', () => {
    it('publishes only after confirmation', async () => {
      acceptChanges();
      await open();
      fill('Agenda Category', 'Finalized Agendas');
      fireEvent.click(button('Save: Agenda Category'));
      expect(await screen.findByText(/publishes the packet and notifies subscribers/)).toBeInTheDocument();
      await answer('Cancel');
      expect(sentBodies(mockApi, 'PATCH', PAGE)).toEqual([]);
      expect(screen.getByLabelText('Agenda Category')).toHaveValue('In-Progress Agendas');
      fill('Agenda Category', 'Finalized Agendas');
      fireEvent.click(button('Save: Agenda Category'));
      await answer('Finalize');
      await waitFor(() => expect(screen.getByLabelText('Agenda Category')).toHaveValue('Finalized Agendas'));
      expect(sentBodies(mockApi, 'PATCH', PAGE)).toEqual([{ status: 'Finalized Agendas' }]);
    });

    it('shows why the agenda cannot be published yet', async () => {
      routes[`PATCH ${PAGE}`] = new ApiError('Add an image description before publishing: item 1 "Map"', 400);
      await open();
      fill('Agenda Category', 'Finalized Agendas');
      fireEvent.click(button('Save: Agenda Category'));
      await answer('Finalize');
      expect(await screen.findByRole('alert')).toHaveTextContent('Add an image description before publishing');
      expect(screen.getByLabelText('Agenda Category')).toHaveValue('In-Progress Agendas');
    });

    it.each([
      ['a coming meeting', '2090-06-20', true],
      ['a past meeting', '2020-06-20', false],
    ])('says whether subscribers are emailed when the agenda of %s is withdrawn', async (_, meeting_date, emailed) => {
      finalize();
      agenda.meeting_date = meeting_date;
      await open();
      fill('Agenda Category', 'In-Progress Agendas');
      fireEvent.click(button('Save: Agenda Category'));
      const dialog = await screen.findByRole('dialog');
      expect(dialog.textContent.includes('Subscribers are emailed that the agenda has been withdrawn.')).toBe(emailed);
      await answer('Cancel');
    });

    it('warns before a finalized agenda is reopened and shows a refusal', async () => {
      finalize();
      routes[`PATCH ${PAGE}`] = new ApiError('Only an administrator can un-finalize a finalized agenda', 403);
      await open();
      fill('Agenda Category', 'In-Progress Agendas');
      fireEvent.click(button('Save: Agenda Category'));
      expect(await screen.findByRole('dialog')).toHaveTextContent(/may affect published\/distributed materials/);
      await answer('Cancel');
      expect(sentBodies(mockApi, 'PATCH', PAGE)).toEqual([]);
      fill('Agenda Category', 'In-Progress Agendas');
      fireEvent.click(button('Save: Agenda Category'));
      fireEvent.submit((await screen.findByRole('dialog')).querySelector('form'));
      expect(await screen.findByRole('alert')).toHaveTextContent('Only an administrator can un-finalize');
      expect(sentBodies(mockApi, 'PATCH', PAGE)).toEqual([{ status: 'In-Progress Agendas' }]);
      expect(screen.getByLabelText('Agenda Category')).toHaveValue('Finalized Agendas');
    });
  });

  describe('posting record', () => {
    it.each([
      ['in time', new Date(2090, 5, 17, 18, 0), 'Posted 72h before meeting (Meets 72h notice)'],
      ['too late', new Date(2090, 5, 18, 18, 0), 'Posted 48h before meeting (Under 72h notice)'],
      ['after the start', new Date(2090, 5, 21, 18, 0), 'Posted after meeting start'],
    ])('says when the agenda was posted %s', async (_, when, text) => {
      finalize();
      agenda.finalized_at = when.toISOString();
      await open();
      expect(screen.getByText(text)).toBeInTheDocument();
    });

    it('shows that it was amended and who did what', async () => {
      finalize();
      agenda.amended_at = '2090-06-11T12:00:00Z';
      agenda.activity_log = [{ id: 1, action: 'finalized', actor: 'pat', note: 'Posted at the hall', created_at: null }];
      await open();
      expect(screen.getByText('Amended')).toBeInTheDocument();
      fireEvent.click(screen.getByText('Status Log (1)'));
      expect(screen.getByText(/finalized by pat \(Posted at the hall\)/)).toBeInTheDocument();
    });
  });

  describe('backlog suggestions', () => {
    const assign = (id) => `/api/agendas/backlog/${id}/assign`;
    beforeEach(() => {
      routes['/api/agendas/backlog/for-agenda/10'] = () => [
        suggestion(1, 'Repair the bridge', { target_date: '2090-06-01', assigned_to: 'Pat', section: 'New Business', documents: [{ id: 1 }] }),
        suggestion(2, 'Approve minutes', { recurrence: 'every_agenda' }),
      ];
    });

    it('lists what is due and never offers to copy a repeating item', async () => {
      await open();
      expect(screen.getByText('2 scheduled / backlog item(s) ready for this agenda')).toBeInTheDocument();
      expect(screen.getByText(/Due: .*2090 · Assigned: Pat · New Business · 1 doc\(s\)/)).toBeInTheDocument();
      expect(button('Copy: Repair the bridge')).toBeInTheDocument();
      expect(screen.queryByRole('button', { name: 'Copy: Approve minutes' })).not.toBeInTheDocument();
    });

    it.each([
      ['Add to Agenda: Repair the bridge', 1, false, 'Added "Repair the bridge" to agenda'],
      ['Copy: Repair the bridge', 1, true, 'Copied "Repair the bridge" to agenda'],
      ['Add to Agenda: Approve minutes', 2, true, 'Copied "Approve minutes" to agenda'],
    ])('sends "%s" and shows the item on the agenda', async (name, id, copy, done) => {
      const title = name.replace(/^.*: /, '');
      routes[`POST ${assign(id)}`] = () => {
        agenda = { ...agenda, items: [{ id: 5, position: 1, title, section: '', documents: [], minutes_roll_call: [] }] };
        routes['/api/agendas/backlog/for-agenda/10'] = [];
        return [];
      };
      await open();
      fireEvent.click(button(name));
      expect(await screen.findByText(done)).toBeInTheDocument();
      expect(await screen.findByRole('button', { name: `Remove Item: ${title}` })).toBeInTheDocument();
      expect(sentBodies(mockApi, 'POST', assign(id))).toEqual([{ target_agenda_id: 10, copy }]);
      expect(screen.queryByRole('button', { name })).not.toBeInTheDocument();
    });

    it('keeps the suggestion when it is refused', async () => {
      routes[`POST ${assign(1)}`] = new ApiError('Backlog item not found', 404);
      await open();
      fireEvent.click(button('Add to Agenda: Repair the bridge'));
      expect(await screen.findByRole('alert')).toHaveTextContent('Backlog item not found');
      expect(button('Add to Agenda: Repair the bridge')).toBeInTheDocument();
    });

    it('can be dismissed', async () => {
      await open();
      fireEvent.click(button('Dismiss backlog suggestions'));
      expect(screen.queryByText(/ready for this agenda/)).not.toBeInTheDocument();
    });

    it('are not offered on a finalized agenda', async () => {
      finalize();
      await open();
      expect(screen.queryByText(/ready for this agenda/)).not.toBeInTheDocument();
    });
  });

  it('says when a rescheduled meeting takes a place that is rented', async () => {
    routes[`PATCH ${PAGE}`] = ({ body }) => ({ ...agenda, ...JSON.parse(body), rental_warning: 'Hall is rented then (RES-7)' });
    await open();
    fill('Meeting Date (required)', '2099-02-01');
    fireEvent.click(button('Save Details'));
    expect(await screen.findByText('Saved, but Hall is rented then (RES-7). Contact the renter or move the meeting.')).toBeInTheDocument();
  });

  describe('more actions', () => {
    const pick = (label, name) => {
      fireEvent.click(button('More Actions'));
      fireEvent.change(screen.getByLabelText(label), { target: { files: [new File(['x'], name)] } });
    };

    it('clones the agenda once and opens the copy', async () => {
      routes[`POST ${PAGE}/clone`] = { id: 11, rental_warning: 'Hall is rented then (RES-7)' };
      await open();
      fireEvent.click(more('Clone Agenda'));
      await waitFor(() => expect(onNavigate).toHaveBeenCalledWith('#agendas/11'));
      expect(await screen.findByText('Saved, but Hall is rented then (RES-7). Contact the renter or move the meeting.')).toBeInTheDocument();
      expect(apiCalls(mockApi, 'POST', `${PAGE}/clone`)).toHaveLength(1);
      expect(screen.queryByRole('region', { name: 'More agenda actions' })).not.toBeInTheDocument();
    });

    it('stays on the agenda when cloning is refused', async () => {
      routes[`POST ${PAGE}/clone`] = new ApiError('Agenda not found', 404);
      await open();
      fireEvent.click(more('Clone Agenda'));
      expect(await screen.findByRole('alert')).toHaveTextContent('Agenda not found');
      expect(onNavigate).not.toHaveBeenCalled();
    });

    it('saves a template under the name given', async () => {
      routes[`POST ${PAGE}/save-template`] = { id: 3 };
      await open();
      fireEvent.click(more('Save as Template'));
      await answer('Cancel');
      expect(apiCalls(mockApi, 'POST', `${PAGE}/save-template`)).toHaveLength(0);
      fireEvent.click(more('Save as Template'));
      const name = await screen.findByLabelText('Template name (required)');
      expect(name).toHaveValue('Town Council Template');
      fireEvent.change(name, { target: { value: ' Regular ' } });
      await answer('Save Template');
      expect(await screen.findByText('Template saved.')).toBeInTheDocument();
      expect(sentBodies(mockApi, 'POST', `${PAGE}/save-template`)).toEqual([{ name: 'Regular' }]);
      routes[`POST ${PAGE}/save-template`] = new Error("A meeting template named 'Regular' already exists.");
      fireEvent.click(more('Save as Template'));
      await answer('Save Template');
      expect(await screen.findByText("A meeting template named 'Regular' already exists.")).toBeInTheDocument();
    });

    it.each([
      ['Upload Existing Agenda PDF', 'packet-pdf', 'has_uploaded_packet', 'uploaded_packet_name', 'Uploaded standalone agenda PDF (june.txt).', 'Revert to Assembled Agenda (june.txt)'],
      ['Upload Existing Minutes PDF', 'minutes-pdf', 'has_uploaded_minutes', 'uploaded_minutes_name', 'Uploaded standalone minutes PDF (june.txt).', 'Revert to Generated Minutes (june.txt)'],
    ])('sends the file for "%s" and then offers to revert', async (label, path, has, nameField, done, revert) => {
      routes[`POST ${PAGE}/${path}`] = ({ body }) => {
        agenda = { ...agenda, [has]: true, [nameField]: body.get('file').name };
        return { [has]: true, [nameField]: agenda[nameField] };
      };
      await open();
      pick(label, 'june.txt');
      expect(await screen.findByText(done)).toBeInTheDocument();
      expect(apiCalls(mockApi, 'POST', `${PAGE}/${path}`)).toHaveLength(1);
      fireEvent.click(button('More Actions'));
      expect(await screen.findByRole('button', { name: revert })).toBeInTheDocument();
    });

    it('shows that only an administrator may replace the packet of a finalized agenda', async () => {
      finalize();
      routes[`POST ${PAGE}/packet-pdf`] = new ApiError('Finalized agenda packet PDF can only be replaced by an administrator', 409);
      await open();
      pick('Upload Existing Agenda PDF', 'june.txt');
      expect(await screen.findByRole('alert')).toHaveTextContent('can only be replaced by an administrator');
    });

    it.each([
      ['Revert to Assembled Agenda (june.pdf)', 'packet-pdf', { has_uploaded_packet: true, uploaded_packet_name: 'june.pdf' }, 'Reverted to assembled agenda packet.'],
      ['Revert to Generated Minutes (june.pdf)', 'minutes-pdf', { has_uploaded_minutes: true, uploaded_minutes_name: 'june.pdf' }, 'Reverted to generated minutes PDF.'],
    ])('removes the uploaded file only after confirmation: %s', async (name, path, fields, done) => {
      Object.assign(agenda, fields);
      routes[`DELETE ${PAGE}/${path}`] = new ApiError('Only an administrator can do this', 409);
      await open();
      fireEvent.click(more(name));
      await answer('Cancel');
      expect(apiCalls(mockApi, 'DELETE', `${PAGE}/${path}`)).toHaveLength(0);
      fireEvent.click(more(name));
      await answer('Remove');
      expect(await screen.findByRole('alert')).toHaveTextContent('Only an administrator can do this');
      expect(screen.queryByText(done)).not.toBeInTheDocument();
      routes[`DELETE ${PAGE}/${path}`] = {};
      fireEvent.click(more(name));
      await answer('Remove');
      expect(await screen.findByText(done)).toBeInTheDocument();
    });

    it('keeps the result of a check open while it is read, and the menu under it', async () => {
      routes[`GET ${PAGE}/packet.pdf/compliance`] = { summary: 'Needs human review', page_count: 2, checks: [{ id: 'title', label: 'Document Title', status: 'pass', detail: 'Set' }] };
      await open();
      const check = more('Check Packet Accessibility: Packet PDF');
      fireEvent.click(check);
      const dialog = await screen.findByRole('dialog', { name: 'PDF Accessibility Check' });
      const close = within(dialog).getByRole('button', { name: 'Close' });
      fireEvent.focusOut(check, { relatedTarget: close });
      fireEvent.mouseDown(within(dialog).getByText('Document Title'));
      expect(screen.getByRole('dialog', { name: 'PDF Accessibility Check' })).toBeInTheDocument();
      fireEvent.click(close);
      expect(screen.queryByRole('dialog')).toBeNull();
      expect(screen.getByRole('region', { name: 'More agenda actions' })).toBeInTheDocument();
    });

    it('closes with Escape and returns to its button', async () => {
      await open();
      const item = more('Clone Agenda');
      item.focus();
      fireEvent.keyDown(item, { key: 'Escape' });
      expect(screen.queryByRole('region', { name: 'More agenda actions' })).not.toBeInTheDocument();
      await waitFor(() => expect(button('More Actions')).toHaveFocus());
    });
  });

  describe('meeting details and recording', () => {
    const URL = 'Meeting Media URL (optional)';
    const confirmed = () => screen.getByRole('checkbox', { name: /I have checked that the/ });

    it('says so when there is nothing to save', async () => {
      await open();
      fireEvent.click(button('Save Details'));
      expect(await screen.findByText('No changes to save.')).toBeInTheDocument();
      await waitFor(() => expect(document.getElementById('cd-announcer-polite')).toHaveTextContent('No changes to save'));
      expect(sentBodies(mockApi, 'PATCH', PAGE)).toEqual([]);
    });

    it('saves a new recording as a video whose captions are not confirmed', async () => {
      acceptChanges();
      await open();
      fill('Governing Body (required)', 'Planning Board');
      fill(URL, ' https://example.org/june ');
      fireEvent.click(button('Save Details'));
      expect(await screen.findByText('Saved.')).toBeInTheDocument();
      await waitFor(() => expect(document.getElementById('cd-announcer-polite')).toHaveTextContent('Meeting details saved'));
      expect(sentBodies(mockApi, 'PATCH', PAGE)).toEqual([{
        body: 'Planning Board', media_url: 'https://example.org/june', media_type: 'video', media_captions_confirmed: false,
      }]);
    });

    it('withdraws the captions check when the recording changes', async () => {
      Object.assign(agenda, { media_url: 'https://example.org/old', media_type: 'video', media_captions_confirmed: true });
      acceptChanges();
      await open();
      expect(confirmed()).toBeChecked();
      fill(URL, 'https://example.org/new');
      expect(confirmed()).not.toBeChecked();
      fireEvent.click(confirmed());
      fireEvent.click(button('Save Details'));
      await screen.findByText('Saved.');
      expect(sentBodies(mockApi, 'PATCH', PAGE)[0]).toMatchObject({ media_url: 'https://example.org/new', media_captions_confirmed: true });
    });

    it('asks for a transcript, not captions, for audio', async () => {
      Object.assign(agenda, { media_url: 'https://example.org/june', media_type: 'video' });
      acceptChanges();
      await open();
      expect(screen.getByLabelText('Caption file (WebVTT, .vtt)')).toBeInTheDocument();
      fill('Media Type', 'audio');
      expect(screen.queryByLabelText('Caption file (WebVTT, .vtt)')).not.toBeInTheDocument();
      fill('Transcript (required to publish)', 'Call to order.');
      fireEvent.click(button('Save Details'));
      await screen.findByText('Saved.');
      expect(sentBodies(mockApi, 'PATCH', PAGE)[0]).toMatchObject({ media_type: 'audio', media_transcript: 'Call to order.' });
    });

    it('keeps what was typed and marks the field when the server refuses', async () => {
      routes[`PATCH ${PAGE}`] = new ApiError('Date is not valid', 422, [{ loc: ['body', 'meeting_date'], msg: 'Not valid' }]);
      await open();
      fill('Meeting Date (required)', '2090-07-01');
      fireEvent.click(button('Save Details'));
      expect(await screen.findByRole('alert')).toHaveTextContent('Date is not valid');
      const date = screen.getByLabelText('Meeting Date (required)');
      await waitFor(() => expect(date).toHaveAttribute('aria-invalid', 'true'));
      expect(date).toHaveValue('2090-07-01');
    });

    it('uploads and removes a caption file', async () => {
      Object.assign(agenda, { media_url: 'https://example.org/june.mp4', media_type: 'video' });
      routes[`POST ${PAGE}/captions`] = ({ body }) => { agenda = { ...agenda, media_captions_name: body.get('file').name }; return agenda; };
      routes[`DELETE ${PAGE}/captions`] = () => { agenda = { ...agenda, media_captions_name: '' }; return agenda; };
      await open();
      fireEvent.change(screen.getByLabelText('Caption file (WebVTT, .vtt)'), { target: { files: [new File(['WEBVTT'], 'june.vtt')] } });
      expect(await screen.findByText('Caption file uploaded.')).toBeInTheDocument();
      expect(screen.getByText(/Current file: june\.vtt/)).toBeInTheDocument();
      fireEvent.click(button('Remove caption file'));
      await answer('Cancel');
      expect(apiCalls(mockApi, 'DELETE', `${PAGE}/captions`)).toHaveLength(0);
      fireEvent.click(button('Remove caption file'));
      await answer('Remove Caption File');
      expect(await screen.findByText('Caption file removed.')).toBeInTheDocument();
      expect(screen.queryByText(/Current file/)).not.toBeInTheDocument();
    });

    it('shows why a caption file was refused', async () => {
      Object.assign(agenda, { media_url: 'https://example.org/june.mp4', media_type: 'video' });
      routes[`POST ${PAGE}/captions`] = new ApiError('Caption files must be UTF-8 text', 400);
      await open();
      fireEvent.change(screen.getByLabelText('Caption file (WebVTT, .vtt)'), { target: { files: [new File(['x'], 'june.vtt')] } });
      expect(await screen.findByRole('alert')).toHaveTextContent('Caption files must be UTF-8 text');
    });
  });

  describe('public comments', () => {
    let comment;
    beforeEach(() => {
      comment = { id: 5, author_name: 'Sam', author_email: 'sam@example.org', author_username: 'sam1', item_title: 'Elm St paving', body: 'Please pave it', status: 'approved' };
      routes[`${PAGE}/comments`] = () => [comment];
    });

    it('hides and approves a comment', async () => {
      routes[`PATCH ${PAGE}/comments/5`] = ({ body }) => { comment = { ...comment, ...JSON.parse(body) }; return comment; };
      await open();
      expect(await screen.findByText('Re: Elm St paving')).toBeInTheDocument();
      fireEvent.click(button('Hide comment by Sam'));
      fireEvent.click(await screen.findByRole('button', { name: 'Approve comment by Sam' }));
      expect(await screen.findByRole('button', { name: 'Hide comment by Sam' })).toBeInTheDocument();
      expect(sentBodies(mockApi, 'PATCH', `${PAGE}/comments/5`)).toEqual([{ status: 'hidden' }, { status: 'approved' }]);
    });

    it('shows why a comment was not hidden or deleted', async () => {
      routes[`PATCH ${PAGE}/comments/5`] = new ApiError('Comment not found', 404);
      routes[`DELETE ${PAGE}/comments/5`] = new ApiError('Not available in the demo', 403);
      await open();
      fireEvent.click(await screen.findByRole('button', { name: 'Hide comment by Sam' }));
      expect(await screen.findByText('Comment not found')).toBeInTheDocument();
      fireEvent.click(button('Delete comment by Sam'));
      await answer('Delete Comment');
      expect(await screen.findByText('Not available in the demo')).toBeInTheDocument();
      expect(screen.getByText('Please pave it')).toBeInTheDocument();
    });
  });
});
