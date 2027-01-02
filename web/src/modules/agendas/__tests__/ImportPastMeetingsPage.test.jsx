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
import { beforeEach, expect, it, vi } from 'vitest';
import ImportPastMeetingsPage from '../pastMeetings/ImportPastMeetingsPage.jsx';
import { pagesOfFiles } from '../pastMeetings/siteExport.js';
import { hasUnsavedChanges } from '../../../core/unsavedChanges.js';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const GUESS = { meeting_date: '2012-05-08', body: 'City Council', file_kind: 'packet', special: false, notes: [], problem: '' };
let guesses;
let sent;
let importOne;
let lookInside;

beforeEach(() => {
  sent = [];
  guesses = {};
  importOne = () => ({ agenda_id: 7, agenda_title: 'Regular Meeting', added: true, notes: [] });
  mockApi.mockReset();
  mockApi.mockImplementation(async (path, opts = {}) => {
    if (path === '/api/agendas/preferences') return { bodies: ['City Council', 'Parks Committee'] };
    if (path.endsWith('/read-names')) return { files: JSON.parse(opts.body).names.map((name) => ({ name, ...GUESS, ...guesses[name] })) };
    const fields = Object.fromEntries(opts.body);
    if (path.endsWith('/read-heading')) return lookInside(fields.file.name);
    sent.push({ ...fields, file: fields.file.name });
    return importOne(fields.file.name);
  });
});

const row = (name) => screen.getByRole('cell', { name }).closest('tr');

async function choose(...names) {
  const onNavigate = vi.fn();
  render(<ImportPastMeetingsPage onNavigate={onNavigate} />);
  const files = names.map((name) => new File(['x'], name));
  fireEvent.change(await screen.findByLabelText('Choose Files'), { target: { files } });
  await screen.findByRole('cell', { name: names[0] });
  return onNavigate;
}

it('sends each file with what its name said and a person corrected', async () => {
  const onNavigate = await choose('a.pdf', 'b.pdf');
  fireEvent.change(screen.getByLabelText('Meeting date of b.pdf'), { target: { value: '2012-06-12' } });
  fireEvent.change(screen.getByLabelText('Board of b.pdf'), { target: { value: 'Parks Committee' } });
  fireEvent.change(screen.getByLabelText('Meeting type of b.pdf'), { target: { value: 'special' } });
  fireEvent.change(screen.getByLabelText('What b.pdf is'), { target: { value: 'minutes' } });
  expect(hasUnsavedChanges()).toBe(true);
  fireEvent.click(screen.getByRole('button', { name: 'Import 2 Files' }));
  await waitFor(() => expect(screen.getAllByText('Added to')).toHaveLength(2));
  expect(sent).toEqual([
    { file: 'a.pdf', meeting_date: '2012-05-08', body: 'City Council', file_kind: 'packet', special: 'false', reason: '' },
    { file: 'b.pdf', meeting_date: '2012-06-12', body: 'Parks Committee', file_kind: 'minutes', special: 'true', reason: '' },
  ]);
  await waitFor(() => expect(hasUnsavedChanges()).toBe(false));
  fireEvent.click(within(row('a.pdf')).getByRole('button', { name: 'Regular Meeting' }));
  expect(onNavigate).toHaveBeenCalledWith('#agendas/7');
});

it('holds back files with an empty box or a problem, and fills only the empty boxes', async () => {
  guesses = { 'a.pdf': { body: '', file_kind: null }, 'old.doc': { problem: 'This is an old Word file' } };
  await choose('a.pdf', 'b.pdf', 'old.doc');
  expect(screen.getByRole('button', { name: 'Import 1 File' })).toBeEnabled();
  expect(within(row('old.doc')).getByText('This is an old Word file')).toBeTruthy();
  fireEvent.change(screen.getByLabelText('Board for files that do not say'), { target: { value: 'Parks Committee' } });
  fireEvent.change(screen.getByLabelText('Kind for files that do not say'), { target: { value: 'minutes' } });
  expect(screen.getByLabelText('Board of a.pdf').value).toBe('Parks Committee');
  expect(screen.getByLabelText('What a.pdf is').value).toBe('minutes');
  expect(screen.getByLabelText('Board of b.pdf').value).toBe('City Council');
  expect(screen.getByRole('button', { name: 'Import 2 Files' })).toBeEnabled();
});

