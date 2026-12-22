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
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import CodificationImportStudio from '../CodificationImportStudio.jsx';

const mockShowToast = vi.fn();
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockShowToast }));

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } });
}

const file = (name) => new File(['%PDF-1.4'], name, { type: 'application/pdf' });
const node = (number, extra = {}) => ({ section_number: number, title: `Title ${number}`, body: `Body ${number}`, children: [], ...extra });

let imports;
let respond;

beforeEach(() => {
  mockShowToast.mockReset();
  imports = [];
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
    const files = opts.body instanceof FormData ? opts.body.getAll('files').map((f) => f.name) : [];
    const call = { url: String(url), body: opts.body, files };
    imports.push(call);
    return respond(call, imports.length - 1);
  });
});
afterEach(() => vi.restoreAllMocks());

function renderStudio(props = {}) {
  const onRefresh = vi.fn(async () => {});
  const view = render(<CodificationImportStudio me={{ role: 'admin' }} chapters={[]} onRefresh={onRefresh} {...props} />);
  const input = view.container.querySelector('#codification-bulk-files');
  return { ...view, onRefresh, choose: (names) => fireEvent.change(input, { target: { files: names.map(file) } }) };
}

const readTree = (call) => call.body.get('override_tree').text().then((t) => JSON.parse(t));

describe('City Code import studio', () => {
  it('commits a reviewed preview batch by batch, each PDF or .zip with its own sections', async () => {
    respond = ({ body, files }) => jsonResponse(body.get('commit') === 'true'
      ? { sections_created: 1, files_processed: files.length, warnings: [], failed: [] }
      : { files_processed: files.length, chapters: [{ code_prefix: '1XX', title: 'General', sections: files.map((f) => node(f)) }] });
    const { choose } = renderStudio();
    choose(['a.pdf', 'b.pdf', 'c.pdf', 'd.pdf', 'more.zip']);
    fireEvent.click(screen.getByRole('button', { name: /Analyze/ }));
    fireEvent.click(await screen.findByRole('button', { name: /Commit Preview/ }));
    await waitFor(() => expect(imports).toHaveLength(6));
    const commits = imports.slice(3);
    expect(commits.map((c) => c.files)).toEqual([['a.pdf', 'b.pdf', 'c.pdf'], ['d.pdf'], ['more.zip']]);
    for (const c of commits) {
      const tree = await readTree(c);
      expect(tree.flatMap((ch) => ch.sections.map((s) => s.section_number))).toEqual(c.files);
      expect(tree[0].sections[0]).not.toHaveProperty('_batch');
    }
  });

  it('keeps only the unsaved part of a preview when a later batch fails', async () => {
    respond = ({ body, files }) => {
      if (body.get('commit') !== 'true') {
        return jsonResponse({ files_processed: files.length, chapters: [{ code_prefix: '1XX', title: 'General', sections: files.map((f) => node(f)) }] });
      }
      return files.includes('d.pdf') ? jsonResponse({ detail: 'Try later' }, 503) : jsonResponse({ sections_created: 3 });
    };
    const { choose, onRefresh } = renderStudio();
    choose(['a.pdf', 'b.pdf', 'c.pdf', 'd.pdf']);
    fireEvent.click(screen.getByRole('button', { name: /Analyze/ }));
    fireEvent.click(await screen.findByRole('button', { name: /Commit Preview/ }));
    await waitFor(() => expect(mockShowToast).toHaveBeenCalledWith('Try later', 'error'));
    await waitFor(() => expect(onRefresh).toHaveBeenCalled());
    expect(screen.getAllByLabelText('Preview section number').map((i) => i.value)).toEqual(['d.pdf']);
  });

  it('keeps every level of text when flattening', async () => {
    const deep = node('1', { children: [node('1.1', { children: [node('1.1.1')] })] });
    respond = ({ body }) => jsonResponse(body.get('commit') === 'true' ? {} : { files_processed: 1, chapters: [{ code_prefix: '1XX', title: 'G', sections: [deep] }] });
    const { choose } = renderStudio();
    choose(['a.pdf']);
    fireEvent.click(screen.getByRole('button', { name: /Analyze/ }));
    fireEvent.click((await screen.findAllByRole('button', { name: /Flatten/ }))[0]);
    fireEvent.click(screen.getByRole('button', { name: /Commit Preview/ }));
    await waitFor(() => expect(imports).toHaveLength(2));
    const [{ sections: [sec] }] = await readTree(imports[1]);
    expect(sec.children).toEqual([]);
    for (const text of ['Body 1', 'Body 1.1', 'Body 1.1.1', 'Title 1.1.1']) expect(sec.body).toContain(text);
  });

  it('reports files that failed, were skipped, or need checking', async () => {
    respond = () => jsonResponse({
      files_processed: 1, sections_created: 1, sections_skipped: 4,
      failed: [{ filename: 'bad.pdf', error: 'Could not read this PDF.' }],
      warnings: ['good.pdf: page 3 could not be read'],
    });
    const { choose } = renderStudio();
    choose(['good.pdf', 'bad.pdf']);
    fireEvent.click(screen.getByRole('button', { name: /Bulk Import & Codify Now/ }));
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('bad.pdf: Could not read this PDF.');
    expect(alert).toHaveTextContent('page 3 could not be read');
    expect(screen.getByRole('status')).toHaveTextContent('4 skipped');
  });

  it('says which public sections an import left unchanged', async () => {
    respond = () => jsonResponse({
      files_processed: 1, sections_created: 1, published_skipped: 2, failed: [],
      warnings: ['2 published section(s) were left unchanged because "Publish immediately" is off: 1, 2.'],
    });
    const { choose } = renderStudio();
    const publish = screen.getByRole('checkbox', { name: 'Publish immediately' });
    if (publish.checked) fireEvent.click(publish);
    expect(screen.getByText(/already public are left unchanged/)).toBeInTheDocument();
    choose(['good.pdf']);
    fireEvent.click(screen.getByRole('button', { name: /Bulk Import & Codify Now/ }));
    expect(await screen.findByText(/left unchanged because "Publish immediately" is off: 1, 2/)).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('2 left unchanged (already public)');
  });

  it('clears the file input, so the same file can be chosen again', () => {
    respond = () => jsonResponse({});
    const { container } = renderStudio();
    const input = container.querySelector('#codification-bulk-files');
    const setValue = vi.fn();
    Object.defineProperty(input, 'value', { configurable: true, get: () => 'x', set: setValue });
    fireEvent.change(input, { target: { files: [file('a.pdf')] } });
    expect(setValue).toHaveBeenCalledWith('');
    expect(screen.getByText(/Ready:/)).toHaveTextContent('a.pdf');
  });
});
