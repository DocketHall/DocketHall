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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { SectionEditor } from '../SectionEditor.jsx';
import CodificationAdminPage from '../CodificationAdminPage.jsx';

const mockShowToast = vi.fn();
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockShowToast }));

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } });
}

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
let confirmSpy;

/** `routes` maps "METHOD path-prefix" to a function returning a Response. */
function callsTo(method, part) {
  return calls.filter((c) => c.method === method && c.url.includes(part));
}

beforeEach(() => {
  mockShowToast.mockReset();
  calls = [];
  routes = [];
  confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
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

function renderEditor(props = {}) {
  const onSaved = vi.fn(async () => {});
  const onReload = vi.fn(async () => {});
  const view = render(
    <SectionEditor section={SECTION} me={{ role: 'admin' }} allSectionsMap={new Map()} onBack={() => {}} onSaved={onSaved} onReload={onReload} {...props} />,
  );
  return { ...view, onSaved, onReload };
}

const pdf = () => new File(['%PDF-1.4'], 'ordinance.pdf', { type: 'application/pdf' });

describe('City Code section editor', () => {
  it('saves only the fields that changed, with the version they were based on', async () => {
    routes.push(['PATCH', '/sections/7', () => jsonResponse({ ...SECTION, title: 'New title', updated_at: 'second' })]);
    renderEditor();
    fireEvent.change(screen.getByLabelText('Section Title (required)'), { target: { value: 'New title' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Section' }));
    await waitFor(() => expect(callsTo('PATCH', '/sections/7')).toHaveLength(1));
    expect(JSON.parse(callsTo('PATCH', '/sections/7')[0].body)).toEqual({
      title: 'New title', expected_updated_at: SECTION.updated_at,
    });

    await waitFor(() => expect(screen.getByRole('button', { name: 'Save Section' })).toBeEnabled());
    fireEvent.change(screen.getByLabelText('Codified Text'), { target: { value: 'Amended text.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Section' }));
    await waitFor(() => expect(callsTo('PATCH', '/sections/7')).toHaveLength(2));
    expect(JSON.parse(callsTo('PATCH', '/sections/7')[1].body)).toEqual({
      body: 'Amended text.', expected_updated_at: 'second',
    });
  });

  it('keeps the typed text and offers a reload when someone else saved first', async () => {
    routes.push(['PATCH', '/sections/7', () => jsonResponse({ detail: 'Someone else changed this section after you opened it. Reload it.' }, 409)]);
    const { onReload } = renderEditor();
    fireEvent.change(screen.getByLabelText('Codified Text'), { target: { value: 'My edit' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Section' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Someone else changed this section');
    expect(screen.getByLabelText('Codified Text')).toHaveValue('My edit');
    fireEvent.click(screen.getByRole('button', { name: 'Reload Section' }));
    await waitFor(() => expect(onReload).toHaveBeenCalled());
  });

  it('attaches a PDF without touching existing text unless replacing is confirmed', async () => {
    routes.push(['POST', '/sections/7/pdf', () => jsonResponse({ extracted: false, text_kept: true, body: SECTION.body, warnings: [], updated_at: 'x' })]);
    confirmSpy.mockReturnValue(false);
    const { container } = renderEditor();
    const input = container.querySelector('#sec-pdf-up-7');
    fireEvent.change(input, { target: { files: [pdf()] } });
    await waitFor(() => expect(callsTo('POST', '/sections/7/pdf')).toHaveLength(1));
    const form = callsTo('POST', '/sections/7/pdf')[0].body;
    expect(form.get('replace_text')).toBe('false');
    expect(form.get('auto_extract')).toBe('false');
    expect(form.get('expected_updated_at')).toBe(SECTION.updated_at);
    await waitFor(() => expect(mockShowToast).toHaveBeenCalled());
    expect(screen.getByLabelText('Codified Text')).toHaveValue(SECTION.body);
  });

  it('shows which pages could not be read after an upload', async () => {
    routes.push(['POST', '/sections/7/pdf', () => jsonResponse({
      extracted: true, body: 'Read text', pages: 2, warnings: ['Page 2 could not be read.'], updated_at: 'x',
    })]);
    const { container } = renderEditor();
    fireEvent.change(container.querySelector('#sec-pdf-up-7'), { target: { files: [pdf()] } });
    expect(await screen.findByText('Page 2 could not be read.')).toBeInTheDocument();
    expect(screen.getByLabelText('Codified Text')).toHaveValue('Read text');
  });

  it('does not replace typed text with PDF text when that is declined', async () => {
    confirmSpy.mockReturnValue(false);
    renderEditor();
    fireEvent.click(screen.getByRole('button', { name: /Import Text from PDF/ }));
    await waitFor(() => expect(confirmSpy).toHaveBeenCalled());
    expect(callsTo('POST', '/extract-pdf')).toHaveLength(0);
  });

  it('takes the ordinance and effective date found while splitting', async () => {
    routes.push(['POST', '/sections/7/split', () => jsonResponse({
      applied: true, preamble: 'Intro.', children_count: 2, scheme: 'x', ordinance_ref: 'Ord. 9', effective_date: '2026-01-01', updated_at: 'after-split',
    })]);
    routes.push(['PATCH', '/sections/7', () => jsonResponse({ updated_at: 'y' })]);
    renderEditor();
    fireEvent.click(screen.getByRole('button', { name: /Auto-Split/ }));
    await waitFor(() => expect(screen.getByLabelText('Ordinance Ref')).toHaveValue('Ord. 9'));
    expect(screen.getByLabelText('Effective Date')).toHaveValue('2026-01-01');
    await waitFor(() => expect(screen.getByRole('button', { name: 'Save Section' })).toBeEnabled());
    fireEvent.change(screen.getByLabelText('Section Title (required)'), { target: { value: 'T2' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Section' }));
    await waitFor(() => expect(callsTo('PATCH', '/sections/7')).toHaveLength(1));
    expect(JSON.parse(callsTo('PATCH', '/sections/7')[0].body)).toEqual({ title: 'T2', expected_updated_at: 'after-split' });
  });

  it('keeps the image dialog out of the section form and accepts only images on this site', async () => {
    const { container } = renderEditor();
    fireEvent.click(screen.getByRole('button', { name: 'Insert Image' }));
    const dialog = screen.getByRole('dialog', { name: /Insert Image/ });
    expect(container.querySelector('form').contains(dialog)).toBe(false);

    fireEvent.change(within(dialog).getByLabelText(/Alternative/), { target: { value: 'Setback diagram' } });
    fireEvent.change(within(dialog).getByLabelText('Image URL'), { target: { value: 'https://elsewhere.example/a.png' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Insert URL' }));
    expect(within(dialog).getByRole('alert')).toHaveTextContent('stored on this site');

    fireEvent.change(within(dialog).getByLabelText('Image URL'), { target: { value: '/api/gallery/images/3' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Insert URL' }));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByLabelText('Codified Text').value).toContain('![Setback diagram](/api/gallery/images/3)');
    expect(callsTo('PATCH', '/sections/7')).toHaveLength(0);
  });

  it('says so when the revision history cannot be loaded', async () => {
    routes.push(['GET', '/revisions', () => jsonResponse({ detail: 'History is unavailable' }, 500)]);
    renderEditor();
    expect(await screen.findByRole('alert')).toHaveTextContent('History is unavailable');
    expect(screen.queryByText('No revisions recorded yet.')).toBeNull();
  });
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
    fireEvent.click(within(alert).getByRole('button', { name: 'Try again' }));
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

  it('opens a section with focus on its heading and follows Back', async () => {
    render(<CodificationAdminPage me={{ role: 'admin' }} />);
    fireEvent.click(await screen.findByRole('button', { name: /1XX\s*General/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Edit / Codify section 101' }));
    expect(window.location.pathname).toBe('/app/codification-admin/sections/7');
    expect(screen.getByRole('heading', { level: 1, name: /Section 101/ })).toHaveFocus();
    window.history.replaceState(null, '', '/app/codification-admin');
    fireEvent.popState(window);
    expect(await screen.findByRole('heading', { level: 1, name: /City Code & Rules/ })).toBeInTheDocument();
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
    expect(mockShowToast).toHaveBeenCalledWith(expect.stringContaining('59 imported'), 'error');
  });

  it('splits a large bulk action into requests the server accepts', async () => {
    const many = Array.from({ length: 620 }, (_, i) => ({ ...SECTION, id: 1000 + i, section_number: `9.${i}` }));
    routes.unshift(['GET', '/admin?q=', () => jsonResponse({ chapters: [{ id: 9, code_prefix: '9XX', title: 'Big', sections: many }] })]);
    routes.push(['POST', '/bulk-action', ({ body }) => jsonResponse({ affected: JSON.parse(body).section_ids.length, failed: [] })]);
    render(<CodificationAdminPage me={{ role: 'admin' }} />);
    fireEvent.click(await screen.findByRole('checkbox', { name: 'Select all sections in 9XX' }));
    fireEvent.click(within(screen.getByRole('region', { name: 'Bulk City Code actions' })).getByRole('button', { name: 'Publish selected sections' }));
    await waitFor(() => expect(mockShowToast).toHaveBeenCalledWith(expect.stringContaining('620 affected'), 'ok'));
    expect(callsTo('POST', '/bulk-action').map((c) => JSON.parse(c.body).section_ids.length)).toEqual([500, 120]);
  });
});
