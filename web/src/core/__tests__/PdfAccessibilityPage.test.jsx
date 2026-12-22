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
import { jsonResponse } from '../../test/fetch.js';
import PdfAccessibilityPage from '../PdfAccessibilityPage.jsx';

const mockToast = vi.fn();
vi.mock('../toast.jsx', () => ({ useToast: () => mockToast }));

const doc = (id) => ({ source_type: 'record', source_id: id, module: 'Records', title: `Doc ${id}`, filename: `${id}.pdf`, summary: 'Non-Compliant', score: 40, checks: [] });
const summary = (extra) => ({ total: 1, scanned: 1, total_available: 1, average_score: 40, non_compliant: 1, has_more: false, next_offset: null, ...extra });
const COMPANION = {
  id: 1, status: 'draft', title: 'Doc 1', source_page_count: 2, used_ocr: false, updated_at: 'v1',
  html_content: '<article><p>Corrected by hand: fee is $25.00</p></article>',
};
const CONVERSION = {
  title: 'Doc 1', page_count: 2, used_ocr: true, language: 'es', source_sha256: 'abc', html: '<article><p>raw</p></article>',
  pages: [{ page: 1, paragraphs: ['Raw conversion text'] }], warnings: ['Page 2 could not be read.'], unread_pages: [2],
};
let calls;
let routes;

beforeEach(() => {
  mockToast.mockReset();
  window.history.replaceState(null, '', '/app/pdf-accessibility');
  calls = [];
  routes = [['GET', '/api/pdf/audit?', () => jsonResponse({ summary: summary(), items: [doc(1)] })]];
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts = {}) => {
    const call = { url: String(url), method: (opts.method || 'GET').toUpperCase(), body: opts.body };
    calls.push(call);
    const hit = routes.find(([method, part]) => method === call.method && call.url.includes(part));
    return hit ? hit[2](call) : jsonResponse({ detail: 'Not found' }, 404);
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  window.history.replaceState(null, '', '/');
});

const bodyOf = (method, part) => JSON.parse(calls.find((c) => c.method === method && c.url.includes(part)).body);
const openDoc = async () => fireEvent.click(await screen.findByRole('button', { name: 'Accessible HTML: Doc 1' }));

describe('PDF accessibility companions', () => {
  it('reviews the saved version, not a fresh conversion, and approves exactly that version', async () => {
    routes.push(['GET', '/api/pdf/companions/record/1', () => jsonResponse(COMPANION)]);
    routes.push(['POST', '/approve', () => jsonResponse({ ...COMPANION, status: 'approved', updated_at: 'v2' })]);
    render(<PdfAccessibilityPage />);
    await openDoc();
    const frame = await screen.findByTitle('Saved accessible version');
    expect(frame.getAttribute('srcdoc')).toContain('Corrected by hand');
    expect(frame).toHaveAttribute('sandbox', '');
    expect(screen.getByText('$25.00')).toBeInTheDocument();
    expect(calls.some((c) => c.url.endsWith('/html'))).toBe(false);

    for (const name of [/Numbers, dates/, /Headings, lists/, /Meaningful images/]) fireEvent.click(screen.getByLabelText(name));
    fireEvent.click(screen.getByRole('button', { name: /Approve & Publish/ }));
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith(expect.stringContaining('Approved'), 'ok'));
    expect(bodyOf('POST', '/approve')).toMatchObject({ expected_updated_at: 'v1', numbers_dates_checked: true });
  });

  it('saves a conversion with the file it came from and its language, and warns about unread pages', async () => {
    routes.push(['GET', '/record/1/html', () => jsonResponse(CONVERSION)]);
    routes.push(['PUT', '/api/pdf/companions/record/1', () => jsonResponse(COMPANION)]);
    render(<PdfAccessibilityPage />);
    await openDoc();
    expect(await screen.findByText('Raw conversion text')).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('Page 2 could not be read.');
    expect(screen.queryByRole('button', { name: /Approve & Publish/ })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Save Companion Draft' }));
    expect(await screen.findByTitle('Saved accessible version')).toBeInTheDocument();
    expect(bodyOf('PUT', '/companions/')).toMatchObject({ source_sha256: 'abc', language: 'es' });
  });

  it('does not offer approval when the PDF has changed since the version was saved', async () => {
    routes.push(['GET', '/api/pdf/companions/record/1', () => jsonResponse({ ...COMPANION, status: 'stale' })]);
    render(<PdfAccessibilityPage />);
    await openDoc();
    expect(await screen.findByText(/cannot be approved/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Approve & Publish/ })).toBeNull();
  });

  it('does not treat a failed lookup as having no saved version', async () => {
    routes.push(['GET', '/api/pdf/companions/record/1', () => jsonResponse({ detail: 'Database busy' }, 500)]);
    render(<PdfAccessibilityPage />);
    await openDoc();
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Database busy', 'error'));
    expect(screen.queryByRole('dialog')).toBeNull();
  });
});

