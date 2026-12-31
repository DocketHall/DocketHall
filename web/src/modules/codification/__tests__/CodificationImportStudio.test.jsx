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
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../../../test/fetch.js';
import { useApi } from '../../../core/useApi.js';
import CodificationImportStudio from '../CodificationImportStudio.jsx';

const mockToast = vi.fn();
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));

const file = (name) => new File(['%PDF-1.4'], name, { type: 'application/pdf' });
const node = (number, extra = {}) => ({ section_number: number, title: `Title ${number}`, body: `Body ${number}`, children: [], ...extra });
let imports;
let codeAsked;
let respond;

/** The rest of the page, which lists the chapters. */
const CodeOnScreen = () => { useApi('/api/codification/admin?q='); return null; };

beforeEach(() => {
  mockToast.mockReset();
  imports = [];
  codeAsked = 0;
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
    if (!opts?.method) {
      codeAsked += 1;
      return jsonResponse({ chapters: [] });
    }
    const files = opts.body instanceof FormData ? opts.body.getAll('files').map((f) => f.name) : [];
    const call = { url: String(url), body: opts.body, files };
    imports.push(call);
    return respond(call, imports.length - 1);
  });
});

afterEach(() => vi.restoreAllMocks());

function renderStudio(props = {}) {
  const view = render(<><CodeOnScreen /><CodificationImportStudio me={{ role: 'admin' }} chapters={[]} {...props} /></>);
  const input = view.container.querySelector('#codification-bulk-files');
  return { ...view, choose: (names) => fireEvent.change(input, { target: { files: names.map(file) } }) };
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
    const { choose } = renderStudio();
    choose(['a.pdf', 'b.pdf', 'c.pdf', 'd.pdf']);
    fireEvent.click(screen.getByRole('button', { name: /Analyze/ }));
    fireEvent.click(await screen.findByRole('button', { name: /Commit Preview/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    await waitFor(() => expect(codeAsked).toBe(2));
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
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('4 skipped'));
  });

  it('neither replaces nor publishes anything unless staff ask for it', async () => {
    respond = () => jsonResponse({ files_processed: 1 });
    const { choose } = renderStudio();
    const boxes = ['Overwrite existing', 'Publish immediately'].map((name) => screen.getByRole('checkbox', { name }));
    for (const box of boxes) expect(box).not.toBeChecked();
    choose(['a.pdf']);
    fireEvent.click(screen.getByRole('button', { name: /Bulk Import & Codify Now/ }));
    await waitFor(() => expect(imports).toHaveLength(1));
    expect(['overwrite_existing', 'publish_immediately'].map((name) => imports[0].body.get(name))).toEqual(['false', 'false']);
  });

  it('says which public sections an import left unchanged', async () => {
    respond = () => jsonResponse({
      files_processed: 1, sections_created: 1, published_skipped: 2, failed: [],
      warnings: ['2 published sections were left unchanged because "Publish immediately" is off: 1, 2.'],
    });
    const { choose } = renderStudio();
    expect(screen.getByText(/already public are left unchanged/)).toBeInTheDocument();
    choose(['good.pdf']);
    fireEvent.click(screen.getByRole('button', { name: /Bulk Import & Codify Now/ }));
    expect(await screen.findByText(/left unchanged because "Publish immediately" is off: 1, 2/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('2 left unchanged (already public)'));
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

  describe('when two files have the same section number', () => {
    const analyzed = ({ body, files }) => jsonResponse(body.get('commit') === 'true'
      ? { sections_created: files.length, files_processed: files.length }
      : {
        files_processed: files.length,
        chapters: [{ code_prefix: '3XX', title: 'Land', sections: files.map((f) => node(f === 'd.pdf' ? 'a.pdf' : f, { source_filename: f })) }],
      });
    const numbers = () => screen.getAllByLabelText('Preview section number');
    const saves = () => imports.filter((c) => c.body.get('commit') === 'true');

    it.each([
      ['renumbered', () => fireEvent.change(numbers()[3], { target: { value: '306' } })],
      ['removed', () => fireEvent.click(screen.getAllByRole('button', { name: 'Remove a.pdf Title a.pdf' })[1])],
    ])('saves the preview only after one is %s', async (_, correct) => {
      respond = analyzed;
      const { choose } = renderStudio();
      choose(['a.pdf', 'b.pdf', 'c.pdf', 'd.pdf']);
      fireEvent.click(screen.getByRole('button', { name: /Analyze/ }));
      expect(await screen.findByRole('alert')).toHaveTextContent('a.pdf: 2 times (a.pdf, d.pdf)');
      expect(numbers().map((i) => i.getAttribute('aria-invalid'))).toEqual(['true', null, null, 'true']);
      const commit = screen.getByRole('button', { name: /Commit Preview/ });
      expect(commit).toHaveAttribute('aria-disabled', 'true');
      fireEvent.click(commit);
      expect(saves()).toHaveLength(0);
      correct();
      expect(screen.queryByRole('alert')).toBeNull();
      fireEvent.click(commit);
      await waitFor(() => expect(saves().length).toBeGreaterThan(0));
    });

    it('imports nothing without a preview, and shows the preview instead', async () => {
      respond = analyzed;
      const { choose } = renderStudio();
      choose(['a.pdf', 'b.pdf', 'c.pdf', 'd.pdf']);
      fireEvent.click(screen.getByRole('button', { name: /Bulk Import & Codify Now/ }));
      expect(await screen.findByText(/Nothing was imported/)).toBeInTheDocument();
      expect(numbers()).toHaveLength(4);
      expect(saves()).toHaveLength(0);
    });
  });

  it('imports several batches without a preview when no number is used twice', async () => {
    respond = ({ body, files }) => jsonResponse(body.get('commit') === 'true'
      ? { sections_created: files.length, files_processed: files.length, warnings: ['note'] }
      : { files_processed: files.length, warnings: ['note'], chapters: [{ code_prefix: '3XX', title: 'Land', sections: files.map((f) => node(f)) }] });
    const { choose } = renderStudio();
    choose(['a.pdf', 'b.pdf', 'c.pdf', 'd.pdf']);
    fireEvent.click(screen.getByRole('button', { name: /Bulk Import & Codify Now/ }));
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith(expect.stringContaining('Imported 4 PDFs: 0 chapters and 4 sections created'), 'ok'));
    expect(imports.map((c) => c.body.get('commit'))).toEqual(['false', 'false', 'true', 'true']);
    expect(screen.getAllByText('note')).toHaveLength(1);
  });

  it('compares every web address before it imports any', async () => {
    const url = (n) => `https://city.example/${n}.pdf`;
    respond = ({ url: path, body }) => {
      if (path.includes('discover')) return jsonResponse({ items: [1, 2, 3, 4].map((n) => ({ url: url(n), title: `File ${n}` })) });
      const { items } = JSON.parse(body);
      return jsonResponse({
        files_processed: items.length,
        chapters: [{ code_prefix: '3XX', title: 'Land', sections: items.map((it) => node(it.url === url(4) ? '1' : it.url.at(-5), { source_filename: it.url })) }],
      });
    };
    renderStudio();
    fireEvent.click(screen.getByText(/Crawl Website/));
    fireEvent.change(document.querySelector('#crawl-page-url'), { target: { value: 'https://city.example' } });
    fireEvent.click(screen.getByRole('button', { name: /Scan Webpage/ }));
    fireEvent.click(await screen.findByRole('button', { name: /Import & Codify Selected/ }));
    expect(await screen.findByText(/1: 2 times/)).toBeInTheDocument();
    expect(imports.slice(1).map((c) => JSON.parse(c.body).commit)).toEqual([false, false]);
  });

  it('names chosen files that are not PDFs', () => {
    respond = () => jsonResponse({});
    const { choose } = renderStudio();
    choose(['a.pdf', 'notes.docx', '.DS_Store']);
    expect(screen.getByRole('alert')).toHaveTextContent('notes.docx: skipped (only PDF files can be imported)');
    expect(screen.getByRole('alert')).not.toHaveTextContent('DS_Store');
    expect(screen.getByText(/Ready:/)).toHaveTextContent('1 file');
  });
});
