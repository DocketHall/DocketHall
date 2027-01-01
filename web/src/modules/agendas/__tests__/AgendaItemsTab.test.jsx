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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { browserRejections } from '../../../test/unhandled.js';
import { ApiError } from '../../../core/api.js';
import { rowAction } from '../../../test/rowMenu.js';
import { ToastProvider } from '../../../core/toast.jsx';
import { useApi } from '../../../core/useApi.js';
import AgendaItemsTab from '../AgendaItemsTab.jsx';
import AddItemCard from '../items/AddItemCard.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const item = (id, position, title) => ({ id, position, title, section: '', documents: [] });
const initial = { id: 7, items: [item(1, 1, 'Minutes'), item(2, 2, 'Budget report')] };

function Harness() {
  const [agenda, setAgenda] = useState(initial);
  return (
    <AgendaItemsTab agenda={agenda} agendasList={[]} configuredBodies={[]} configuredSections={[]} onAgendaUpdated={setAgenda} />
  );
}

beforeEach(() => { mockApi.mockReset(); });

describe('item names, order and errors', () => {
  it('names item actions after their item', () => {
    render(<Harness />);
    fireEvent.click(screen.getByRole('button', { name: 'More actions for item Budget report' }));
    for (const name of ['Remove Item: Budget report', 'Move to Backlog: Budget report', 'Create Todo: Budget report']) {
      expect(screen.getByRole('menuitem', { name })).toBeTruthy();
    }
  });

  it('gives each item a heading, one level below that of its section', () => {
    render(<AgendaItemsTab agenda={{ id: 7, items: [{ ...item(1, 1, 'Minutes'), section: 'Consent' }, item(2, 2, 'Budget report')] }} agendasList={[]} configuredBodies={[]} configuredSections={['Consent']} onAgendaUpdated={vi.fn()} />);
    expect(screen.getByRole('heading', { level: 2, name: 'Consent' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 3, name: '1. Minutes' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: '2. Budget report' })).toBeInTheDocument();
  });

  it('keeps focus on the reorder button at the edge and announces the new position', async () => {
    mockApi.mockResolvedValue({ id: 7, items: [item(2, 1, 'Budget report'), item(1, 2, 'Minutes')] });
    render(<Harness />);
    const up = screen.getByRole('button', { name: 'Move item "Budget report" up' });
    up.focus();
    fireEvent.click(up);
    await waitFor(() => expect(document.getElementById('cd-announcer-polite').textContent)
      .toBe('Budget report moved to position 1 of 2'));
    const after = screen.getByRole('button', { name: 'Move item "Budget report" up' });
    await waitFor(() => expect(document.activeElement).toBe(after));
    expect(after.getAttribute('aria-disabled')).toBe('true');
    expect(after.disabled).toBe(false);
  });

  it('shows a server error on the form and marks the field', async () => {
    mockApi.mockRejectedValue(Object.assign(new Error('Title is too long'), { detail: [{ loc: ['body', 'title'], msg: 'Too long' }] }));
    render(<Harness />);
    const field = screen.getByLabelText('Item Title (required)');
    fireEvent.change(field, { target: { value: 'x' } });
    fireEvent.submit(field.closest('form'));
    expect((await screen.findByRole('alert')).textContent).toBe('Title is too long');
    await waitFor(() => expect(field.getAttribute('aria-invalid')).toBe('true'));
    await waitFor(() => expect(document.activeElement).toBe(field));
  });
});

