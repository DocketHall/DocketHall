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
import { hasUnsavedChanges } from '../../../core/unsavedChanges.js';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { browserRejections } from '../../../test/unhandled.js';
import { ApiError } from '../../../core/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import { useApi } from '../../../core/useApi.js';
import BacklogPage, { CreateTodoModal, isAgendaFinalized, recurrenceLabel } from '../BacklogPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const BACKLOG = '/api/agendas/backlog';
const todo = (id, title, fields = {}) => ({
  id, position: id, title, description: '', section: '', presenter: '', recommended_motion: '', fiscal_impact: '',
  revision_status: '', target_body: '', target_date: null, todo_status: 'open', assigned_to: '', recurrence: 'none',
  recurrence_month: null, source_agenda_id: null, source_agenda_title: '', source_item_id: null, council_sees: false, completed_at: null,
  folder: '', documents: [], ...fields,
});
const memo = { id: 40, position: 1, title: 'Cost memo', filename: 'memo.txt', content_type: 'text/plain', doc_type: 'TEXT', size_bytes: 2048 };

let items;
let routes;

beforeEach(() => {
  vi.useFakeTimers({ now: new Date(2030, 4, 15, 12, 0), toFake: ['Date'] });
  mockApi.mockReset();
  items = [
    todo(1, 'Repair the bridge', { target_body: 'Planning Board', target_date: '2030-05-15', assigned_to: 'Pat', folder: 'Capital', section: 'New Business', documents: [memo] }),
    todo(2, 'Approve minutes', { recurrence: 'every_agenda', target_body: 'Town Council' }),
    todo(3, 'Budget hearing', { target_date: '2030-05-16', description: 'Ask Sam for figures' }),
    todo(4, 'Old lease', { todo_status: 'done' }),
  ];
  routes = {
    [BACKLOG]: () => items,
    '/api/agendas': [
      { id: 7, title: 'June Meeting', meeting_date: '2030-06-04', status: 'In-Progress Agendas', finalized_at: null },
      { id: 8, title: 'Published Meeting', meeting_date: '2030-05-07', status: 'In-Progress Agendas', finalized_at: '2030-05-01T00:00:00Z' },
      { id: 9, title: 'Renamed Meeting', meeting_date: '2030-05-08', status: 'Finalized Agendas', finalized_at: null },
    ],
    '/api/agendas/preferences': { bodies: ['Town Council', 'Planning Board'], sections: ['New Business'], categories: [] },
  };
  serveApi(mockApi, routes, { anyQuery: true });
});

afterEach(() => { vi.useRealTimers(); });

const open = async (props = {}) => {
  render(<ToastProvider><BacklogPage onNavigate={vi.fn()} {...props} /></ToastProvider>);
  await screen.findByRole('button', { name: 'Mark Done Repair the bridge' });
};
const button = (name) => screen.getByRole('button', { name });
const fill = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const titles = () => screen.queryAllByRole('button', { name: /^Delete backlog item / })
  .map((b) => b.getAttribute('aria-label').replace('Delete backlog item ', ''));
const card = (title) => button(`Delete backlog item ${title}`).closest('.item-card');

