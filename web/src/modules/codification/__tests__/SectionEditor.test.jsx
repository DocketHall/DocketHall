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
import { jsonResponse, reply } from '../../../test/fetch.js';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import { hasUnsavedChanges } from '../../../core/unsavedChanges.js';
import { openedHeader } from '../../../core/openedText.js';
import { SectionEditor } from '../SectionEditor.jsx';

const mockToast = vi.fn();
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));

describe('City Code section editor', () => {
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
    mockToast.mockReset();
    calls = [];
    routes = [];
    confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    Element.prototype.scrollIntoView = vi.fn();
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts = {}) => {
      const call = { url: String(url), method: (opts.method || 'GET').toUpperCase(), body: opts.body, headers: opts.headers };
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
    return render(
      <SectionEditor section={SECTION} me={{ role: 'admin' }} allSectionsMap={new Map()} onBack={() => {}} {...props} />,
    );
  }

  const pdf = () => new File(['%PDF-1.4'], 'ordinance.pdf', { type: 'application/pdf' });

  it('saves only the fields that changed, and says what they held before', async () => {
    routes.push(['PATCH', '/sections/7', () => jsonResponse({ ...SECTION, title: 'New title', updated_at: 'second' })]);
    renderEditor();
    fireEvent.change(screen.getByLabelText('Section Title (required)'), { target: { value: 'New title' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Section' }));
    await waitFor(() => expect(callsTo('PATCH', '/sections/7')).toHaveLength(1));
    expect(JSON.parse(callsTo('PATCH', '/sections/7')[0].body)).toEqual({ title: 'New title' });
    expect(callsTo('PATCH', '/sections/7')[0].headers['X-Opened']).toContain(openedHeader({ title: SECTION.title })['X-Opened']);

    await waitFor(() => expect(screen.getByRole('button', { name: 'Save Section' })).toBeEnabled());
    fireEvent.change(screen.getByLabelText('Codified Text'), { target: { value: 'Amended text.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Section' }));
    await waitFor(() => expect(callsTo('PATCH', '/sections/7')).toHaveLength(2));
    expect(JSON.parse(callsTo('PATCH', '/sections/7')[1].body)).toEqual({ body: 'Amended text.' });
    expect(callsTo('PATCH', '/sections/7')[1].headers['X-Opened']).toContain(openedHeader({ title: 'New title' })['X-Opened']);
  });

  it('lets staff save without emailing subscribers, and emails them once while they keep correcting', async () => {
    routes.push(['PATCH', '/sections/7', () => jsonResponse({ ...SECTION, subscribers_emailed: true, updated_at: 'second' })]);
    renderEditor();
    const email = () => screen.getByRole('checkbox', { name: 'Email City Code subscribers about this change' });
    const save = async (body, times) => {
      fireEvent.change(screen.getByLabelText('Codified Text'), { target: { value: body } });
      fireEvent.click(screen.getByRole('button', { name: 'Save Section' }));
      await waitFor(() => expect(callsTo('PATCH', '/sections/7')).toHaveLength(times));
      await waitFor(() => expect(screen.getByRole('button', { name: 'Save Section' })).toBeEnabled());
      return JSON.parse(callsTo('PATCH', '/sections/7')[times - 1].body);
    };
    expect(email()).toBeChecked();
    expect(await save('Amended.', 1)).not.toHaveProperty('notify_subscribers');
    expect(email()).not.toBeChecked();
    expect(await save('Amended again.', 2)).toMatchObject({ notify_subscribers: false });
    // A draft emails nobody, so there is nothing to choose.
    fireEvent.click(screen.getByRole('checkbox', { name: 'Published in Public City Code' }));
    expect(screen.queryByRole('checkbox', { name: /Email City Code subscribers/ })).not.toBeInTheDocument();
  });

  it('keeps the typed text when someone else saved first and their text is not to be replaced', async () => {
    const question = { key: 'overwrite', title: 'This was changed after you opened it. Replace the other text with yours?', because: [], button: 'Replace It', danger: true, reason: null };
    routes.push(['PATCH', '/sections/7', () => jsonResponse({ detail: question.title, question }, 409)]);
    render(<ConfirmDialogHost />);
    renderEditor();
    fireEvent.change(screen.getByLabelText('Codified Text'), { target: { value: 'My edit' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Section' }));
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(screen.getByLabelText('Codified Text')).toHaveValue('My edit');
    expect(callsTo('PATCH', '/sections/7')).toHaveLength(1);
  });

  it.each([['Cancel', null], ['Keep My Text', 'false'], ['Replace Text', 'true']])('asks what to do with the text when a PDF is attached: %s', async (button, replaces) => {
    routes.push(['POST', '/sections/7/pdf', () => jsonResponse({ extracted: false, text_kept: true, body: SECTION.body, warnings: [], updated_at: 'x' })]);
    render(<ConfirmDialogHost />);
    const { container } = renderEditor();
    fireEvent.change(container.querySelector('#sec-pdf-up-7'), { target: { files: [pdf()] } });
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: button }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    if (replaces === null) {
      expect(callsTo('POST', '/sections/7/pdf')).toHaveLength(0);
      return;
    }
    await waitFor(() => expect(callsTo('POST', '/sections/7/pdf')).toHaveLength(1));
    const form = callsTo('POST', '/sections/7/pdf')[0].body;
    expect(form.get('replace_text')).toBe(replaces);
    expect(form.get('auto_extract')).toBe(replaces);
    expect(callsTo('POST', '/sections/7/pdf')[0].headers['X-Opened']).toBe(openedHeader({ body: SECTION.body })['X-Opened']);
    await waitFor(() => expect(mockToast).toHaveBeenCalled());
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
    expect(JSON.parse(callsTo('PATCH', '/sections/7')[0].body)).toEqual({ title: 'T2' });
  });

  it('opens the image dialog empty, however it was closed', () => {
    renderEditor();
    const open = () => {
      fireEvent.click(screen.getByRole('button', { name: 'Insert Image' }));
      return within(screen.getByRole('dialog', { name: /Insert Image/ }));
    };
    let dialog = open();
    fireEvent.change(dialog.getByLabelText(/Alternative/), { target: { value: 'Setback diagram' } });
    fireEvent.click(dialog.getByRole('button', { name: 'Close' }));
    expect(screen.queryByRole('dialog')).toBeNull();
    dialog = open();
    expect(dialog.getByLabelText(/Alternative/)).toHaveValue('');
  });

  it('keeps the image dialog out of the section form and accepts only images on this site', async () => {
    const { container } = renderEditor();
    fireEvent.click(screen.getByRole('button', { name: 'Insert Image' }));
    const dialog = screen.getByRole('dialog', { name: /Insert Image/ });
    expect(container.querySelector('form').contains(dialog)).toBe(false);

    fireEvent.change(within(dialog).getByLabelText(/Alternative/), { target: { value: 'Setback diagram' } });
    for (const refused of ['https://elsewhere.example/a.png', '/api/backup/export']) {
      fireEvent.change(within(dialog).getByLabelText('Image URL'), { target: { value: refused } });
      fireEvent.click(within(dialog).getByRole('button', { name: 'Insert URL' }));
      expect(within(dialog).getByRole('alert')).toHaveTextContent('stored on this site');
    }

    fireEvent.change(within(dialog).getByLabelText('Image URL'), { target: { value: '/api/gallery/public/photos/3/image' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Insert URL' }));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByLabelText('Codified Text').value).toContain('![Setback diagram](/api/gallery/public/photos/3/image)');
    expect(callsTo('PATCH', '/sections/7')).toHaveLength(0);
  });

  it('keeps what was typed when a save is refused, and still counts the change summary as unsaved', async () => {
    routes.push(['PATCH', '/sections/7', () => jsonResponse({ detail: 'That number is taken' }, 400)]);
    renderEditor();
    const summary = screen.getByLabelText(/Change Summary/);
    fireEvent.change(screen.getByLabelText('Section # (required)'), { target: { value: '102' } });
    fireEvent.change(summary, { target: { value: 'Renumbered' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Section' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That number is taken');
    expect(screen.getByLabelText('Section # (required)')).toHaveValue('102');
    expect(summary).toHaveValue('Renumbered');
    expect(hasUnsavedChanges()).toBe(true);
    routes.unshift(['PATCH', '/sections/7', () => jsonResponse({ ...SECTION, section_number: '102' })]);
    fireEvent.click(screen.getByRole('button', { name: 'Save Section' }));
    await waitFor(() => expect(summary).toHaveValue(''));
    expect(JSON.parse(callsTo('PATCH', '/sections/7')[1].body)).toEqual({ section_number: '102', change_summary: 'Renumbered' });
    expect(screen.getByRole('heading', { name: /Section 102/ })).toBeInTheDocument();
    expect(hasUnsavedChanges()).toBe(false);
  });

  it('puts an uploaded picture where the cursor is, once it has a description', async () => {
    routes.push(['POST', '/sections/7/images', () => jsonResponse({ url: '/api/codification/public/images/5' })]);
    renderEditor();
    screen.getByLabelText('Codified Text').setSelectionRange(8, 8);
    fireEvent.click(screen.getByRole('button', { name: 'Insert Image' }));
    const dialog = within(screen.getByRole('dialog', { name: /Insert Image/ }));
    const upload = () => fireEvent.click(dialog.getByRole('button', { name: 'Upload & Insert' }));
    upload();
    expect(await dialog.findByRole('alert')).toHaveTextContent('Select an image file');
    fireEvent.change(dialog.getByLabelText('Upload image file'), { target: { files: [new File(['x'], 'map.png', { type: 'image/png' })] } });
    upload();
    await waitFor(() => expect(dialog.getByRole('alert')).toHaveTextContent('required for accessibility'));
    fireEvent.change(dialog.getByLabelText(/Alternative/), { target: { value: 'Zoning [map]' } });
    fireEvent.change(dialog.getByLabelText(/Caption/), { target: { value: 'Figure 1' } });
    upload();
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(callsTo('POST', '/sections/7/images')).toHaveLength(1);
    expect(screen.getByLabelText('Codified Text')).toHaveValue('Existing\n\n![Zoning map](/api/codification/public/images/5)\n*Figure 1*\n\n legal text.');
  });

  it('says so when the revision history cannot be loaded', async () => {
    routes.push(['GET', '/revisions', () => jsonResponse({ detail: 'History is unavailable' }, 500)]);
    renderEditor();
    expect(await screen.findByRole('alert')).toHaveTextContent('History is unavailable');
    expect(screen.queryByText('No revisions recorded yet.')).toBeNull();
  });
});

describe('section image warnings', () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

  it('keeps the warnings from a save on the page', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url, opts = {}) => (opts.method === 'PATCH'
      ? reply({ warnings: ['1 image needs a real description that says what it shows.'] })
      : reply([]))));
    render(<SectionEditor section={{ id: 4, section_number: '1.1', title: 'Fences', body: '' }} allSectionsMap={new Map()} />);
    fireEvent.change(screen.getByLabelText('Section Title (required)'), { target: { value: 'Fences and walls' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Section' }));
    expect(await screen.findByText(/needs a real description/)).toBeTruthy();
  });
});