describe('an agenda that is final', () => {
  const show = (change) => render(
    <ToastProvider>
      <AgendaItemsTab
        agenda={{ ...initial, items: [{ ...item(1, 1, 'Minutes'), section: 'Consent' }], ...change }}
        agendasList={[{ id: 8, title: 'July Meeting', meeting_date: null, status: 'Drafts', finalized_at: null }]}
        configuredBodies={[]} configuredSections={[]} onAgendaUpdated={() => {}}
      />
    </ToastProvider>,
  );

  it('takes the focus to the form for a late item', async () => {
    show({ status: 'Finalized Agendas', finalized_at: '2026-06-01T00:00:00Z', meeting_date: '2090-06-20' });
    const opener = screen.getByRole('button', { name: 'Add a Late Item' });
    opener.focus();
    fireEvent.click(opener);
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Add a Late Item' })).toHaveFocus());
  });

  it('takes no dropped files where it offers no upload', () => {
    show({ status: 'Finalized Agendas', finalized_at: '2026-06-01T00:00:00Z' });
    const card = document.getElementById('agenda-item-1');
    const drop = new Event('drop', { bubbles: true, cancelable: true });
    drop.dataTransfer = { files: [new File(['x'], 'memo.pdf')], types: ['Files'] };
    fireEvent(card, drop);
    expect(drop.defaultPrevented).toBe(false);
    expect(mockApi).not.toHaveBeenCalled();
  });
  const MOVING = ['Remove Item: Minutes', 'Move to Backlog: Minutes', 'Move item "Minutes" up', 'Move section "Consent" down'];
  const names = () => {
    if (!screen.queryByRole('menu')) fireEvent.click(screen.getByRole('button', { name: 'More actions for item Minutes' }));
    return [...screen.getAllByRole('button', { hidden: true }), ...screen.getAllByRole('menuitem')].map((b) => b.getAttribute('aria-label') || b.textContent);
  };
  const transfers = () => {
    fireEvent.click(screen.getByRole('menuitem', { name: /to Another Agenda: Minutes/ }));
    return [...document.querySelectorAll('.item-move-select optgroup')].map((g) => g.label);
  };

  it('offers wording and copying, but nothing that adds, removes or moves an item', () => {
    show({ finalized_at: '2026-05-01T00:00:00Z' });
    expect(names().filter((n) => MOVING.includes(n))).toEqual([]);
    expect(screen.queryByLabelText('Item Title (required)')).toBeNull();
    expect(screen.getByText(/items cannot be removed or put in another order/)).toBeTruthy();
    expect(names()).toContain('Create Todo: Minutes');
    expect(transfers()).toEqual(['Copy to…']);
    expect(document.querySelectorAll('.drag-handle')).toHaveLength(document.querySelectorAll('.doc-row .drag-handle').length);
  });

  it('offers them all on a draft', () => {
    show({ finalized_at: null, status: 'Drafts' });
    expect(names().filter((n) => MOVING.includes(n))).toHaveLength(MOVING.length);
    expect(screen.getByLabelText('Item Title (required)')).toBeTruthy();
    expect(transfers()).toEqual(['Move to…', 'Copy to…']);
  });
});