describe('what the backlog shows', () => {
  it('lists open items with their status, repetition, due date, assignee and documents', async () => {
    await open();
    expect(titles()).toEqual(['Repair the bridge', 'Approve minutes', 'Budget hearing']);
    expect(screen.getByRole('tab', { name: 'Todos & Backlog (3)' })).toBeInTheDocument();
    const bridge = within(card('Repair the bridge'));
    for (const text of ['Due', 'One-time', 'Planning Board', 'Capital', 'Assigned: Pat', 'Section: New Business']) {
      expect(bridge.getByText(text)).toBeInTheDocument();
    }
    expect(bridge.getByText(/^Due: .*15.*2030/)).toBeInTheDocument();
    expect(bridge.getByRole('link', { name: 'Download Cost memo (opens in new tab)' }))
      .toHaveAttribute('href', '/api/agendas/backlog/documents/40/download');
    expect(within(card('Approve minutes')).getByText('Due')).toBeInTheDocument();
    expect(within(card('Budget hearing')).getByText('Open')).toBeInTheDocument();
  });

  it.each([
    ['due', ['Repair the bridge', 'Approve minutes']],
    ['recurring', ['Approve minutes']],
    ['done', ['Old lease']],
    ['all', ['Repair the bridge', 'Approve minutes', 'Budget hearing', 'Old lease']],
  ])('filters by status "%s"', async (status, expected) => {
    await open();
    fill('Status', status);
    expect(titles()).toEqual(expected);
  });

  it('filters by body and by folder, including items in no folder', async () => {
    await open();
    fill('Target Body', 'Planning Board');
    expect(titles()).toEqual(['Repair the bridge']);
    fill('Target Body', '');
    fill('Folder', '__unfiled__');
    expect(titles()).toEqual(['Approve minutes', 'Budget hearing']);
    fill('Folder', 'Capital');
    expect(titles()).toEqual(['Repair the bridge']);
  });

  it('searches titles, notes, assignees and folders', async () => {
    await open();
    for (const [text, expected] of [['BUDGET', 'Budget hearing'], ['sam', 'Budget hearing'], ['pat', 'Repair the bridge'], ['capital', 'Repair the bridge']]) {
      fill('Search', text);
      expect(titles()).toEqual([expected]);
    }
    fill('Search', 'nothing like this');
    expect(screen.getByText('No matching todos or backlog items.')).toBeInTheDocument();
  });

  it('shows why the backlog did not load and loads it on Try again', async () => {
    routes[BACKLOG] = new Error('Backlog offline');
    render(<ToastProvider><BacklogPage /></ToastProvider>);
    expect(await screen.findByText('Backlog offline')).toBeInTheDocument();
    expect(screen.queryByText('No matching todos or backlog items.')).not.toBeInTheDocument();
    routes[BACKLOG] = items;
    fireEvent.click(button('Try Again'));
    expect(await screen.findByRole('button', { name: 'Mark Done Repair the bridge' })).toBeInTheDocument();
    expect(screen.queryByText('Backlog offline')).not.toBeInTheDocument();
  });
});