it('names why a file was refused, sends the others, and can send it again', async () => {
  importOne = (name) => {
    if (name === 'a.pdf') throw new Error('This meeting already has its packet');
    return { agenda_id: 7, agenda_title: 'Regular Meeting', added: false, notes: [] };
  };
  await choose('a.pdf', 'b.pdf');
  fireEvent.click(screen.getByRole('button', { name: 'Import 2 Files' }));
  expect(await within(row('a.pdf')).findByText('This meeting already has its packet')).toBeTruthy();
  expect(within(row('b.pdf')).getByText('Was already on')).toBeTruthy();
  fireEvent.change(screen.getByLabelText('What a.pdf is'), { target: { value: 'attachment' } });
  importOne = () => ({ agenda_id: 7, agenda_title: 'Regular Meeting', added: true, notes: ['Check this'] });
  await waitFor(() => expect(screen.getByRole('button', { name: 'Import 1 File' })).toBeEnabled());
  fireEvent.click(screen.getByRole('button', { name: 'Import 1 File' }));
  expect(await within(row('a.pdf')).findByText('Check this')).toBeTruthy();
  expect(sent.map((s) => s.file)).toEqual(['a.pdf', 'b.pdf', 'a.pdf']);
});

it('looks inside the PDFs with an empty box, and keeps what the name or a person said', async () => {
  const empty = { meeting_date: '', body: '', file_kind: null };
  guesses = { '001.pdf': { ...empty, body: 'Parks Committee' }, '002.pdf': empty, 'c.docx': empty };
  lookInside = (name) => {
    if (name === '002.pdf') throw new Error('This PDF is damaged');
    return { name, ...GUESS, file_kind: 'minutes', special: true, notes: ['Looks closed'] };
  };
  await choose('001.pdf', '002.pdf', 'c.docx', 'd.pdf');
  fireEvent.click(screen.getByRole('button', { name: 'Look Inside 2 Files' }));
  expect(await within(row('002.pdf')).findByText('This PDF is damaged')).toBeTruthy();
  expect(screen.getByLabelText('Meeting date of 001.pdf').value).toBe('2012-05-08');
  expect(screen.getByLabelText('Board of 001.pdf').value).toBe('Parks Committee');
  expect(screen.getByLabelText('What 001.pdf is').value).toBe('minutes');
  expect(screen.getByLabelText('Meeting type of 001.pdf').value).toBe('special');
  expect(within(row('001.pdf')).getByText('Looks closed')).toBeTruthy();
});

const post = (id, type, title, rest = '') => `<item><title>${title}</title><wp:post_id>${id}</wp:post_id><wp:post_type>${type}</wp:post_type>${rest}</item>`;
const content = (html) => `<content:encoded><![CDATA[${html}]]></content:encoded>`;
const exported = (...items) => `<rss xmlns:wp="w" xmlns:content="c"><channel>${items.join('')}</channel></rss>`;
const OLD_SITE = exported(
  post(1, 'page', '2012 Minutes', content('<a href="https://old.example/wp-content/uploads/2024/05/May-8.pdf">May 8</a> <a href="/up/Both.pdf?x=1">b</a>')),
  post(2, 'page', 'Parks / Trails', content('<a href="/up/Both.pdf">b</a> <a href="/up/A%20map.docx">map</a>')),
  post(3, 'attachment', 'Alone', '<wp:attachment_url>https://old.example/up/Alone.pdf</wp:attachment_url><wp:post_parent>2</wp:post_parent>'),
  post(4, 'attachment', 'May', '<wp:attachment_url>https://old.example/up/May-8.pdf</wp:attachment_url><wp:post_parent>2</wp:post_parent>'),
);

it('finds the page that linked each file of an old website', () => {
  expect(Object.fromEntries(pagesOfFiles(OLD_SITE))).toEqual({ 'May-8.pdf': '2012 Minutes', 'A map.docx': 'Parks   Trails', 'Alone.pdf': 'Parks   Trails' });
  expect(() => pagesOfFiles('<rss><channel><item><title>News</title></item></channel></rss>')).toThrow(/not an export/);
  expect(() => pagesOfFiles('not xml')).toThrow(/not an export/);
});

it('reads the names again with the pages of the old website', async () => {
  guesses = { 'May-8.pdf': { meeting_date: '', file_kind: null }, '2012 Minutes/May-8.pdf': { file_kind: 'minutes' } };
  await choose('May-8.pdf');
  const xml = new File([OLD_SITE], 'export.xml');
  xml.text = async () => OLD_SITE; // jsdom has no File.text
  fireEvent.change(screen.getByLabelText('Choose a WordPress Export'), { target: { files: [xml] } });
  await waitFor(() => expect(screen.getByLabelText('What May-8.pdf is').value).toBe('minutes'));
  expect(screen.getByLabelText('Meeting date of May-8.pdf').value).toBe('2012-05-08');
});