describe('working on the items of an agenda', () => {
  const ITEMS = '/api/agendas/7/items';
  const memo = { id: 40, position: 1, title: 'Memo', filename: 'memo.txt', doc_type: 'TEXT', size_bytes: 10, alt_text: '' };
  const map = { id: 41, position: 2, title: 'Map', filename: 'map.png', doc_type: 'PNG', size_bytes: 10, alt_text: '' };
  const start = {
    id: 7, title: 'June Meeting', body: 'Town Council', media_url: 'https://example.org/june', status: 'In-Progress Agendas', finalized_at: null,
    items: [
      { ...item(1, 1, 'Minutes'), section: 'Consent', documents: [memo, map] },
      { ...item(2, 2, 'Payroll'), section: 'Consent', presenter: 'Pat', recommended_motion: 'Move to approve', fiscal_impact: '$100' },
      { ...item(3, 3, 'Elm St paving'), section: 'New Business' },
    ],
  };
  const otherAgendas = [
    { id: 7, title: 'June Meeting', meeting_date: '2030-06-04', status: 'In-Progress Agendas', finalized_at: null },
    { id: 8, title: 'July Meeting', meeting_date: null, status: 'In-Progress Agendas', finalized_at: null },
    { id: 9, title: 'Published Meeting', meeting_date: null, status: 'In-Progress Agendas', finalized_at: '2030-05-01T00:00:00Z' },
    { id: 10, title: 'May Meeting', meeting_date: null, status: 'Finalized Agendas', finalized_at: null },
  ];
  const FINAL = 'This agenda is published and cannot be changed. An administrator can reopen it.';
  const after = (change) => ({ ...start, items: change(start.items) });
  let routes;
  let props;
  let restore;

  function Page() {
    const [agenda, setAgenda] = useState(start);
    return (
      <ToastProvider>
        <AgendaItemsTab agenda={agenda} agendasList={otherAgendas} configuredBodies={['Town Council']} configuredSections={['Consent']} onAgendaUpdated={setAgenda} {...props} />
      </ToastProvider>
    );
  }

  beforeEach(() => {
    routes = {};
    serveApi(mockApi, routes);
    props = { onNavigate: vi.fn(), onOpenImportDialog: vi.fn() };
    restore = browserRejections();
  });
  afterEach(() => restore());

  const button = (name) => screen.getByRole('button', { name });
  const fill = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  const itemTitles = () => screen.queryAllByRole('button', { name: /Click to edit item title/ }).map((el) => el.textContent);
  const cardOf = (title) => button(`More actions for item ${title}`).closest('.item-card');

  it('groups items under their sections and shows the details of each', () => {
    render(<Page />);
    expect(itemTitles()).toEqual(['Minutes', 'Payroll', 'Elm St paving']);
    expect(screen.getByText('(2 items)')).toBeInTheDocument();
    expect(screen.getByText('(1 item)')).toBeInTheDocument();
    for (const [detail, text] of [['presenter', 'Pat'], ['recommended motion', 'Move to approve'], ['fiscal impact', '$100']]) {
      expect(screen.getAllByTitle(new RegExp(`^Click to edit ${detail} for`)).map((el) => el.textContent)).toContain(text);
    }
    expect(screen.getByRole('link', { name: 'View PDF: Memo (opens in new tab)' })).toHaveAttribute('href', '/api/agendas/7/documents/40/pdf');
    expect(screen.getByRole('link', { name: 'Original: Memo (opens in new tab)' })).toHaveAttribute('href', '/api/agendas/7/documents/40/download');
  });

  it('collapses one item, one section or everything', () => {
    render(<Page />);
    fireEvent.click(button('Collapse item "Minutes"'));
    expect(screen.queryByRole('button', { name: 'More actions for item Minutes' })).not.toBeInTheDocument();
    expect(screen.getByText('(2 docs)')).toBeInTheDocument();
    fireEvent.click(button('Expand item "Minutes"'));
    expect(button('More actions for item Minutes')).toBeInTheDocument();
    fireEvent.click(button('Collapse section "Consent"'));
    expect(itemTitles()).toEqual(['Elm St paving']);
    fireEvent.click(button('Expand All'));
    expect(itemTitles()).toEqual(['Minutes', 'Payroll', 'Elm St paving']);
    fireEvent.click(button('Collapse All'));
    expect(itemTitles()).toEqual([]);
    expect(button('Expand section "New Business"')).toBeInTheDocument();
  });

  it('adds an item with every field, and keeps only the section for the next one', async () => {
    routes[`POST ${ITEMS}`] = after((items) => [...items, item(4, 4, 'Oakridge plat')]);
    render(<Page />);
    fill('Section', 'Consent');
    fill('Item Title (required)', ' Oakridge plat ');
    fill('Summary / Notes (optional)', 'Second reading');
    fill('Presenter (optional)', 'Sam');
    fill('Recommended Motion (optional)', 'Move to adopt');
    fill('Fiscal Impact (optional)', 'None');
    fireEvent.click(button('Add Item'));
    await waitFor(() => expect(itemTitles()).toContain('Oakridge plat'));
    expect(sentBodies(mockApi, 'POST', ITEMS)).toEqual([{
      title: 'Oakridge plat', description: 'Second reading', section: 'Consent', presenter: 'Sam',
      recommended_motion: 'Move to adopt', fiscal_impact: 'None', revision_status: '',
    }]);
    expect(screen.getByLabelText('Item Title (required)')).toHaveValue('');
    expect(screen.getByLabelText('Presenter (optional)')).toHaveValue('');
    expect(screen.getByLabelText('Section')).toHaveValue('Consent');
  });

  describe('a file with a new item', () => {
    const NEW = `${ITEMS}/4/documents`;
    const add = (name) => {
      fill('Item Title (required)', 'Oakridge plat');
      fireEvent.change(screen.getByLabelText('File (optional)'), { target: { files: [new File(['x'], name)] } });
    };
    beforeEach(() => { routes[`POST ${ITEMS}`] = after((items) => [...items, item(4, 4, 'Oakridge plat')]); });

    it('goes to that item, with the description of a picture', async () => {
      routes[`POST ${NEW}`] = after((items) => [...items, { ...item(4, 4, 'Oakridge plat'), documents: [{ ...map, id: 50, title: 'Plat' }] }]);
      render(<Page />);
      add('plat.png');
      fill('What the picture shows', 'The plat');
      fireEvent.click(button('Add Item'));
      expect(await screen.findByRole('button', { name: 'Remove document Plat' })).toBeInTheDocument();
      const [[, { body }]] = apiCalls(mockApi, 'POST', NEW);
      expect([body.get('file').name, body.get('alt_text')]).toEqual(['plat.png', 'The plat']);
      expect(screen.queryByLabelText('What the picture shows')).not.toBeInTheDocument();
    });

    it('says that the item is there when its file was refused', async () => {
      routes[`POST ${NEW}`] = new ApiError('Too large.', 400);
      render(<Page />);
      add('plat.txt');
      fireEvent.click(button('Add Item'));
      expect(await screen.findByRole('alert')).toHaveTextContent('"Oakridge plat" was added, but not its file: Too large.');
      expect(itemTitles()).toContain('Oakridge plat');
      expect(screen.getByLabelText('Item Title (required)')).toHaveValue('');
    });
  });

  it('asks to describe a picture before a late item is sent', async () => {
    render(<ToastProvider><AddItemCard late agenda={start} onAgendaUpdated={() => {}} /></ToastProvider>);
    fill('Item Title (required)', 'Water main');
    fireEvent.change(screen.getByLabelText('File (optional)'), { target: { files: [new File(['x'], 'main.png')] } });
    fireEvent.click(button('Add Late Item'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Describe the picture.');
    expect(mockApi.mock.calls.filter(([, o]) => o?.method === 'POST')).toEqual([]);
  });

  it.each([['2020-01-01', 1], ['2090-01-01', 0]])('offers the city code and records only after the meeting (%s)', (day, count) => {
    render(<ToastProvider><AgendaItemsTab agenda={{ ...start, items: [start.items[2]], meeting_date: day }} agendasList={[]} configuredBodies={[]} configuredSections={[]} onAgendaUpdated={() => {}} /></ToastProvider>);
    expect(screen.queryAllByText('After the Vote: City Code and Records')).toHaveLength(count);
  });

  it('keeps the new item in the form when the agenda is finalized', async () => {
    routes[`POST ${ITEMS}`] = new ApiError(FINAL, 400);
    render(<Page />);
    fill('Item Title (required)', 'Late item');
    fill('Presenter (optional)', 'Sam');
    fireEvent.click(button('Add Item'));
    expect(await screen.findByRole('alert')).toHaveTextContent(FINAL);
    expect(screen.getByLabelText('Item Title (required)')).toHaveValue('Late item');
    expect(screen.getByLabelText('Presenter (optional)')).toHaveValue('Sam');
  });

  it.each([
    ['title', 'Minutes. Click to edit item title 1', 'Item title 1', 'May minutes'],
    ['section', 'Consent. Click to edit section of Minutes', 'Section of Minutes', 'Reports'],
    ['description', 'Add summary or notes…. Click to edit summary or notes for Minutes', 'Summary or notes for Minutes', 'As corrected'],
    ['video_timestamp', 'e.g. 12:30. Click to edit video timestamp for Minutes', 'Video timestamp for Minutes', '4:10'],
  ])('saves an edited %s when the field is left', async (field, trigger, label, value) => {
    routes[`PATCH ${ITEMS}/1`] = ({ body }) => after((items) => items.map((i) => (i.id === 1 ? { ...i, ...JSON.parse(body) } : i)));
    render(<Page />);
    fireEvent.click(button(trigger));
    fill(label, value);
    fireEvent.blur(screen.getByLabelText(label));
    // The typed words show while saving. "Saved" comes once the server's answer is in.
    await waitFor(() => expect(document.getElementById('cd-announcer-polite')).toHaveTextContent('Saved'));
    expect(await screen.findByRole('button', { name: new RegExp(`^${value}\\. Click to edit`) })).toBeInTheDocument();
    expect(sentBodies(mockApi, 'PATCH', `${ITEMS}/1`)).toEqual([{ [field]: value }]);
  });

  it('marks an item as revised', async () => {
    routes[`PATCH ${ITEMS}/3`] = after((items) => items.map((i) => (i.id === 3 ? { ...i, revision_status: 'revised' } : i)));
    render(<Page />);
    fireEvent.click(rowAction('Mark as Revised: Elm St paving'));
    expect(await screen.findByText('revised')).toBeInTheDocument();
    expect(sentBodies(mockApi, 'PATCH', `${ITEMS}/3`)).toEqual([{ revision_status: 'revised' }]);
  });

  it.each([
    ['up', 1],
    ['down', 3],
  ])('moves an item %s by one position', async (direction, position) => {
    routes[`PATCH ${ITEMS}/2`] = start;
    render(<Page />);
    fireEvent.click(button(`Move item "Payroll" ${direction}`));
    await waitFor(() => expect(document.getElementById('cd-announcer-polite')).toHaveTextContent(`Payroll moved to position ${position} of 3`));
    expect(sentBodies(mockApi, 'PATCH', `${ITEMS}/2`)).toEqual([{ position }]);
  });

  it.each(['Move section "New Business" up', 'Move section "Consent" down'])('sends the whole item order for "%s"', async (name) => {
    routes[`POST ${ITEMS}/reorder`] = after(([a, b, c]) => [c, a, b]);
    render(<Page />);
    fireEvent.click(button(name));
    await waitFor(() => expect(itemTitles()).toEqual(['Elm St paving', 'Minutes', 'Payroll']));
    expect(sentBodies(mockApi, 'POST', `${ITEMS}/reorder`)).toEqual([{ item_ids: [3, 1, 2] }]);
  });

  it('does not move the first section up or the last one down', () => {
    render(<Page />);
    fireEvent.click(button('Move section "Consent" up'));
    fireEvent.click(button('Move section "New Business" down'));
    expect(mockApi).not.toHaveBeenCalled();
  });

  const data = () => ({ types: [], files: [], setData: vi.fn(), effectAllowed: '', dropEffect: '' });
  const drag = (from, to) => {
    const dataTransfer = data();
    fireEvent.dragStart(from, { dataTransfer });
    fireEvent.dragOver(to, { dataTransfer });
    fireEvent.drop(to, { dataTransfer });
    fireEvent.dragEnd(from, { dataTransfer });
  };

  it('puts a dragged item after the one it is dropped on, in that section', async () => {
    routes[`PATCH ${ITEMS}/1`] = start;
    render(<Page />);
    drag(cardOf('Minutes'), cardOf('Elm St paving'));
    await waitFor(() => expect(sentBodies(mockApi, 'PATCH', `${ITEMS}/1`)).toEqual([{ position: 3, section: 'New Business' }]));
  });

  it('reorders sections and moves documents by dragging', async () => {
    routes[`POST ${ITEMS}/reorder`] = start;
    routes[`PATCH ${ITEMS}/1/documents/40`] = start;
    render(<Page />);
    const sectionOf = (title) => cardOf(title).closest('.section-group');
    drag(sectionOf('Minutes'), sectionOf('Elm St paving'));
    await waitFor(() => expect(sentBodies(mockApi, 'POST', `${ITEMS}/reorder`)).toEqual([{ item_ids: [3, 1, 2] }]));
    const doc = (title) => button(`Remove document ${title}`).closest('li');
    drag(doc('Memo'), doc('Map'));
    await waitFor(() => expect(sentBodies(mockApi, 'PATCH', `${ITEMS}/1/documents/40`)).toEqual([{ position: 2 }]));
    drag(doc('Memo'), cardOf('Payroll'));
    await waitFor(() => expect(sentBodies(mockApi, 'PATCH', `${ITEMS}/1/documents/40`)[1]).toEqual({ target_item_id: 2, position: 1 }));
  });

  describe('taking an item off the agenda', () => {
    it.each([
      ['Remove Item: Minutes', 'DELETE', `${ITEMS}/1`],
      ['Move to Backlog: Minutes', 'POST', `${ITEMS}/1/move-to-backlog`],
    ])('does "%s" and shows the items that are left', async (name, method, path) => {
      routes[`${method} ${path}`] = after((items) => items.slice(1));
      render(<Page />);
      fireEvent.click(rowAction(name));
      await waitFor(() => expect(itemTitles()).toEqual(['Payroll', 'Elm St paving']));
      expect(apiCalls(mockApi, method, path)).toHaveLength(1);
    });

    it.each([
      ['Remove Item: Minutes', 'DELETE', `${ITEMS}/1`],
      ['Move to Backlog: Minutes', 'POST', `${ITEMS}/1/move-to-backlog`],
      ['Remove document Memo', 'DELETE', `${ITEMS}/1/documents/40`],
      ['Move section "New Business" up', 'POST', `${ITEMS}/reorder`],
    ])('shows the refusal of a finalized agenda and changes nothing: %s', async (name, method, path) => {
      routes[`${method} ${path}`] = new ApiError(FINAL, 400);
      render(<Page />);
      fireEvent.click(rowAction(name));
      expect(await screen.findByRole('alert')).toHaveTextContent(FINAL);
      expect(itemTitles()).toEqual(['Minutes', 'Payroll', 'Elm St paving']);
      expect(button('Remove document Memo')).toBeInTheDocument();
    });
  });

  describe('moving to another agenda', () => {
    const itemSelect = 'Move or copy item to another agenda: Minutes';
    const sectionSelect = 'Move or copy section to another agenda: Consent';

    const show = (label) => fireEvent.click(rowAction(label === itemSelect ? 'Move or Copy to Another Agenda: Minutes' : 'Move or Copy Section: Consent'));
    const choose = (label, choice) => {
      show(label);
      fill(label, choice);
      fireEvent.click(button(`Move or Copy: ${label}`));
    };

    it('offers other agendas that are not finalized', () => {
      render(<Page />);
      show(itemSelect);
      const values = within(screen.getByLabelText(itemSelect)).getAllByRole('option').map((o) => o.value);
      expect(values).toEqual(['', 'move:8', 'copy:8']);
    });

    it.each([
      [itemSelect, 'move:8', `${ITEMS}/1/move`, { target_agenda_id: 8, copy: false }, 'Moved "Minutes" to "July Meeting"'],
      [itemSelect, 'copy:8', `${ITEMS}/1/move`, { target_agenda_id: 8, copy: true }, 'Copied "Minutes" to "July Meeting"'],
      [sectionSelect, 'move:8', '/api/agendas/7/sections/move', { section: 'Consent', target_agenda_id: 8, copy: false }, 'Moved section "Consent" (2 items) to "July Meeting"'],
      [sectionSelect, 'copy:8', '/api/agendas/7/sections/move', { section: 'Consent', target_agenda_id: 8, copy: true }, 'Copied section "Consent" (2 items) to "July Meeting"'],
    ])('sends the choice once its button is pressed: %s, %s', async (label, choice, path, body, done) => {
      routes[`POST ${path}`] = start;
      render(<Page />);
      choose(label, choice);
      expect(await screen.findByText(done)).toBeInTheDocument();
      expect(sentBodies(mockApi, 'POST', path)).toEqual([body]);
      fireEvent.click(button('Open'));
      expect(props.onNavigate).toHaveBeenCalledWith('#agendas/8');
    });

    it('counts every item of a section that appears in two places, because all of them move', async () => {
      start.items.push({ ...item(4, 4, 'Late payroll'), section: 'Consent' });
      try {
        render(<Page />);
        fireEvent.click(screen.getAllByRole('button', { name: 'More actions for section Consent' })[1]);
        fireEvent.click(screen.getByRole('menuitem', { name: 'Move or Copy Section: Consent' }));
        fireEvent.change(screen.getByLabelText(sectionSelect), { target: { value: 'move:8' } });
        fireEvent.click(button(`Move or Copy: ${sectionSelect}`));
        expect(await screen.findByText('Moved section "Consent" (3 items) to "July Meeting"')).toBeInTheDocument();
      } finally {
        start.items.pop();
      }
    });

    it('shows why the other agenda refused the item', async () => {
      routes[`POST ${ITEMS}/1/move`] = new ApiError(FINAL, 400);
      render(<Page />);
      choose(itemSelect, 'move:8');
      expect(await screen.findByRole('alert')).toHaveTextContent(FINAL);
      expect(itemTitles()).toContain('Minutes');
    });
  });

  describe('documents', () => {
    const DOCS = `${ITEMS}/1/documents`;
    const uploads = () => apiCalls(mockApi, 'POST', DOCS).map(([, { body }]) => (
      { file: body.get('file').name, title: body.get('title'), alt_text: body.get('alt_text') }));
    const choose = (name) => {
      const input = screen.getByLabelText('Attachment file (required) for Minutes');
      fireEvent.change(input, { target: { files: [new File(['x'], name)] } });
      return input;
    };
    const upload = (input) => fireEvent.submit(input.closest('form'));

    it('uploads a picture with its title and description', async () => {
      routes[`POST ${DOCS}`] = after((items) => items.map((i) => (i.id === 1 ? { ...i, documents: [...i.documents, { ...map, id: 42, title: 'Site plan' }] } : i)));
      render(<Page />);
      expect(screen.queryByLabelText('Image description')).not.toBeInTheDocument();
      const input = choose('site.png');
      fill('Document title (optional) for Minutes', 'Site plan');
      fill('Image description', 'Plan of the site');
      upload(input);
      expect(await screen.findByRole('button', { name: 'Remove document Site plan' })).toBeInTheDocument();
      expect(uploads()).toEqual([{ file: 'site.png', title: 'Site plan', alt_text: 'Plan of the site' }]);
      await waitFor(() => expect(screen.getByLabelText('Document title (optional) for Minutes')).toHaveValue(''));
    });

    it('sends the file once and warns from the check that came back with it', async () => {
      const files = vi.spyOn(globalThis, 'fetch');
      routes[`POST ${DOCS}`] = () => ({ ...start, upload_check: { compliant: false, reason: '' } });
      render(<Page />);
      upload(choose('plan.pdf'));
      expect(await screen.findByText(/"plan.pdf" was uploaded, but did not pass/)).toBeInTheDocument();
      expect(uploads()).toHaveLength(1);
      expect(files).not.toHaveBeenCalled();
      files.mockRestore();
    });

    it('keeps the typed title when the upload is refused', async () => {
      routes[`POST ${DOCS}`] = new ApiError(FINAL, 400);
      render(<Page />);
      fill('Document title (optional) for Minutes', 'Staff report');
      upload(choose('report.txt'));
      expect(await screen.findByRole('alert')).toHaveTextContent(`Not uploaded: "report.txt": ${FINAL}`);
      expect(screen.getByLabelText('Document title (optional) for Minutes')).toHaveValue('Staff report');
    });

    it('saves the description of a picture, and keeps it when refused', async () => {
      routes[`PATCH ${DOCS}/41`] = new ApiError(FINAL, 400);
      render(<Page />);
      expect(screen.getByText('Needed before this agenda can be published.')).toBeInTheDocument();
      fill('Image description for Map', 'Map of Elm St');
      fireEvent.click(button('Save description: Map'));
      expect(await screen.findByRole('alert')).toHaveTextContent(FINAL);
      expect(screen.getByLabelText('Image description for Map')).toHaveValue('Map of Elm St');
      routes[`PATCH ${DOCS}/41`] = after((items) => items.map((i) => ({ ...i, documents: i.documents.map((d) => (d.id === 41 ? { ...d, alt_text: 'Map of Elm St' } : d)) })));
      fireEvent.click(button('Save description: Map'));
      await waitFor(() => expect(screen.queryByText('Needed before this agenda can be published.')).not.toBeInTheDocument());
      expect(sentBodies(mockApi, 'PATCH', `${DOCS}/41`)[1]).toEqual({ alt_text: 'Map of Elm St' });
    });

    it('renames a document', async () => {
      routes[`PATCH ${DOCS}/40`] = start;
      render(<Page />);
      fireEvent.click(button('Memo. Click to edit document title Memo'));
      fill('Document title Memo', 'Cost memo');
      fireEvent.keyDown(screen.getByLabelText('Document title Memo'), { key: 'Enter' });
      await waitFor(() => expect(sentBodies(mockApi, 'PATCH', `${DOCS}/40`)).toEqual([{ title: 'Cost memo' }]));
    });

    it.each([
      ['Move document "Memo" down', 40, 2],
      ['Move document "Map" up', 41, 1],
    ])('changes the order with "%s"', async (name, id, position) => {
      routes[`PATCH ${DOCS}/${id}`] = after((items) => items.map((i) => (i.id === 1 ? { ...i, documents: [map, memo] } : i)));
      render(<Page />);
      fireEvent.click(button(name));
      await waitFor(() => expect(button('Move document "Map" up')).toHaveAttribute('aria-disabled', 'true'));
      expect(sentBodies(mockApi, 'PATCH', `${DOCS}/${id}`)).toEqual([{ position }]);
    });

    it('moves a document to another item', async () => {
      const label = 'Move document "Memo" to another agenda item';
      routes[`PATCH ${DOCS}/40`] = after(([a, b, c]) => [{ ...a, documents: [map] }, { ...b, documents: [memo] }, c]);
      render(<Page />);
      fill(label, '2');
      expect(apiCalls(mockApi, 'PATCH', `${DOCS}/40`)).toHaveLength(0);
      fireEvent.click(button(`Move: ${label}`));
      await waitFor(() => expect(within(cardOf('Payroll')).getByRole('button', { name: 'Remove document Memo' })).toBeInTheDocument());
      expect(sentBodies(mockApi, 'PATCH', `${DOCS}/40`)).toEqual([{ target_item_id: 2, position: 1 }]);
    });

    it('removes a document', async () => {
      routes[`DELETE ${DOCS}/40`] = after((items) => items.map((i) => ({ ...i, documents: [] })));
      render(<Page />);
      fireEvent.click(button('Remove document Memo'));
      await waitFor(() => expect(screen.queryByRole('button', { name: 'Remove document Memo' })).not.toBeInTheDocument());
      expect(apiCalls(mockApi, 'DELETE', `${DOCS}/40`)).toHaveLength(1);
    });
  });

  it('opens the import dialog and a todo for the item', async () => {
    routes['POST /api/agendas/backlog'] = [];
    const AgendaOnScreen = () => { useApi('/api/agendas/7'); return null; };
    render(<><AgendaOnScreen /><Page /></>);
    fireEvent.click(button('Import from Another Agenda…'));
    expect(props.onOpenImportDialog).toHaveBeenCalled();
    fireEvent.click(rowAction('Create Todo: Elm St paving'));
    const dialog = within(await screen.findByRole('dialog', { name: 'Create Todo from Item' }));
    expect(dialog.getByLabelText('Title (required)')).toHaveValue('Elm St paving');
    fireEvent.click(dialog.getByRole('button', { name: 'Create Todo' }));
    await waitFor(() => expect(apiCalls(mockApi, 'GET', '/api/agendas/7')).toHaveLength(2));
    expect(sentBodies(mockApi, 'POST', '/api/agendas/backlog')[0]).toMatchObject({ source_agenda_id: 7, source_item_id: 3, target_body: 'Town Council' });
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });
});