describe('adding a backlog item', () => {
  const openForm = async () => {
    await open();
    fireEvent.click(screen.getByRole('tab', { name: '+ Add Todo Item' }));
    fill('Title (required)', '  Pave Elm St ');
    fill('Description / Notes', 'Two blocks');
  };

  it('sends every field and shows the new item in the list', async () => {
    await openForm();
    fill('Assigned To (optional)', 'Sam');
    fill('Target Body', 'Town Council');
    fill('Due / Pop-Up Date', '2030-07-01');
    fill('Recurrence', 'first_agenda_month');
    fill('Month', '7');
    fill('Suggested Section', 'New Business');
    fill('Presenter', 'Public Works');
    fill('Folder (optional)', 'Streets');
    fill('Recommended Motion', 'Move to approve');
    fill('Fiscal Impact', '$500');
    routes[`POST ${BACKLOG}`] = () => { items = [...items, todo(5, 'Pave Elm St', { folder: 'Streets' })]; return items; };
    fireEvent.click(button('Add to Backlog'));
    expect(await screen.findByRole('button', { name: 'Mark Done Pave Elm St' })).toBeInTheDocument();
    expect(sentBodies(mockApi, 'POST', BACKLOG)).toEqual([{
      title: 'Pave Elm St', description: 'Two blocks', section: 'New Business', presenter: 'Public Works',
      recommended_motion: 'Move to approve', fiscal_impact: '$500', target_body: 'Town Council', target_date: '2030-07-01',
      assigned_to: 'Sam', recurrence: 'first_agenda_month', recurrence_month: 7, folder: 'Streets',
    }]);
    fireEvent.click(screen.getByRole('tab', { name: '+ Add Todo Item' }));
    expect(screen.getByLabelText('Title (required)')).toHaveValue('');
  });

  it('keeps a half-typed item while the list is looked at, and asks before the page is left', async () => {
    await openForm();
    fireEvent.click(screen.getByRole('tab', { name: /^Todos & Backlog/ }));
    expect(screen.queryByRole('dialog')).toBeNull();
    fireEvent.click(screen.getByRole('tab', { name: '+ Add Todo Item' }));
    expect(screen.getByLabelText('Description / Notes')).toHaveValue('Two blocks');
    fireEvent.click(screen.getByRole('tab', { name: /^Todos & Backlog/ }));
    expect(hasUnsavedChanges('/app/agendas/queue/add')).toBe(false);
    expect(hasUnsavedChanges('/app/calendar-manage')).toBe(true);
  });

  it('sends no date or month for a one-time item without a due date', async () => {
    await openForm();
    routes[`POST ${BACKLOG}`] = () => items;
    fireEvent.click(button('Add to Backlog'));
    await waitFor(() => expect(sentBodies(mockApi, 'POST', BACKLOG))
      .toEqual([expect.objectContaining({ target_date: null, recurrence: 'none', recurrence_month: null })]));
  });

  it('keeps what was typed and marks the field when the server refuses', async () => {
    await openForm();
    routes[`POST ${BACKLOG}`] = Object.assign(new Error('Title is too long'), { detail: [{ loc: ['body', 'title'], msg: 'Too long' }] });
    fireEvent.click(button('Add to Backlog'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Title is too long');
    const field = screen.getByLabelText('Title (required)');
    await waitFor(() => expect(field).toHaveAttribute('aria-invalid', 'true'));
    expect(field).toHaveValue('  Pave Elm St ');
    expect(screen.getByLabelText('Description / Notes')).toHaveValue('Two blocks');
  });
});

describe('changing a backlog item', () => {
  it.each([
    ['title', /^Repair the bridge\. Click to edit title/, 'Title of Repair the bridge', 'Replace the bridge'],
    ['folder', /^Capital\. Click to edit folder/, 'Folder of Repair the bridge', 'Roads'],
    ['description', /Click to edit description of Repair the bridge$/, 'Description of Repair the bridge', 'Check the footings'],
  ])('saves an edited %s when the field is left', async (field, trigger, label, value) => {
    routes[`PATCH ${BACKLOG}/1`] = ({ body }) => { items = items.map((i) => (i.id === 1 ? { ...i, ...JSON.parse(body) } : i)); return items; };
    await open();
    fireEvent.click(button(trigger));
    fill(label, value);
    fireEvent.blur(screen.getByLabelText(label));
    // The typed words show while saving. "Saved" comes once the server's answer is in.
    await waitFor(() => expect(document.getElementById('cd-announcer-polite')).toHaveTextContent('Saved'));
    expect(await screen.findByRole('button', { name: new RegExp(`^${value}\\. Click to edit`) })).toBeInTheDocument();
    expect(sentBodies(mockApi, 'PATCH', `${BACKLOG}/1`)).toEqual([{ [field]: value }]);
  });

  it('shows why an edited title was refused', async () => {
    routes[`PATCH ${BACKLOG}/1`] = new Error('Backlog item not found');
    await open();
    fireEvent.click(button(/^Repair the bridge\. Click to edit title/));
    fill('Title of Repair the bridge', 'Replace the bridge');
    fireEvent.keyDown(screen.getByLabelText('Title of Repair the bridge'), { key: 'Enter' });
    expect(await screen.findByRole('alert')).toHaveTextContent('Backlog item not found');
  });

  it.each([
    ['Mark Done Repair the bridge', 1, 'done', 'Repair the bridge marked done'],
    ['Reopen Old lease', 4, 'open', 'Old lease reopened'],
  ])('sends the new status for "%s" and announces it', async (name, id, status, message) => {
    routes[`PATCH ${BACKLOG}/${id}`] = () => { items = items.map((i) => (i.id === id ? { ...i, todo_status: status } : i)); return items; };
    await open();
    fill('Status', 'all');
    fireEvent.click(button(name));
    await waitFor(() => expect(document.getElementById('cd-announcer-polite')).toHaveTextContent(message));
    expect(sentBodies(mockApi, 'PATCH', `${BACKLOG}/${id}`)).toEqual([{ todo_status: status }]);
    expect(screen.queryByRole('button', { name })).not.toBeInTheDocument();
  });

  it('deletes an item', async () => {
    routes[`DELETE ${BACKLOG}/1`] = () => { items = items.filter((i) => i.id !== 1); return items; };
    await open();
    fireEvent.click(button('Delete backlog item Repair the bridge'));
    await waitFor(() => expect(titles()).toEqual(['Approve minutes', 'Budget hearing']));
    expect(apiCalls(mockApi, 'DELETE', `${BACKLOG}/1`)).toHaveLength(1);
  });
});

describe('a refused change', () => {
  let restore;
  beforeEach(() => { restore = browserRejections(); });
  afterEach(() => restore());

  it.each([
    ['Mark Done Repair the bridge', 'PATCH', `${BACKLOG}/1`],
    ['Delete backlog item Repair the bridge', 'DELETE', `${BACKLOG}/1`],
    ['Remove document Cost memo', 'DELETE', `${BACKLOG}/1/documents/40`],
  ])('shows the reason and keeps the item after "%s"', async (name, method, path) => {
    routes[`${method} ${path}`] = new ApiError('Not available in the demo', 403);
    await open();
    fireEvent.click(button(name));
    expect(await screen.findByRole('alert')).toHaveTextContent('Not available in the demo');
    expect(button(name)).toBeInTheDocument();
  });
});

describe('putting an item on an agenda', () => {
  const assign = `${BACKLOG}/1/assign`;
  const assignTo = (choice) => {
    fill('Assign Repair the bridge to agenda', choice);
    fireEvent.click(screen.getByRole('button', { name: 'Add: Assign Repair the bridge to agenda' }));
  };
  const choices = (title) => within(screen.getByLabelText(`Assign ${title} to agenda`)).getAllByRole('option').map((o) => o.value);

  it('offers only agendas that are not finalized, and no copy of a repeating item', async () => {
    await open();
    expect(choices('Repair the bridge')).toEqual(['', 'move:7', 'copy:7']);
    expect(choices('Approve minutes')).toEqual(['', 'move:7']);
  });

  it('moves the item, updates the agendas and offers to open the agenda', async () => {
    const onNavigate = vi.fn();
    routes[`POST ${assign}`] = () => { items = items.slice(1); return items; };
    await open({ onNavigate });
    const agendasAsked = () => apiCalls(mockApi, 'GET', '/api/agendas?limit=500&offset=0').length;
    expect(agendasAsked()).toBe(1);
    assignTo('move:7');
    await waitFor(() => expect(titles()).toEqual(['Approve minutes', 'Budget hearing']));
    expect(sentBodies(mockApi, 'POST', assign)).toEqual([{ target_agenda_id: 7, copy: false }]);
    await waitFor(() => expect(agendasAsked()).toBe(2));
    fireEvent.click(button('Open'));
    expect(onNavigate).toHaveBeenCalledWith('#agendas/7');
  });

  it('copies the item and keeps it in the backlog', async () => {
    routes[`POST ${assign}`] = () => items;
    await open();
    assignTo('copy:7');
    expect(await screen.findByText('Copied "Repair the bridge" to "June Meeting"')).toBeInTheDocument();
    expect(sentBodies(mockApi, 'POST', assign)).toEqual([{ target_agenda_id: 7, copy: true }]);
    expect(titles()).toContain('Repair the bridge');
  });

  it('shows why the agenda refused the item', async () => {
    routes[`POST ${assign}`] = new Error('This agenda is published and cannot be changed. An administrator can reopen it.');
    await open();
    assignTo('move:7');
    expect(await screen.findByRole('alert')).toHaveTextContent('This agenda is published and cannot be changed. An administrator can reopen it.');
    expect(titles()).toContain('Repair the bridge');
    await waitFor(() => expect(screen.getByLabelText('Assign Repair the bridge to agenda')).toHaveValue(''));
  });
});

describe('documents of a backlog item', () => {
  const upload = `${BACKLOG}/3/documents`;
  const uploaded = () => apiCalls(mockApi, 'POST', upload).map(([, opts]) => opts.body.get('file').name);
  const accept = ({ body }) => {
    const { name } = body.get('file');
    if (name.endsWith('.exe')) throw new Error('Type not allowed');
    items = items.map((i) => (i.id === 3 ? { ...i, documents: [...i.documents, { ...memo, id: 50 + i.documents.length, title: name }] } : i));
    return items;
  };

  it('uploads a chosen file and lists it', async () => {
    routes[`POST ${upload}`] = accept;
    await open();
    fireEvent.change(screen.getByLabelText('Browse files for Budget hearing'), { target: { files: [new File(['x'], 'figures.txt')] } });
    expect(await screen.findByRole('link', { name: 'Download figures.txt (opens in new tab)' })).toBeInTheDocument();
    expect(uploaded()).toEqual(['figures.txt']);
  });

  it('uploads each dropped file and names the one that was refused', async () => {
    routes[`POST ${upload}`] = accept;
    await open();
    const files = [new File(['x'], 'bad.exe'), new File(['x'], 'good.txt')];
    fireEvent.drop(card('Budget hearing'), { dataTransfer: { files, types: ['Files'] } });
    expect(await screen.findByRole('link', { name: 'Download good.txt (opens in new tab)' })).toBeInTheDocument();
    expect(await screen.findByRole('alert')).toHaveTextContent('Not uploaded: "bad.exe": Type not allowed');
    expect(uploaded()).toEqual(['bad.exe', 'good.txt']);
  });

  it('removes a document', async () => {
    const path = `${BACKLOG}/1/documents/40`;
    routes[`DELETE ${path}`] = () => { items = items.map((i) => ({ ...i, documents: [] })); return items; };
    await open();
    fireEvent.click(button('Remove document Cost memo'));
    await waitFor(() => expect(screen.queryByText('Cost memo')).not.toBeInTheDocument());
    expect(apiCalls(mockApi, 'DELETE', path)).toHaveLength(1);
  });
});

describe('showing a follow-up to the council', () => {
  it('is offered only for one that comes from an agenda item', async () => {
    items = [todo(1, 'Mail a notice', { source_item_id: 70 }), todo(2, 'Order paper'), todo(3, 'Call them', { source_item_id: 71, council_sees: true })];
    render(<ToastProvider><BacklogPage onNavigate={vi.fn()} /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Show to Council: Mail a notice' }));
    await waitFor(() => expect(sentBodies(mockApi, 'PATCH', `${BACKLOG}/1`)).toEqual([{ council_sees: true }]));
    fireEvent.click(screen.getByRole('button', { name: 'Hide from Council: Call them' }));
    await waitFor(() => expect(sentBodies(mockApi, 'PATCH', `${BACKLOG}/3`)).toEqual([{ council_sees: false }]));
    expect(screen.queryByRole('button', { name: /Council: Order paper/ })).toBeNull();
  });
});

describe('creating a todo from an agenda item', () => {
  const context = { title: 'Follow up: Bridge', body: 'Planning Board', agendaId: 7, itemId: 70 };
  /** The page that the dialog was opened from. */
  const AgendaOnScreen = () => { useApi('/api/agendas/7'); return null; };
  const openModal = () => {
    const props = { onClose: vi.fn() };
    render(<ToastProvider><CreateTodoModal context={context} bodies={['Planning Board']} {...props} /></ToastProvider>);
    fill('Description / Notes', 'Call the engineer');
    return props;
  };

  it('starts from the item and links the todo to it', async () => {
    render(<AgendaOnScreen />);
    await act(async () => {}); // the agenda is here
    const { onClose } = openModal();
    expect(screen.getByLabelText('Title (required)')).toHaveValue('Follow up: Bridge');
    fill('Assigned To (optional)', 'Pat');
    fill('Due / Pop-Up Date', '2030-08-01');
    fill('Recurrence', 'first_agenda_month');
    fill('Month', '8');
    fill('Who Sees It', 'council');
    fireEvent.click(button('Create Todo'));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    await waitFor(() => expect(apiCalls(mockApi, 'GET', '/api/agendas/7')).toHaveLength(2));
    expect(sentBodies(mockApi, 'POST', BACKLOG)).toEqual([{
      title: 'Follow up: Bridge', description: 'Call the engineer', assigned_to: 'Pat', target_body: 'Planning Board',
      target_date: '2030-08-01', recurrence: 'first_agenda_month', recurrence_month: 8, source_agenda_id: 7, source_item_id: 70,
      council_sees: true,
    }]);
  });

  it('stays open with the notes when the server refuses', async () => {
    routes[`POST ${BACKLOG}`] = new Error('Item title is required');
    const { onClose } = openModal();
    fireEvent.click(button('Create Todo'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Item title is required');
    expect(screen.getByLabelText('Description / Notes')).toHaveValue('Call the engineer');
    expect(onClose).not.toHaveBeenCalled();
  });

  it('asks before what was typed is lost, and sends nothing when cancelled', async () => {
    const { onClose } = openModal();
    fireEvent.click(button('Cancel'));
    fireEvent.click(await screen.findByRole('button', { name: 'Discard changes' }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(mockApi).not.toHaveBeenCalled();
  });
});

describe('labels', () => {
  it.each([
    [{ recurrence: 'every_agenda' }, 'Every Agenda'],
    [{ recurrence: 'monthly' }, 'Monthly'],
    [{ recurrence: 'quarterly' }, 'Quarterly'],
    [{ recurrence: 'yearly' }, 'Yearly'],
    [{ recurrence: 'first_agenda_month', recurrence_month: 3 }, '1st Agenda in March'],
    [{ recurrence: 'none' }, 'One-time'],
  ])('describes the repetition %o', (item, label) => {
    expect(recurrenceLabel(item)).toBe(label);
  });

  it('treats an agenda as finalized by its date or its category', () => {
    expect(isAgendaFinalized({ status: 'In-Progress Agendas', finalized_at: null })).toBe(false);
    expect(isAgendaFinalized({ status: 'In-Progress Agendas', finalized_at: '2030-05-01T00:00:00Z' })).toBe(true);
    expect(isAgendaFinalized({ status: 'Finalized Agendas', finalized_at: null })).toBe(true);
    const categories = [{ name: 'Posted', warn_on_leave: true }, { name: 'Draft', warn_on_leave: false }];
    expect(isAgendaFinalized({ status: 'Posted', finalized_at: null }, categories)).toBe(true);
    expect(isAgendaFinalized({ status: 'Draft', finalized_at: null }, categories)).toBe(false);
  });
});
