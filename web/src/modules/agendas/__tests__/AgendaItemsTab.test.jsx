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
import { ToastProvider } from '../../../core/toast.jsx';
import AgendaItemsTab from '../AgendaItemsTab.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const item = (id, position, title) => ({ id, position, title, section: '', documents: [] });
const initial = { id: 7, items: [item(1, 1, 'Minutes'), item(2, 2, 'Budget report')] };

function Harness() {
  const [agenda, setAgenda] = useState(initial);
  return (
    <AgendaItemsTab agenda={agenda} agendasList={[]} configuredBodies={[]} configuredSections={[]} onAgendaUpdated={setAgenda} />
  );
}

beforeEach(() => { mockApi.mockReset(); });

afterEach(() => { document.body.replaceChildren(); });

describe('item names, order and errors', () => {
  it('names item actions after their item', () => {
    render(<Harness />);
    for (const name of ['Remove Item: Budget report', 'To Backlog: Budget report', 'Create Todo: Budget report']) {
      expect(screen.getByRole('button', { name })).toBeTruthy();
    }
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
  const MOVING = ['Remove Item: Minutes', 'To Backlog: Minutes', 'Move item "Minutes" up', 'Move section "Consent" down'];
  const names = () => screen.getAllByRole('button').map((b) => b.getAttribute('aria-label') || b.textContent);
  const transfers = () => [...document.querySelectorAll('.item-move-select optgroup')].map((g) => g.label);

  it('offers wording and copying, but nothing that adds, removes or moves an item', () => {
    show({ finalized_at: '2026-05-01T00:00:00Z' });
    expect(names().filter((n) => MOVING.includes(n))).toEqual([]);
    expect(screen.queryByLabelText('Item Title (required)')).toBeNull();
    expect(screen.getByText(/items cannot be added, removed or put in another order/)).toBeTruthy();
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
  const memo = { id: 40, position: 1, title: 'Memo', filename: 'memo.txt', doc_type: 'TXT', size_bytes: 10, alt_text: '' };
  const map = { id: 41, position: 2, title: 'Map', filename: 'map.png', doc_type: 'PNG', size_bytes: 10, alt_text: '' };
  const start = {
    id: 7, title: 'June Meeting', body: 'Town Council', status: 'In-Progress Agendas', finalized_at: null,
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
  const FINAL = 'This agenda is finalized and cannot be changed. An administrator can reopen it.';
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
    props = { onNavigate: vi.fn(), onOpenImportDialog: vi.fn(), onRefreshAgenda: vi.fn() };
    restore = browserRejections();
  });
  afterEach(() => restore());

  const button = (name) => screen.getByRole('button', { name });
  const fill = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  const itemTitles = () => screen.queryAllByRole('button', { name: /Click to edit item title/ }).map((el) => el.textContent);
  const answer = async (name) => {
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  };
  const cardOf = (title) => button(`Remove Item: ${title}`).closest('.item-card');

  it('groups items under their sections and shows the details of each', () => {
    render(<Page />);
    expect(itemTitles()).toEqual(['Minutes', 'Payroll', 'Elm St paving']);
    expect(screen.getByText('(2 items)')).toBeInTheDocument();
    expect(screen.getByText('(1 item)')).toBeInTheDocument();
    expect(screen.getByText('Presenter: Pat · Motion: Move to approve · Fiscal: $100')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'View PDF: Memo (opens in new tab)' })).toHaveAttribute('href', '/api/agendas/7/documents/40/pdf');
    expect(screen.getByRole('link', { name: 'Original: Memo (opens in new tab)' })).toHaveAttribute('href', '/api/agendas/7/documents/40/download');
  });

  it('collapses one item, one section or everything', () => {
    render(<Page />);
    fireEvent.click(button('Collapse item "Minutes"'));
    expect(screen.queryByRole('button', { name: 'Remove Item: Minutes' })).not.toBeInTheDocument();
    expect(screen.getByText('(2 docs)')).toBeInTheDocument();
    fireEvent.click(button('Expand item "Minutes"'));
    expect(button('Remove Item: Minutes')).toBeInTheDocument();
    fireEvent.click(button('Collapse section "Consent"'));
    expect(itemTitles()).toEqual(['Elm St paving']);
    fireEvent.click(button('Expand All'));
    expect(itemTitles()).toEqual(['Minutes', 'Payroll', 'Elm St paving']);
    fireEvent.click(button('Collapse All'));
    expect(itemTitles()).toEqual([]);
    expect(button('Expand section "New Business"')).toBeInTheDocument();
  });

  it('adds an item with every field and clears the form', async () => {
    routes[`POST ${ITEMS}`] = after((items) => [...items, item(4, 4, 'Oakridge plat')]);
    render(<Page />);
    fill('Section', 'Consent');
    fill('Item Title (required)', ' Oakridge plat ');
    fill('Summary / Notes (optional)', 'Second reading');
    fill('Presenter (optional)', 'Sam');
    fill('Recommended Motion (optional)', 'Move to adopt');
    fill('Fiscal Impact (optional)', 'None');
    fill('Revision Status', 'addendum');
    fireEvent.click(button('Add Item'));
    await waitFor(() => expect(itemTitles()).toContain('Oakridge plat'));
    expect(sentBodies(mockApi, 'POST', ITEMS)).toEqual([{
      title: 'Oakridge plat', description: 'Second reading', section: 'Consent', presenter: 'Sam',
      recommended_motion: 'Move to adopt', fiscal_impact: 'None', revision_status: 'addendum',
    }]);
    expect(screen.getByLabelText('Item Title (required)')).toHaveValue('');
    expect(screen.getByLabelText('Revision Status')).toHaveValue('');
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

  it('saves the revision status as soon as it is chosen', async () => {
    routes[`PATCH ${ITEMS}/3`] = after((items) => items.map((i) => (i.id === 3 ? { ...i, revision_status: 'revised' } : i)));
    render(<Page />);
    fill('Revision status: Elm St paving', 'revised');
    await waitFor(() => expect(screen.getByLabelText('Revision status: Elm St paving')).toHaveValue('revised'));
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
      ['Remove Item: Minutes', 'Remove', 'DELETE', `${ITEMS}/1`],
      ['To Backlog: Minutes', 'Confirm', 'POST', `${ITEMS}/1/move-to-backlog`],
    ])('asks before "%s"', async (name, confirm, method, path) => {
      routes[`${method} ${path}`] = after((items) => items.slice(1));
      render(<Page />);
      fireEvent.click(button(name));
      await answer('Cancel');
      expect(apiCalls(mockApi, method, path)).toHaveLength(0);
      fireEvent.click(button(name));
      await answer(confirm);
      await waitFor(() => expect(itemTitles()).toEqual(['Payroll', 'Elm St paving']));
      expect(apiCalls(mockApi, method, path)).toHaveLength(1);
    });

    it.each([
      ['Remove Item: Minutes', 'Remove', 'DELETE', `${ITEMS}/1`],
      ['To Backlog: Minutes', 'Confirm', 'POST', `${ITEMS}/1/move-to-backlog`],
      ['Remove document Memo', 'Remove', 'DELETE', `${ITEMS}/1/documents/40`],
      ['Move section "New Business" up', null, 'POST', `${ITEMS}/reorder`],
    ])('shows the refusal of a finalized agenda and changes nothing: %s', async (name, confirm, method, path) => {
      routes[`${method} ${path}`] = new ApiError(FINAL, 400);
      render(<Page />);
      fireEvent.click(button(name));
      if (confirm) await answer(confirm);
      expect(await screen.findByRole('alert')).toHaveTextContent(FINAL);
      expect(itemTitles()).toEqual(['Minutes', 'Payroll', 'Elm St paving']);
      expect(button('Remove document Memo')).toBeInTheDocument();
    });
  });

  describe('moving to another agenda', () => {
    const itemSelect = 'Move or copy item to another agenda: Minutes';
    const sectionSelect = 'Move or copy section to another agenda: Consent';

    it('offers other agendas that are not finalized', () => {
      render(<Page />);
      const values = within(screen.getByLabelText(itemSelect)).getAllByRole('option').map((o) => o.value);
      expect(values).toEqual(['', 'move:8', 'copy:8']);
    });

    it.each([
      [itemSelect, 'move:8', `${ITEMS}/1/move`, { target_agenda_id: 8, copy: false }, 'Moved "Minutes" to "July Meeting"'],
      [itemSelect, 'copy:8', `${ITEMS}/1/move`, { target_agenda_id: 8, copy: true }, 'Copied "Minutes" to "July Meeting"'],
      [sectionSelect, 'move:8', '/api/agendas/7/sections/move', { section: 'Consent', target_agenda_id: 8, copy: false }, 'Moved section "Consent" (2 item(s)) to "July Meeting"'],
      [sectionSelect, 'copy:8', '/api/agendas/7/sections/move', { section: 'Consent', target_agenda_id: 8, copy: true }, 'Copied section "Consent" (2 item(s)) to "July Meeting"'],
    ])('asks first, then sends: %s, %s', async (label, choice, path, body, done) => {
      routes[`POST ${path}`] = start;
      render(<Page />);
      fill(label, choice);
      await answer('Cancel');
      expect(apiCalls(mockApi, 'POST', path)).toHaveLength(0);
      expect(screen.getByLabelText(label)).toHaveValue('');
      fill(label, choice);
      await answer('Confirm');
      expect(await screen.findByText(done)).toBeInTheDocument();
      expect(sentBodies(mockApi, 'POST', path)).toEqual([body]);
      fireEvent.click(button('Open'));
      expect(props.onNavigate).toHaveBeenCalledWith('#agendas/8');
    });

    it('counts every item of a section that appears in two places, because all of them move', async () => {
      start.items.push({ ...item(4, 4, 'Late payroll'), section: 'Consent' });
      try {
        render(<Page />);
        fireEvent.change(screen.getAllByLabelText(sectionSelect)[1], { target: { value: 'move:8' } });
        expect(await screen.findByRole('dialog')).toHaveTextContent('Move section "Consent" (3 item(s)) to "July Meeting"?');
        await answer('Cancel');
      } finally {
        start.items.pop();
      }
    });

    it('shows why the other agenda refused the item', async () => {
      routes[`POST ${ITEMS}/1/move`] = new ApiError(FINAL, 400);
      render(<Page />);
      fill(itemSelect, 'move:8');
      await answer('Confirm');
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

    it('lets an administrator attach a refused file with a reason', async () => {
      props.me = { role: 'admin' };
      routes[`POST ${DOCS}`] = ({ body }) => {
        if (!body.get('override_reason')) throw Object.assign(new Error('This file was not accepted, because it did not pass the accessibility checks. The file has no title in its properties.'), { status: 422 });
        return start;
      };
      render(<Page />);
      upload(choose('plan.pdf'));
      const dialog = await screen.findByRole('dialog');
      expect(dialog).toHaveTextContent('The file has no title in its properties.');
      fireEvent.change(within(dialog).getByRole('textbox'), { target: { value: 'Needed tonight' } });
      await answer('Publish anyway');
      await waitFor(() => expect(apiCalls(mockApi, 'POST', DOCS)).toHaveLength(2));
      expect(apiCalls(mockApi, 'POST', DOCS)[1][1].body.get('override_reason')).toBe('Needed tonight');
      expect(screen.queryByRole('alert')).toBeNull();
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

    it('moves a document to another item only after confirmation', async () => {
      const label = 'Move document "Memo" to another agenda item';
      routes[`PATCH ${DOCS}/40`] = after(([a, b, c]) => [{ ...a, documents: [map] }, { ...b, documents: [memo] }, c]);
      render(<Page />);
      fill(label, '2');
      await answer('Cancel');
      expect(apiCalls(mockApi, 'PATCH', `${DOCS}/40`)).toHaveLength(0);
      expect(screen.getByLabelText(label)).toHaveValue('');
      fill(label, '2');
      await answer('Move Document');
      await waitFor(() => expect(within(cardOf('Payroll')).getByRole('button', { name: 'Remove document Memo' })).toBeInTheDocument());
      expect(sentBodies(mockApi, 'PATCH', `${DOCS}/40`)).toEqual([{ target_item_id: 2, position: 1 }]);
    });

    it('removes a document only after confirmation', async () => {
      routes[`DELETE ${DOCS}/40`] = after((items) => items.map((i) => ({ ...i, documents: [] })));
      render(<Page />);
      fireEvent.click(button('Remove document Memo'));
      await answer('Cancel');
      expect(apiCalls(mockApi, 'DELETE', `${DOCS}/40`)).toHaveLength(0);
      fireEvent.click(button('Remove document Memo'));
      await answer('Remove');
      await waitFor(() => expect(screen.queryByRole('button', { name: 'Remove document Memo' })).not.toBeInTheDocument());
      expect(apiCalls(mockApi, 'DELETE', `${DOCS}/40`)).toHaveLength(1);
    });
  });

  it('opens the import dialog and a todo for the item', async () => {
    routes['POST /api/agendas/backlog'] = [];
    render(<Page />);
    fireEvent.click(button('Import from Another Agenda…'));
    expect(props.onOpenImportDialog).toHaveBeenCalled();
    fireEvent.click(button('Create Todo: Elm St paving'));
    const dialog = within(await screen.findByRole('dialog', { name: 'Create Todo from Item' }));
    expect(dialog.getByLabelText('Todo Title (required)')).toHaveValue('Elm St paving');
    fireEvent.click(dialog.getByRole('button', { name: 'Create Todo' }));
    await waitFor(() => expect(props.onRefreshAgenda).toHaveBeenCalled());
    expect(sentBodies(mockApi, 'POST', '/api/agendas/backlog')[0]).toMatchObject({ source_agenda_id: 7, source_item_id: 3, target_body: 'Town Council' });
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });
});