describe('PDF accessibility audit, requests and settings', () => {
  it('says how much of the site was checked and continues from there', async () => {
    routes.unshift(['GET', '/api/pdf/audit?', ({ url }) => jsonResponse(url.includes('offset=50')
      ? { summary: summary({ scanned: 10, total: 10, total_available: 60, average_score: 100 }), items: [doc(2)] }
      : { summary: summary({ scanned: 50, total: 50, total_available: 60, has_more: true, next_offset: 50 }), items: [doc(1)] })]);
    render(<PdfAccessibilityPage />);
    expect(await screen.findByText(/Checked 50 of 60 stored PDFs/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Check More PDFs' }));
    expect(await screen.findByText(/Checked 60 of 60 stored PDFs/)).toBeInTheDocument();
    expect(screen.getByText('Doc 1')).toBeInTheDocument();
    expect(screen.getByText('Doc 2')).toBeInTheDocument();
    expect(screen.getByText('50%')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Check More PDFs' })).toBeNull();
  });

  it('does not overwrite the language of a stored PDF', async () => {
    routes.push(['POST', '/api/pdf/audit/remediate', () => jsonResponse({})]);
    render(<PdfAccessibilityPage />);
    fireEvent.click(await screen.findByRole('button', { name: /Fix metadata and OCR/ }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith('/remediate'))).toBe(true));
    expect(bodyOf('POST', '/remediate')).not.toHaveProperty('language');
  });

  it('sends a resolution note only when it was edited, and links to the document', async () => {
    routes.push(['GET', '/remediation-requests', () => jsonResponse({ items: [
      { id: 5, document_title: 'Budget', document_url: '/api/records/files/3/download', status: 'open', resolution_note: 'Called back', sla_target_days: 5 },
      { id: 6, document_title: 'Other', document_url: 'https://elsewhere.example/x', status: 'open', sla_target_days: 5 },
    ] })]);
    routes.push(['PATCH', '/remediation-requests/5', () => jsonResponse({})]);
    render(<PdfAccessibilityPage />);
    fireEvent.click(await screen.findByRole('tab', { name: /Accessibility Requests/ }));
    fireEvent.click((await screen.findAllByRole('button', { name: 'Start' }))[0]);
    await waitFor(() => expect(calls.some((c) => c.method === 'PATCH')).toBe(true));
    expect(bodyOf('PATCH', '/5')).toEqual({ status: 'in_progress' });
    const links = screen.getAllByRole('link', { name: /Open the document/ });
    expect(links.map((l) => l.getAttribute('href'))).toEqual(['/api/records/files/3/download']);
  });

  it('never shows an editable policy it could not read', async () => {
    let ok = false;
    routes.push(['GET', '/api/pdf/settings', () => (ok ? jsonResponse({ publish_policy: 'strict', remediation_sla_days: 7 }) : jsonResponse({ detail: 'Settings unavailable' }, 500))]);
    render(<PdfAccessibilityPage />);
    fireEvent.click(await screen.findByRole('tab', { name: /Policy/ }));
    const alert = await screen.findByText(/Settings unavailable/);
    expect(screen.queryByRole('button', { name: 'Save Policy Settings' })).toBeNull();
    ok = true;
    fireEvent.click(within(alert).getByRole('button', { name: 'Try again' }));
    expect(await screen.findByLabelText(/Publishing guardrail/)).toHaveValue('strict');
  });
});

describe('PDF accessibility honesty and publishing', () => {
  it('never calls a result compliant and offers no conversion for Word files', async () => {
    routes.unshift(['GET', '/api/pdf/audit?', () => jsonResponse({
      summary: summary({ needs_review: 1, non_compliant: 0 }),
      items: [
        { ...doc(1), summary: 'Needs human review', score: 100 },
        { ...doc(2), filename: '2.docx', is_pdf: false },
      ],
      warnings: ['Add the accessibility contact\'s phone number and email.'],
    })]);
    render(<PdfAccessibilityPage />);
    expect(await screen.findByText(/phone number and email/)).toBeInTheDocument();
    expect(screen.queryByText(/^Compliant/)).toBeNull();
    expect(screen.queryByRole('button', { name: 'Accessible HTML: Doc 2' })).toBeNull();
    expect(screen.getByRole('button', { name: 'Mark reviewed: Doc 2' })).toBeInTheDocument();
  });

  it('blocks approval until each unconverted item is handled, and retires the PDF by default', async () => {
    routes.push(['GET', '/api/pdf/companions/record/1', () => jsonResponse({ ...COMPANION, gaps: [{ id: 'images-1', message: 'Page 1: an image was not converted.' }] })]);
    routes.push(['POST', '/approve', () => jsonResponse({ ...COMPANION, status: 'approved' })]);
    render(<PdfAccessibilityPage />);
    await openDoc();
    for (const name of [/Numbers, dates/, /Headings, lists/, /Meaningful images/]) fireEvent.click(await screen.findByLabelText(name));
    const approve = screen.getByRole('button', { name: /Approve & Publish/ });
    expect(approve).toHaveAttribute('aria-disabled', 'true');
    fireEvent.click(screen.getByLabelText(/an image was not converted/));
    fireEvent.click(approve);
    await waitFor(() => expect(calls.some((c) => c.url.endsWith('/approve'))).toBe(true));
    expect(bodyOf('POST', '/approve')).toMatchObject({ publication: 'web_only', resolved_gaps: ['images-1'] });
  });
});

describe('fixing a stored PDF', () => {
  let fetchSpy;

  beforeEach(() => { window.confirm = vi.fn(() => true); });

  afterEach(() => vi.restoreAllMocks());

  it('PdfAccessibilityPage sends valid JSON when clicking Remediate', async () => {
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      if (String(url).startsWith('/api/pdf/audit?')) {
        return jsonResponse({
          summary: { total: 1, average_score: 50, compliant: 0, needs_attention: 0, non_compliant: 1 },
          items: [{
            source_type: 'agenda_packet',
            source_id: 7,
            module: 'Agendas',
            title: 'Oakridge Connections Committee — 2026-11-09 — Packet',
            filename: 'packet.pdf',
            page_count: 4,
            summary: 'Non-Compliant',
            score: 50,
            checks: [{ id: 'title', label: 'Document Title', status: 'fail', detail: 'Missing' }],
          }],
        });
      }
      if (url === '/api/pdf/audit/remediate') {
        return jsonResponse({ before: { score: 50 }, after: { score: 92 }, actions_taken: ['Set /Title'] });
      }
      return jsonResponse({});
    });

    render(<PdfAccessibilityPage />);
    const remBtn = await screen.findByRole('button', { name: /Fix metadata and OCR/i });
    fireEvent.click(remBtn);

    await waitFor(() => {
      const postCall = fetchSpy.mock.calls.find(([u]) => u === '/api/pdf/audit/remediate');
      expect(postCall).toBeTruthy();
      expect(typeof postCall[1].body).toBe('string');
      expect(JSON.parse(postCall[1].body)).toMatchObject({
        source_type: 'agenda_packet',
        source_id: 7,
      });
    });
  });
});
