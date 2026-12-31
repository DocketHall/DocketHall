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
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../../../test/fetch.js';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import { refresh } from '../../../core/loaded.js';
import { hasUnsavedChanges } from '../../../core/unsavedChanges.js';
import CodificationAdminPage from '../CodificationAdminPage.jsx';
import { itHasAnAddress } from '../../../test/editAddress.js';

const mockToast = vi.fn();
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));

const SECTION = {
  id: 7,
  section_number: '101',
  title: 'Purpose',
  article: '',
  body: 'Existing legal text.',
  ordinance_ref: '',
  effective_date: '',
  summary: '',
  source_pdf_url: '',
  is_published: true,
  updated_at: '2026-01-02T03:04:05.000001+00:00',
  children: [],
};
let calls;
let routes;

/** `routes` maps "METHOD path-prefix" to a function returning a Response. */
function callsTo(method, part) {
  return calls.filter((c) => c.method === method && c.url.includes(part));
}

beforeEach(() => {
  mockToast.mockReset();
  calls = [];
  routes = [];
  vi.spyOn(window, 'confirm').mockReturnValue(true);
  Element.prototype.scrollIntoView = vi.fn();
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts = {}) => {
    const call = { url: String(url), method: (opts.method || 'GET').toUpperCase(), body: opts.body };
    calls.push(call);
    const hit = routes.find(([method, part]) => method === call.method && call.url.includes(part));
    return hit ? hit[2](call) : jsonResponse(call.url.includes('/revisions') ? [] : {});
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  window.history.replaceState(null, '', '/');
});

describe('City Code admin page', () => {
  const OTHER = { ...SECTION, id: 8, section_number: '201', title: 'Zoning', has_uploaded_pdf: true };
  const chapters = [
    { id: 1, code_prefix: '1XX', title: 'General', is_published: true, sections: [SECTION] },
    { id: 2, code_prefix: '2XX', title: 'Land use', is_published: true, sections: [OTHER] },
  ];

  beforeEach(() => {
    window.history.replaceState(null, '', '/app/codification-admin');
    routes.push(['GET', '/admin?q=', ({ url }) => jsonResponse({
      chapters: url.endsWith('q=') ? chapters : chapters.slice(0, 1),
    })]);
  });

  it('offers a retry when the code cannot be loaded, instead of an empty list', async () => {
    let fail = true;
    routes.unshift(['GET', '/admin?q=', () => (fail ? jsonResponse({ detail: 'Server error' }, 500) : jsonResponse({ chapters }))]);
    render(<CodificationAdminPage me={{ role: 'admin' }} />);
    const alert = await screen.findByRole('alert');
    expect(screen.queryByText(/No chapters yet/)).toBeNull();
    fail = false;
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByRole('checkbox', { name: 'Select all sections in 1XX' })).toBeInTheDocument();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('filters only the table when searching, not the chapter lists', async () => {
    render(<CodificationAdminPage me={{ role: 'admin' }} />);
    await screen.findByRole('checkbox', { name: 'Select all sections in 2XX' });
    fireEvent.change(screen.getByLabelText('Search City Code'), { target: { value: 'purpose' } });
    await waitFor(() => expect(screen.queryByRole('checkbox', { name: 'Select all sections in 2XX' })).toBeNull());
    expect(within(screen.getByLabelText('Chapter')).getAllByRole('option')).toHaveLength(2);
    fireEvent.click(screen.getByRole('tab', { name: /Bulk Import/ }));
    expect(within(await screen.findByLabelText('Target Chapter')).getAllByRole('option')).toHaveLength(3);
  });

  it('adds a chapter, and keeps what was typed when it is refused or another tab is opened', async () => {
    routes.push(['POST', '/codification/chapters', () => jsonResponse({ detail: 'That prefix is taken' }, 409)]);
    render(<CodificationAdminPage me={{ role: 'admin' }} />);
    const prefix = () => screen.getByLabelText('Chapter Prefix (required)');
    const title = () => screen.getByLabelText('New Chapter Title (required)');
    await screen.findByRole('checkbox', { name: 'Select all sections in 2XX' });
    fireEvent.change(prefix(), { target: { value: ' 3XX ' } });
    fireEvent.change(title(), { target: { value: 'Water' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add Chapter' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That prefix is taken');
    fireEvent.click(screen.getByRole('tab', { name: /Bulk Import/ }));
    fireEvent.click(screen.getByRole('tab', { name: /Code Tree/ }));
    expect(window.confirm).not.toHaveBeenCalled();
    expect(title()).toHaveValue('Water');
    routes.unshift(['POST', '/codification/chapters', () => jsonResponse({})]);
    fireEvent.click(screen.getByRole('button', { name: 'Add Chapter' }));
    await waitFor(() => expect(prefix()).toHaveValue(''));
    expect(JSON.parse(callsTo('POST', '/codification/chapters')[1].body)).toEqual({ code_prefix: '3XX', title: 'Water', sort_order: 3 });
  });

  it('adds sections to the chosen chapter, which stays chosen for the next one', async () => {
    let answer = () => jsonResponse({ detail: 'That number is taken' }, 409);
    routes.push(['POST', '/codification/sections', () => answer()]);
    render(<CodificationAdminPage me={{ role: 'admin' }} />);
    await screen.findByRole('checkbox', { name: 'Select all sections in 2XX' });
    const chapter = screen.getByLabelText('Chapter');
    expect(chapter).toHaveValue('1');
    fireEvent.change(chapter, { target: { value: '2' } });
    fireEvent.change(screen.getByLabelText('Parent Section (optional)'), { target: { value: '8' } });
    expect(hasUnsavedChanges()).toBe(false);
    fireEvent.change(screen.getByLabelText('Section # (required)'), { target: { value: '201.5' } });
    fireEvent.change(screen.getByLabelText('New Section Title (required)'), { target: { value: 'Sheds' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add Section' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That number is taken');
    expect(screen.getByLabelText('New Section Title (required)')).toHaveValue('Sheds');
    answer = () => jsonResponse({ warnings: ['Its number is out of order.'] });
    fireEvent.click(screen.getByRole('button', { name: 'Add Section' }));
    expect(await screen.findByText(/out of order/)).toBeInTheDocument();
    expect(JSON.parse(callsTo('POST', '/codification/sections')[1].body)).toEqual({ chapter_id: 2, parent_id: 8, section_number: '201.5', title: 'Sheds' });
    expect(screen.getByLabelText('New Section Title (required)')).toHaveValue('');
    expect(chapter).toHaveValue('2');
    expect(screen.getByLabelText('Parent Section (optional)')).toHaveValue('8');
  });

  it('keeps the new title of a chapter when it could not be saved', async () => {
    routes.push(['PATCH', '/chapters/1', () => jsonResponse({ detail: 'Try again' }, 500)]);
    render(<CodificationAdminPage me={{ role: 'admin' }} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit chapter 1XX' }));
    fireEvent.change(screen.getByLabelText('Chapter Title (required)'), { target: { value: 'Basics' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Chapter' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Try again');
    expect(screen.getByLabelText('Chapter Title (required)')).toHaveValue('Basics');
    routes.unshift(['PATCH', '/chapters/1', () => jsonResponse({})]);
    fireEvent.click(screen.getByRole('button', { name: 'Save Chapter' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(JSON.parse(callsTo('PATCH', '/chapters/1')[1].body)).toEqual({ code_prefix: '1XX', title: 'Basics' });
  });

  it('opens a section with focus on its heading and follows Back', async () => {
    render(<CodificationAdminPage me={{ role: 'admin' }} />);
    fireEvent.click(await screen.findByRole('button', { name: /1XX\s*General/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Edit / Codify section 101' }));
    expect(window.location.pathname).toBe('/app/codification-admin/sections/7');
    await waitFor(() => expect(screen.getByRole('heading', { level: 1, name: /Section 101/ })).toHaveFocus());
    window.history.replaceState(null, '', '/app/codification-admin');
    fireEvent.popState(window);
    expect(await screen.findByRole('heading', { level: 1, name: /City Code Editor/ })).toBeInTheDocument();
  });

  it('follows a chapter sync to its last page and lists what failed', async () => {
    routes.push(['POST', '/import-linked-pdfs', ({ body }) => {
      const { offset } = JSON.parse(body);
      return jsonResponse(offset === 0
        ? { imported: 50, next_offset: 50, total: 60, failed: [], warnings: [] }
        : { imported: 9, next_offset: null, total: 60, failed: [{ section_number: '1.9', error: 'Failed to fetch or parse PDF' }], warnings: [] });
    }]);
    render(<CodificationAdminPage me={{ role: 'admin' }} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Sync PDFs for chapter 1XX' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('1.9: Failed to fetch or parse PDF');
    expect(callsTo('POST', '/import-linked-pdfs').map((c) => JSON.parse(c.body).offset)).toEqual([0, 50]);
    expect(mockToast).toHaveBeenCalledWith(expect.stringContaining('59 imported'), 'error');
  });

  it.each([
    ['Publish selected sections', 'publish'], ['Set Draft', 'unpublish'], ['Auto-Split', 'split'], ['Clean & Format', 'reformat'],
    ['Move selected sections', 'move_chapter'], ['Delete selected sections', 'delete'],
  ])('sends "%s" for the server to ask about', async (button, action) => {
    render(<CodificationAdminPage me={{ role: 'admin' }} />);
    fireEvent.click(await screen.findByRole('checkbox', { name: 'Select all sections in 1XX' }));
    fireEvent.click(within(screen.getByRole('region', { name: 'Bulk City Code actions' })).getByRole('button', { name: button }));
    await waitFor(() => expect(callsTo('POST', '/bulk-action')).toHaveLength(1));
    expect(JSON.parse(callsTo('POST', '/bulk-action')[0].body)).toMatchObject({ action });
  });

  it('asks before leaving an edited section, and keeps the edit when told to stay', async () => {
    window.history.replaceState(null, '', '/app/codification-admin/sections/7');
    render(<CodificationAdminPage me={{ role: 'admin' }} />);
    const text = await screen.findByLabelText('Codified Text');
    fireEvent.change(text, { target: { value: 'Amended text.' } });
    window.confirm.mockReturnValueOnce(false);
    fireEvent.click(screen.getByRole('button', { name: /Back/ }));
    await waitFor(() => expect(window.confirm).toHaveBeenCalledTimes(1));
    expect(screen.getByLabelText('Codified Text')).toHaveValue('Amended text.');
    fireEvent.click(screen.getByRole('button', { name: /Back/ }));
    expect(await screen.findByRole('heading', { level: 1, name: /City Code Editor/ })).toBeInTheDocument();
  });

  it('keeps the text being written when the assistant changes the code meanwhile', async () => {
    window.history.replaceState(null, '', '/app/codification-admin/sections/7');
    render(<CodificationAdminPage me={{ role: 'admin' }} />);
    fireEvent.change(await screen.findByLabelText('Codified Text'), { target: { value: 'Amended text.' } });
    const before = callsTo('GET', '/admin?q=').length;
    act(() => { void refresh(); });
    await waitFor(() => expect(callsTo('GET', '/admin?q=').length).toBeGreaterThan(before));
    await act(async () => {});
    expect(screen.getByLabelText('Codified Text')).toHaveValue('Amended text.');
  });

  it('hides a chapter at once, because Publish brings it back, and leaves the question about publishing to the server', async () => {
    routes.unshift(['GET', '/admin?q=', () => jsonResponse({ chapters: [chapters[0], { ...chapters[1], is_published: false }] })]);
    render(<><ConfirmDialogHost /><CodificationAdminPage me={{ role: 'admin' }} /></>);
    fireEvent.click(await screen.findByRole('button', { name: 'Hide chapter 1XX' }));
    await waitFor(() => expect(callsTo('PATCH', '/chapters/1').map((c) => JSON.parse(c.body))).toEqual([{ is_published: false }]));
    fireEvent.click(screen.getByRole('button', { name: 'Publish chapter 2XX' }));
    await waitFor(() => expect(callsTo('PATCH', '/chapters/2').map((c) => JSON.parse(c.body))).toEqual([{ is_published: true }]));
  });

  it('splits a large bulk action into requests the server accepts', async () => {
    const many = Array.from({ length: 620 }, (_, i) => ({ ...SECTION, id: 1000 + i, section_number: `9.${i}` }));
    routes.unshift(['GET', '/admin?q=', () => jsonResponse({ chapters: [{ id: 9, code_prefix: '9XX', title: 'Big', sections: many }] })]);
    routes.push(['POST', '/bulk-action', ({ body }) => jsonResponse({ affected: JSON.parse(body).section_ids.length, failed: [] })]);
    render(<CodificationAdminPage me={{ role: 'admin' }} />);
    fireEvent.click(await screen.findByRole('checkbox', { name: 'Select all sections in 9XX' }));
    fireEvent.click(within(screen.getByRole('region', { name: 'Bulk City Code actions' })).getByRole('button', { name: 'Publish selected sections' }));
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith(expect.stringContaining('620 affected'), 'ok'));
    expect(callsTo('POST', '/bulk-action').map((c) => JSON.parse(c.body).section_ids.length)).toEqual([500, 120]);
  });
});

describe('the address of a chapter being edited', () => {
  itHasAnAddress({
    base: '/app/codification-admin', edit: 'chapter-1', form: 'Chapter Title (required)',
    show: () => {
      routes.push(['GET', '/admin?q=', () => jsonResponse({ chapters: [{ id: 1, code_prefix: '1XX', title: 'General', is_published: true, sections: [SECTION] }] })]);
      render(<CodificationAdminPage me={{ role: 'admin' }} />);
    },
    press: async () => fireEvent.click(await screen.findByRole('button', { name: 'Edit chapter 1XX' })),
  });
});
