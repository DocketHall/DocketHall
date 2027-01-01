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
import { openedHeader } from '../../../core/openedText.js';
import { hasUnsavedChanges } from '../../../core/unsavedChanges.js';
import { jsonResponse } from '../../../test/fetch.js';
import PdfAccessibilityPage from '../PdfAccessibilityPage.jsx';

const mockToast = vi.fn();
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));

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
  window.confirm = vi.fn(() => true);
  calls = [];
  routes = [['GET', '/api/pdf/audit?', () => jsonResponse({ summary: summary(), items: [doc(1)] })]];
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts = {}) => {
    const call = { url: String(url), method: (opts.method || 'GET').toUpperCase(), body: opts.body, headers: opts.headers };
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
const openDoc = async () => fireEvent.click(await screen.findByRole('button', { name: 'Web version: Doc 1' }));

describe('opened while another scan runs', () => {
  const busy = () => jsonResponse({ detail: 'PDF compliance checker is busy. Please retry shortly.' }, 503);
  const scans = () => calls.filter((c) => c.url.includes('/api/pdf/audit?')).length;
  const pass = (ms) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('says that it waits, and shows the files when there is room', async () => {
    const free = routes[0][2];
    routes[0][2] = busy;
    render(<PdfAccessibilityPage canManageSettings />);
    await pass(0);
    expect(screen.getByText(/^Another scan is running/)).toHaveAttribute('role', 'status');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    routes[0][2] = free;
    await pass(10_000);
    expect(screen.getByText('Doc 1')).toBeInTheDocument();
    expect(screen.queryByText(/^Another scan is running/)).not.toBeInTheDocument();
    expect(scans()).toBe(2);
  });

  it('gives up after two minutes, and does not ask for a page that was closed', async () => {
    routes[0][2] = busy;
    const { unmount } = render(<PdfAccessibilityPage canManageSettings />);
    await pass(100_000);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    await pass(10_001); // the answer is drawn a tick after it arrives
    expect(screen.getByRole('alert')).toHaveTextContent('PDF compliance checker is busy');
    expect(screen.queryByText(/^Another scan is running/)).not.toBeInTheDocument();
    expect(scans()).toBe(12);
    fireEvent.click(screen.getByRole('button', { name: 'Rescan PDFs' }));
    await pass(0);
    unmount();
    await pass(60_000);
    expect(scans()).toBe(13);
  });

  it('shows another failure at once', async () => {
    routes[0][2] = () => jsonResponse({ detail: 'The storage is down' }, 500);
    render(<PdfAccessibilityPage canManageSettings />);
    await pass(0);
    expect(screen.getByRole('alert')).toHaveTextContent('The storage is down');
    expect(scans()).toBe(1);
  });
});

describe('PDF accessibility companions', () => {
  it('reviews the saved version, not a fresh conversion, and approves exactly that version', async () => {
    routes.push(['GET', '/api/pdf/companions/record/1', () => jsonResponse(COMPANION)]);
    routes.push(['POST', '/approve', () => jsonResponse({ ...COMPANION, status: 'approved', updated_at: 'v2' })]);
    render(<PdfAccessibilityPage canManageSettings />);
    await openDoc();
    const frame = await screen.findByTitle('Saved web version');
    expect(frame.getAttribute('srcdoc')).toContain('Corrected by hand');
    expect(frame).toHaveAttribute('sandbox', '');
    expect(screen.getByText('$25.00')).toBeInTheDocument();
    expect(calls.some((c) => c.url.endsWith('/html'))).toBe(false);

    for (const name of [/Numbers, dates/, /Headings, lists/, /Meaningful images/]) fireEvent.click(screen.getByLabelText(name));
    fireEvent.click(screen.getByRole('button', { name: /Approve & Publish/ }));
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith(expect.stringContaining('Approved'), 'ok'));
    expect(bodyOf('POST', '/approve')).toMatchObject({ numbers_dates_checked: true });
    expect(calls.find((c) => c.method === 'POST' && c.url.endsWith('/approve')).headers['X-Opened']).toMatch(/html_content:[0-9a-f]{8}/);
  });

  it('saves a conversion with the file it came from and its language, and warns about unread pages', async () => {
    routes.push(['GET', '/record/1/html', () => jsonResponse(CONVERSION)]);
    routes.push(['PUT', '/api/pdf/companions/record/1', () => jsonResponse(COMPANION)]);
    render(<PdfAccessibilityPage canManageSettings />);
    await openDoc();
    expect(await screen.findByText('Raw conversion text')).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('Page 2 could not be read.');
    expect(screen.queryByRole('button', { name: /Approve & Publish/ })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Save as Draft' }));
    expect(await screen.findByTitle('Saved web version')).toBeInTheDocument();
    expect(bodyOf('PUT', '/companions/')).toMatchObject({ source_sha256: 'abc', language: 'es' });
  });

  it('does not offer approval when the PDF has changed since the version was saved', async () => {
    routes.push(['GET', '/api/pdf/companions/record/1', () => jsonResponse({ ...COMPANION, status: 'stale' })]);
    render(<PdfAccessibilityPage canManageSettings />);
    await openDoc();
    expect(await screen.findByText(/cannot be approved/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Approve & Publish/ })).toBeNull();
  });

  it('does not treat a failed lookup as having no saved version', async () => {
    routes.push(['GET', '/api/pdf/companions/record/1', () => jsonResponse({ detail: 'Database busy' }, 500)]);
    render(<PdfAccessibilityPage canManageSettings />);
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
    render(<PdfAccessibilityPage canManageSettings />);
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
    render(<PdfAccessibilityPage canManageSettings />);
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
    render(<PdfAccessibilityPage canManageSettings />);
    fireEvent.click(await screen.findByRole('tab', { name: /Accessibility Requests/ }));
    fireEvent.click((await screen.findAllByRole('button', { name: /^Start request/ }))[0]);
    await waitFor(() => expect(calls.some((c) => c.method === 'PATCH')).toBe(true));
    expect(bodyOf('PATCH', '/5')).toEqual({ status: 'in_progress' });
    const links = screen.getAllByRole('link', { name: /Open the document/ });
    expect(links.map((l) => l.getAttribute('href'))).toEqual(['/api/records/files/3/download']);
  });

  it('never shows an editable policy it could not read', async () => {
    let ok = false;
    routes.push(['GET', '/api/pdf/settings', () => (ok ? jsonResponse({ publish_policy: 'strict', remediation_sla_days: 7 }) : jsonResponse({ detail: 'Settings unavailable' }, 500))]);
    render(<PdfAccessibilityPage canManageSettings />);
    fireEvent.click(await screen.findByRole('tab', { name: /Policy/ }));
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Settings unavailable');
    expect(screen.queryByRole('button', { name: 'Save Policy Settings' })).toBeNull();
    ok = true;
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByLabelText('Publishing guardrail for PDFs and Office files')).toHaveValue('strict');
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
    render(<PdfAccessibilityPage canManageSettings />);
    expect(await screen.findByText(/phone number and email/)).toBeInTheDocument();
    expect(screen.queryByText(/^Compliant/)).toBeNull();
    expect(screen.queryByRole('button', { name: 'Web version: Doc 2' })).toBeNull();
    expect(screen.getByRole('button', { name: 'Mark reviewed: Doc 2' })).toBeInTheDocument();
  });

  it('blocks approval until each unconverted item is handled, and retires the PDF by default', async () => {
    routes.push(['GET', '/api/pdf/companions/record/1', () => jsonResponse({ ...COMPANION, gaps: [{ id: 'images-1', message: 'Page 1: an image was not converted.' }] })]);
    routes.push(['POST', '/approve', () => jsonResponse({ ...COMPANION, status: 'approved' })]);
    render(<PdfAccessibilityPage canManageSettings />);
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

describe('private files', () => {
  it('lists what is wrong with a file that is only checked, and offers no change to it', async () => {
    const file = { ...doc(1), source_type: 'permit_document', module: 'Permits', check_only: true };
    routes = [['GET', '/api/pdf/audit?', () => jsonResponse({ summary: summary(), items: [file] })]];
    render(<PdfAccessibilityPage canManageSettings />);
    expect(await screen.findByText('Checked only. Open it from its own screen.')).toBeInTheDocument();
    for (const name of [/Web version: Doc 1/, /Fix metadata/, /Mark reviewed/]) expect(screen.queryByRole('button', { name })).toBeNull();
    expect(screen.queryByRole('checkbox', { name: 'Select Doc 1' })).toBeNull();
    expect(screen.queryByRole('combobox', { name: /Triage status for Doc 1/ })).toBeNull();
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

    render(<PdfAccessibilityPage canManageSettings />);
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

describe('PDF accessibility tabs by permission', () => {
  it.each([
    [{ canManageSettings: true }, ['Stored Files', 'Check a File', 'Accessibility Requests', 'Policy & SLA']],
    [{ canAnswerRequests: true }, ['Accessibility Requests', 'Check a File']],
    [{}, ['Check a File']],
  ])('%o', async (props, names) => {
    window.history.replaceState(null, '', '/app/pdf-accessibility');
    render(<PdfAccessibilityPage {...props} />);
    await waitFor(() => expect(screen.getAllByRole('tab').map((tab) => tab.textContent)).toEqual(names));
  });
});

/* Answers by "METHOD address". A test may change them after the page has opened. */
describe('PDF accessibility staff actions', () => {
  let answers;
  const AUDIT = '/api/pdf/audit?module=all&status=all&triage=all';
  const row = (over) => ({
    ...doc(1), is_pdf: true, triage_status: 'active', exempt_reason: '', companion_status: null, is_finalized: false, human_review: null, has_original: false, ...over,
  });
  const audit = (items, extra) => ({ summary: { ...summary(), open_requests: 0, ...extra }, items, warnings: [] });
  const refuse = (detail, status = 400) => () => jsonResponse({ detail }, status);
  const requests = (method, url) => calls.filter((c) => c.method === method && c.url === url);
  const sent = (method, url) => JSON.parse(requests(method, url).at(-1).body);
  const changes = () => calls.filter((c) => c.method !== 'GET');
  const press = (name) => fireEvent.click(screen.getByRole('button', { name }));
  const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  const settle = () => act(async () => { await new Promise((resolve) => { setTimeout(resolve, 5); }); });

  async function openPage(more = {}, address = '/app/pdf-accessibility') {
    window.history.replaceState(null, '', address);
    answers = { [`GET ${AUDIT}`]: audit([row()]), ...more };
    globalThis.fetch.mockImplementation(async (url, opts = {}) => {
      const call = { url: String(url), method: (opts.method || 'GET').toUpperCase(), body: opts.body, headers: opts.headers };
      calls.push(call);
      const answer = answers[`${call.method} ${call.url}`];
      if (answer === undefined) return jsonResponse({ detail: 'Not found' }, 404);
      return typeof answer === 'function' ? answer(call) : jsonResponse(answer);
    });
    render(<PdfAccessibilityPage canManageSettings />);
    await settle();
  }

  beforeEach(() => {
    window.confirm = vi.fn(() => true);
    URL.createObjectURL = vi.fn(() => 'blob:made-here');
    URL.revokeObjectURL = vi.fn();
  });
  afterEach(() => {
    delete URL.createObjectURL;
    delete URL.revokeObjectURL;
  });

  describe('the list of stored files', () => {
    it('shows the totals, problems and state of each file', async () => {
      await openPage({
        [`GET ${AUDIT}`]: audit([
          row({ checks: [{ id: 'a', label: 'Document Title', status: 'fail', detail: 'No title is set' }, { id: 'c', label: 'Bookmarks', status: 'warn', detail: 'None' }, { id: 'b', label: 'Language', status: 'pass' }], companion_status: 'stale', has_original: true, human_review: { reviewed_by: 'sam', note: 'Read aloud' } }),
          row({ ...doc(2), triage_status: 'archived_exempt', exempt_reason: 'Kept for history', is_finalized: true }),
        ], { total: 2, average_score: 45, needs_review: 3, needs_attention: 4, non_compliant: 5, open_requests: 6 }),
      });
      const total = (label) => screen.getByText(label, { selector: '.muted' }).nextElementSibling;
      expect(total('Files checked')).toHaveTextContent('2');
      expect(total('Average automatic score')).toHaveTextContent('45%');
      expect(total('Needs human review')).toHaveTextContent('3');
      expect(total('Needs Attention')).toHaveTextContent('4');
      expect(total('Non-Compliant')).toHaveTextContent('5');
      expect(screen.getByRole('tab', { name: 'Accessibility Requests (6)' })).toBeInTheDocument();
      const [, first, second] = screen.getAllByRole('row');
      expect(first).toHaveTextContent('Web version: out of date');
      expect(first).toHaveTextContent('Reviewed by sam: Read aloud');
      expect(first).toHaveTextContent('Fail: Document Title. No title is set');
      expect(first).toHaveTextContent('Warning: Bookmarks. None');
      expect(within(first).queryByText(/Language/)).not.toBeInTheDocument();
      expect(within(first).getByRole('link', { name: /^Original file/ })).toHaveAttribute('href', '/api/pdf/audit/record/1/original');
      expect(second).toHaveTextContent('Exempt');
      expect(second).toHaveTextContent('Kept for history');
      const fix = within(second).getByRole('button', { name: 'Finalized (locked): Doc 2' });
      expect(fix).toHaveAttribute('aria-disabled', 'true');
      fireEvent.click(fix);
      await settle();
      expect(changes()).toEqual([]);
    });

    it('asks the server for the chosen filters', async () => {
      const filtered = '/api/pdf/audit?module=Records&status=non_compliant&triage=stale_companion';
      await openPage({ [`GET ${filtered}`]: audit([], { total: 0, total_available: 0 }) });
      type('Filter by module', 'Records');
      type('Filter by compliance status', 'non_compliant');
      type('Filter by triage status', 'stale_companion');
      expect(await screen.findByText('No stored PDFs match the current filter.')).toBeInTheDocument();
      expect(requests('GET', filtered)).toHaveLength(1);
    });

    it('says when the check failed, and can run it again', async () => {
      await openPage({ [`GET ${AUDIT}`]: refuse('The files could not be read.', 500) });
      expect(screen.getByRole('alert')).toHaveTextContent('The files could not be read');
      expect(screen.queryByText(/No stored PDFs/)).not.toBeInTheDocument();
      answers[`GET ${AUDIT}`] = audit([row()]);
      press('Rescan PDFs');
      expect(await screen.findByText('Doc 1')).toBeInTheDocument();
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    });

    it('shows no score when nothing was checked', async () => {
      await openPage({ [`GET ${AUDIT}`]: audit([], { total: 0, total_available: 0, average_score: null }) });
      expect(screen.getByText('Average automatic score', { selector: '.muted' }).nextElementSibling).toHaveTextContent('—');
    });

    it('records a review with a note, and can take it back', async () => {
      const REVIEW = '/api/pdf/reviews/record/1';
      await openPage({ [`POST ${REVIEW}`]: refuse([{ loc: ['body', 'note'], msg: 'Say what you checked and how.' }]) });
      press('Mark reviewed: Doc 1');
      press('Record Review');
      expect(await screen.findByRole('alert')).toHaveTextContent('Say what you checked and how.');
      expect(screen.getByLabelText(/^What you checked and how/)).toHaveAttribute('aria-invalid', 'true');
      answers[`POST ${REVIEW}`] = () => {
        answers[`GET ${AUDIT}`] = audit([row({ human_review: { reviewed_by: 'sam', note: 'Read aloud' } })]);
        return jsonResponse({ reviewed_by: 'sam' });
      };
      type(/^What you checked and how/, ' Read aloud ');
      press('Record Review');
      expect(await screen.findByText('Reviewed by sam: Read aloud')).toBeInTheDocument();
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
      expect(sent('POST', REVIEW)).toEqual({ note: 'Read aloud' });
      answers[`DELETE ${REVIEW}`] = () => {
        answers[`GET ${AUDIT}`] = audit([row()]);
        return jsonResponse({ deleted: true });
      };
      press('Undo review: Doc 1');
      expect(await screen.findByRole('button', { name: 'Mark reviewed: Doc 1' })).toBeInTheDocument();
    });

    it('does not offer a review of a file that fails a check', async () => {
      await openPage({ [`GET ${AUDIT}`]: audit([row({ checks: [{ id: 'a', label: 'Tags', status: 'fail', detail: 'None' }] })]) });
      const review = screen.getByRole('button', { name: 'Mark reviewed: Doc 1' });
      expect(review).toHaveAttribute('aria-disabled', 'true');
      fireEvent.click(review);
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });

    it('keeps on screen what a fix changed and what is still wrong, or says why it failed', async () => {
      const FIX = 'POST /api/pdf/audit/remediate';
      await openPage({ [FIX]: refuse('This PDF was replaced while it was being fixed.', 409) });
      const fix = async () => { press('Fix metadata and OCR: Doc 1'); await settle(); };
      await fix();
      expect(mockToast).toHaveBeenCalledWith('This PDF was replaced while it was being fixed.', 'error');
      expect(window.confirm).not.toHaveBeenCalled();
      answers[FIX] = { changed: true, actions_taken: ['Set the title'], remaining_problems: ['Tagged PDF: No tags'], exemption_revoked: true, web_version_withdrawn: false };
      await fix();
      for (const text of ['Set the title', 'Tagged PDF: No tags', /exemption was removed/, /original file was kept/]) expect(screen.getByText(text)).toBeInTheDocument();
      expect(screen.queryByText(/web version is offline/)).not.toBeInTheDocument();
      press('Dismiss');
      expect(screen.queryByText('Set the title')).not.toBeInTheDocument();
      answers[FIX] = { changed: false, actions_taken: [], remaining_problems: [] };
      await fix();
      expect(screen.getByRole('heading', { name: 'Nothing was changed: Doc 1' })).toBeInTheDocument();
      expect(screen.getByText(/A person must still review/)).toBeInTheDocument();
    });

  });

  describe('sorting active and archived files', () => {
    const TRIAGE = 'PUT /api/pdf/triage/record/1';
    const choice = () => screen.getByLabelText('Triage status for Doc 1');
    const choose = (value) => type('Triage status for Doc 1', value);
    const save = () => press('Save triage status for Doc 1');

    it('saves a choice only with its button, and shows what is saved when it was refused', async () => {
      await openPage({ [TRIAGE]: refuse("Permission 'records.manage' is required", 403) });
      choose('archive_candidate');
      await settle();
      expect(changes()).toEqual([]);
      save();
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith("Permission 'records.manage' is required", 'error'));
      await waitFor(() => expect(choice()).toHaveValue('active'));
      expect(screen.queryByRole('button', { name: /^Save triage status/ })).not.toBeInTheDocument();
      choose('archive_candidate');
      answers[TRIAGE] = () => {
        answers[`GET ${AUDIT}`] = audit([row({ triage_status: 'archive_candidate' })]);
        return jsonResponse({});
      };
      save();
      await waitFor(() => expect(screen.queryByRole('button', { name: /^Save triage status/ })).not.toBeInTheDocument());
      expect(choice()).toHaveValue('archive_candidate');
      expect(sent('PUT', '/api/pdf/triage/record/1')).toEqual({ triage_status: 'archive_candidate', exempt_reason: '' });
    });

    it('asks before it discards an exemption', async () => {
      await openPage({ [`GET ${AUDIT}`]: audit([row({ triage_status: 'archived_exempt', exempt_reason: 'Kept for history' })]), [TRIAGE]: {} });
      window.confirm.mockReturnValueOnce(false);
      choose('active');
      save();
      await settle();
      expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('and its reason will be removed'));
      expect(changes()).toEqual([]);
      expect(choice()).toHaveValue('archived_exempt');
      choose('active');
      save();
      await settle();
      expect(sent('PUT', '/api/pdf/triage/record/1').triage_status).toBe('active');
    });

    it('sends the exemption, and marks what the server refused', async () => {
      await openPage({
        [`GET ${AUDIT}`]: { ...audit([row()]), compliance_date: '2027-04-26' },
        [TRIAGE]: refuse([{ loc: ['body', 'not_used_and_not_instructions'], msg: 'Confirm every condition. If one is not true, the document is not exempt.' }]),
      });
      choose('archived_exempt');
      save();
      expect(screen.getByText(/before the compliance date, 26 Apr 2027/)).toBeInTheDocument();
      type(/^Date of the document \(for a scan/, '2015-06-01');
      type(/^Reason or attorney note/, ' Kept for history ');
      type('Which exemption applies', 'preexisting_document');
      fireEvent.click(screen.getByLabelText(/^It was posted on the site/));
      press('Save Exempt Status');
      expect(await screen.findByRole('alert')).toHaveTextContent('Confirm every condition');
      expect(screen.getByLabelText(/^Nobody currently uses it/)).toHaveAttribute('aria-invalid', 'true');
      expect(screen.getByLabelText(/^Reason or attorney note/)).toHaveValue(' Kept for history ');
      fireEvent.click(screen.getByLabelText(/^Nobody currently uses it/));
      answers[TRIAGE] = {};
      press('Save Exempt Status');
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
      expect(sent('PUT', '/api/pdf/triage/record/1')).toEqual({
        triage_status: 'archived_exempt', exempt_reason: 'Kept for history', exemption_type: 'preexisting_document', document_date: '2015-06-01',
        conditions: { posted_before_compliance_date: true, not_used_and_not_instructions: true },
      });
      await settle();
    });

    it('changes nothing when the exemption is cancelled', async () => {
      await openPage();
      choose('archived_exempt');
      save();
      press('Cancel');
      await settle();
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
      expect(changes()).toEqual([]);
      expect(choice()).toHaveValue('active');
      expect(screen.queryByRole('button', { name: /^Save triage status/ })).not.toBeInTheDocument();
    });

    it('forgets a choice nobody saved when several files are set together', async () => {
      await openPage({ [`GET ${AUDIT}`]: () => jsonResponse(audit([row()])), [TRIAGE]: {} });
      choose('archive_candidate');
      fireEvent.click(screen.getByLabelText('Select Doc 1'));
      press('Set to Active');
      expect(await screen.findByText('1 set to Active.')).toBeInTheDocument();
      await waitFor(() => expect(choice()).toHaveValue('active'));
    });

    it('sorts several files at once, but never exempt ones, and names those not changed', async () => {
      await openPage({
        [`GET ${AUDIT}`]: audit([row(), row(doc(2)), row({ ...doc(3), triage_status: 'archived_exempt' })]),
        [TRIAGE]: {}, 'PUT /api/pdf/triage/record/2': refuse('Try later', 500),
      });
      expect(screen.queryByLabelText('Select Doc 3')).not.toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'Set to Archive candidate' })).toHaveAttribute('aria-disabled', 'true');
      fireEvent.click(screen.getByLabelText('Select Doc 1'));
      fireEvent.click(screen.getByLabelText('Select Doc 2'));
      press('Set to Archive candidate');
      expect(await screen.findByText('1 set to Archive candidate. 1 not changed: Doc 2. Try later')).toBeInTheDocument();
      await settle();
      expect(changes()).toHaveLength(2);
      expect(screen.getByLabelText('Select Doc 1')).not.toBeChecked();
      expect(screen.getByLabelText('Select Doc 2')).toBeChecked();
    });
  });

  describe('the web version of a file', () => {
    const SAVED = '/api/pdf/companions/record/1';
    const saved = (over) => ({ ...COMPANION, source_sha256: 'abc', language: 'es', publication: 'alongside', gaps: [], ...over });
    const tick = () => { for (const name of [/Numbers, dates/, /Headings, lists/, /Meaningful images/]) fireEvent.click(screen.getByLabelText(name)); };
    const open = async () => {
      press('Web version: Doc 1');
      await screen.findByRole('dialog');
      await settle();
    };

    it('replaces a published version only after confirming', async () => {
      await openPage({ [`GET ${SAVED}`]: saved({ status: 'approved' }), [`PUT ${SAVED}`]: saved(), 'GET /api/pdf/audit/record/1/html': CONVERSION });
      await open();
      expect(screen.getByRole('link', { name: /^Public link/ })).toHaveAttribute('href', '/api/pdf/public/companions/record/1');
      expect(screen.queryByRole('button', { name: /Approve & Publish/ })).not.toBeInTheDocument();
      press('Convert the PDF Again');
      expect(await screen.findByText('Raw conversion text')).toBeInTheDocument();
      // The form has it a moment later. Saving before that is refused, as the page is still empty.
      await waitFor(() => expect(screen.getByLabelText('Web page content (HTML)')).toHaveValue(CONVERSION.html));
      window.confirm.mockReturnValueOnce(false);
      press('Replace Saved Version');
      await settle();
      expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('replaces the published web version'));
      expect(changes()).toEqual([]);
      press('Replace Saved Version');
      expect(await screen.findByText('Web version: draft, not published')).toBeInTheDocument();
      expect(requests('PUT', SAVED)).toHaveLength(1);
      await settle();
    });

    it('saves corrections made by hand, and keeps them when refused', async () => {
      await openPage({ [`GET ${SAVED}`]: saved(), [`PUT ${SAVED}`]: refuse('The PDF changed. Convert it again.', 409) });
      await open();
      press('Edit');
      type('Web page content (HTML)', '<p>Fee is $30.00</p>');
      press('Replace Saved Version');
      expect(await screen.findByRole('alert')).toHaveTextContent('The PDF changed. Convert it again.');
      expect(screen.getByLabelText('Web page content (HTML)')).toHaveValue('<p>Fee is $30.00</p>');
      expect(sent('PUT', SAVED)).toMatchObject({ html_content: '<p>Fee is $30.00</p>', source_sha256: 'abc', language: 'es', title: 'Doc 1', source_page_count: 2 });
      press('Back to Saved Version');
      expect((await screen.findByTitle('Saved web version')).getAttribute('srcdoc')).toContain('Corrected by hand');
    });

    it('refuses a page without text, and keeps the editor open', async () => {
      await openPage({ [`GET ${SAVED}`]: saved() });
      await open();
      press('Edit');
      type('Web page content (HTML)', '');
      press('Replace Saved Version');
      await waitFor(() => expect(screen.getByLabelText('Web page content (HTML)')).toHaveAttribute('aria-invalid', 'true'));
      expect(changes()).toEqual([]);
    });

    it('keeps the checks and the way it is published while the text is looked at', async () => {
      await openPage({ [`GET ${SAVED}`]: saved(), [`PUT ${SAVED}`]: saved() });
      await open();
      tick();
      fireEvent.click(screen.getByLabelText('Keep both public'));
      type(/^Technical or legal reason/, 'Signed original required');
      press('Edit');
      press('Back to Saved Version');
      expect(await screen.findByLabelText(/Numbers, dates/)).toBeChecked();
      press('Edit');
      press('Replace Saved Version');
      expect(await screen.findByLabelText(/Numbers, dates/)).not.toBeChecked();
      expect(screen.getByLabelText('Keep both public')).toBeChecked();
      expect(screen.getByLabelText(/^Technical or legal reason/)).toHaveValue('Signed original required');
    });

    it('asks before edits are lost, however the editor is left', async () => {
      await openPage({ [`GET ${SAVED}`]: saved() });
      await open();
      press('Edit');
      type('Web page content (HTML)', '<p>Fee is $30.00</p>');
      window.confirm.mockReturnValue(false);
      fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' });
      press('Close');
      press('Back to Saved Version');
      await settle();
      expect(window.confirm).toHaveBeenCalledTimes(3);
      expect(screen.getByLabelText('Web page content (HTML)')).toHaveValue('<p>Fee is $30.00</p>');
      window.confirm.mockReturnValue(true);
      press('Close');
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    });

    it('closes without asking when nothing was edited', async () => {
      await openPage({ [`GET ${SAVED}`]: saved() });
      await open();
      press('Edit');
      press('Close');
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
      expect(window.confirm).not.toHaveBeenCalled();
    });

    it('does not offer to approve a conversion nobody edited, and repeats its warnings', async () => {
      await openPage({ [`GET ${SAVED}`]: saved({ is_unedited_conversion: true, conversion_warnings: ['Page 2 was hard to read.'] }) });
      await open();
      expect(screen.getByText('Page 2 was hard to read.')).toBeInTheDocument();
      expect(screen.getByText(/Nobody has edited/)).toBeInTheDocument();
      expect(screen.queryByRole('button', { name: /Approve & Publish/ })).not.toBeInTheDocument();
    });

    it('asks about each unconverted item again after a new save', async () => {
      const gaps = [{ id: 'images-1', message: 'Page 1: an image was not converted.' }];
      await openPage({ [`GET ${SAVED}`]: saved({ gaps }), [`PUT ${SAVED}`]: saved({ gaps }) });
      await open();
      fireEvent.click(screen.getByLabelText(gaps[0].message));
      press('Edit');
      type('Web page content (HTML)', '<p>Fee is $30.00</p>');
      press('Replace Saved Version');
      expect(await screen.findByLabelText(gaps[0].message)).not.toBeChecked();
    });

    it('asks before the PDF is retired', async () => {
      await openPage({ [`GET ${SAVED}`]: saved(), [`POST ${SAVED}/approve`]: saved({ status: 'approved', publication: 'web_only' }) });
      await open();
      tick();
      window.confirm.mockReturnValueOnce(false);
      press(/Approve & Publish/);
      await settle();
      expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('retire the PDF of "Doc 1"?'));
      expect(changes()).toEqual([]);
      press(/Approve & Publish/);
      await waitFor(() => expect(requests('POST', `${SAVED}/approve`)).toHaveLength(1));
      await settle();
    });

    it('takes a web version offline after saying that the PDF is public again', async () => {
      await openPage({ [`GET ${SAVED}`]: saved({ status: 'approved', publication: 'web_only' }), [`POST ${SAVED}/unpublish`]: saved({ publication: 'web_only' }) });
      await open();
      press('Unpublish');
      expect(await screen.findByText('Web version: draft, not published')).toBeInTheDocument();
      expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('the PDF it replaced becomes public again'));
      await settle();
    });

    it('saves a version again for a PDF that was only fixed', async () => {
      await openPage({ [`GET ${SAVED}`]: saved({ status: 'stale', repaired_source_sha256: 'fixed' }), [`PUT ${SAVED}`]: saved() });
      await open();
      expect(screen.getByRole('alert')).toHaveTextContent('its content is the same');
      press('Edit');
      press('Replace Saved Version');
      await waitFor(() => expect(sent('PUT', SAVED).source_sha256).toBe('fixed'));
      await settle();
    });

    it('lists what did not convert, and asks for a language the PDF does not state', async () => {
      const gaps = [{ id: 'untagged-2', message: 'Page 2: some text is not in the tags and was left out.' }];
      await openPage({ 'GET /api/pdf/audit/record/1/html': { ...CONVERSION, language: '', gaps }, [`PUT ${SAVED}`]: saved({ gaps }) });
      await open();
      expect(screen.getByText(/was left out/)).toBeInTheDocument();
      press('Save as Draft');
      await waitFor(() => expect(screen.getByLabelText(/^Language of the document/)).toHaveAttribute('aria-invalid', 'true'));
      expect(changes()).toEqual([]);
      type(/^Language of the document/, 'so');
      press('Save as Draft');
      expect(await screen.findByLabelText(/was left out/)).not.toBeChecked();
      expect(sent('PUT', SAVED).language).toBe('so');
      await settle();
    });

    it('needs a reason to keep the PDF public, and shows why approval was refused', async () => {
      await openPage({ [`GET ${SAVED}`]: saved(), [`POST ${SAVED}/approve`]: refuse('2 tables in the web version have no header cells.') });
      await open();
      const approve = () => screen.getByRole('button', { name: /Approve & Publish/ });
      expect(approve()).toHaveAttribute('aria-disabled', 'true');
      tick();
      expect(approve()).not.toHaveAttribute('aria-disabled', 'true');
      fireEvent.click(screen.getByLabelText('Keep both public'));
      expect(approve()).toHaveAttribute('aria-disabled', 'true');
      type(/^Technical or legal reason/, ' Signed original required ');
      type('Optional reviewer note', 'Checked twice');
      fireEvent.click(approve());
      expect(await screen.findByRole('alert')).toHaveTextContent('have no header cells');
      expect(screen.getByLabelText(/^Technical or legal reason/)).toHaveValue(' Signed original required ');
      expect(sent('POST', `${SAVED}/approve`)).toEqual({
        numbers_dates_checked: true, headings_tables_order_checked: true, alt_text_checked: true, visual_keyboard_checked: false, review_note: 'Checked twice',
        publication: 'alongside', keep_pdf_reason: 'Signed original required', resolved_gaps: [],
      });
    });

    it('shows the newer version, unchecked, when someone else saved one during the review', async () => {
      await openPage({ [`GET ${SAVED}`]: saved(), [`POST ${SAVED}/approve`]: refuse('Someone saved a newer version while you were reviewing.', 409) });
      await open();
      tick();
      answers[`GET ${SAVED}`] = saved({ html_content: '<p>Newer text</p>', updated_at: 'v2' });
      press(/Approve & Publish/);
      await waitFor(() => expect(screen.getByTitle('Saved web version').getAttribute('srcdoc')).toContain('Newer text'));
      expect(screen.getByLabelText(/Numbers, dates/)).not.toBeChecked();
      await settle();
    });

    it('does not offer to retire a file that must stay public', async () => {
      const PACKET = '/api/pdf/companions/agenda_packet/1';
      await openPage({ [`GET ${AUDIT}`]: audit([row({ source_type: 'agenda_packet' })]), [`GET ${PACKET}`]: saved() });
      await open();
      expect(screen.queryByLabelText(/retire the PDF/)).not.toBeInTheDocument();
      expect(screen.getByLabelText('Keep both public')).toBeChecked();
    });

    it('lists the notes kept with a version, and no heading when there are none', async () => {
      const heading = { name: 'Notes kept with this web version' };
      const review_notes = ['Check the totals', 'Reviewer note: read aloud'];
      await openPage({ [`GET ${SAVED}`]: saved({ review_notes }) });
      await open();
      const notes = screen.getByRole('region', heading);
      expect(within(notes).getAllByRole('listitem').map((li) => li.textContent)).toEqual(review_notes);
      press('Edit');
      expect(screen.getByRole('region', heading)).toBeInTheDocument();
      press('Close');
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
      answers[`GET ${SAVED}`] = saved({ review_notes: [] });
      await open();
      expect(screen.queryByRole('heading', heading)).not.toBeInTheDocument();
    });

    it('shows the PDF beside the web version', async () => {
      await openPage({ [`GET ${SAVED}`]: saved(), 'GET /api/pdf/audit/record/1/file': refuse('Gone', 404) });
      await open();
      press('Show the PDF Beside It');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Gone', 'error'));
      answers['GET /api/pdf/audit/record/1/file'] = () => new Response('pdf');
      press('Show the PDF Beside It');
      expect(await screen.findByTitle('Original source PDF')).toHaveAttribute('src', 'blob:made-here');
    });
  });

  describe('checking a file from this computer', () => {
    const file = new File(['%PDF'], 'fees.pdf', { type: 'application/pdf' });
    const CHECK = 'POST /api/pdf/check';
    const pick = async () => {
      fireEvent.change(screen.getByLabelText(/^PDF File/), { target: { files: [file] } });
      await settle();
    };
    const openUpload = (more) => openPage(more, '/app/pdf-accessibility/upload');

    it('says at once what automatic checks found', async () => {
      await openUpload({ [CHECK]: { compliant: false, summary: 'Non-Compliant', is_tagged: false } });
      await pick();
      expect(screen.getByText(/This PDF is untagged/)).toBeInTheDocument();
      expect(requests('POST', '/api/pdf/check')[0].body.get('file').name).toBe('fees.pdf');
      answers[CHECK] = { compliant: true, summary: 'Needs human review', is_tagged: true };
      await pick();
      expect(screen.getByText(/a person must review it/)).toBeInTheDocument();
      expect(screen.queryByText(/This PDF is untagged/)).not.toBeInTheDocument();
    });

    it('says what is wrong with the file, and offers a tagged export only for a file without tags', async () => {
      const stamp = { id: 'text', status: 'warn', label: 'Text', detail: 'Page 1 is almost all picture.' };
      await openUpload({ [CHECK]: { compliant: false, summary: 'Non-Compliant', problems: ['It is locked with a password.'], checks: [] } });
      await pick();
      expect(screen.getByText('It is locked with a password.')).toBeInTheDocument();
      expect(screen.queryByText(/tagged export/)).not.toBeInTheDocument();
      answers[CHECK] = { compliant: true, summary: 'Needs Attention', is_tagged: true, problems: [], checks: [stamp] };
      await pick();
      expect(screen.getByText('Page 1 is almost all picture.')).toBeInTheDocument();
      expect(screen.queryByText(/found no problems/)).not.toBeInTheDocument();
    });

    it('says at once why a file could not be checked, until another is chosen', async () => {
      await openUpload({ [CHECK]: refuse('PDF exceeds 50 MB limit', 413) });
      await pick();
      expect(screen.getByRole('alert')).toHaveTextContent('PDF exceeds 50 MB limit');
      answers[CHECK] = { compliant: true, summary: 'Needs human review', is_tagged: true };
      await pick();
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
      expect(screen.getByText(/found no problems/)).toBeInTheDocument();
    });

    it('keeps the file and what was found while another tab is shown', async () => {
      await openUpload({ [CHECK]: { compliant: false, summary: 'Non-Compliant', is_tagged: false } });
      press('Fix Metadata / OCR Only');
      expect(await screen.findByRole('alert')).toHaveTextContent('Select a PDF file first.');
      expect(hasUnsavedChanges()).toBe(false);
      await pick();
      type(/^Document Title/, 'Fee list');
      expect(hasUnsavedChanges()).toBe(true);
      expect(hasUnsavedChanges('/app/pdf-accessibility')).toBe(false);
      fireEvent.click(screen.getByRole('tab', { name: 'Stored Files' }));
      expect(screen.queryByRole('heading', { name: 'Check a File' })).toBeNull();
      fireEvent.click(screen.getByRole('tab', { name: 'Check a File' }));
      expect(screen.getByLabelText(/^Document Title/)).toHaveValue('Fee list');
      expect(screen.getByText(/This PDF is untagged/)).toBeInTheDocument();
    });

    it('does not offer an updated file when nothing was changed', async () => {
      await openUpload({ 'POST /api/pdf/remediate': { changed: false, is_tagged: true, remaining_problems: [], actions_taken: [], before: { summary: 'Needs human review' }, after: { summary: 'Needs human review', checks: [] } } });
      await pick();
      press('Fix Metadata / OCR Only');
      expect(await screen.findByText(/Nothing in this file was changed, so/)).toBeInTheDocument();
      expect(screen.queryByRole('button', { name: 'Download Updated PDF' })).not.toBeInTheDocument();
      expect(mockToast).toHaveBeenCalledWith('Nothing in this file was changed. It still needs human review.', 'ok');
    });

    it('converts it to a web page, or shows why not', async () => {
      const CONVERT = '/api/pdf/accessible-html';
      await openUpload({ [`POST ${CONVERT}`]: refuse('PDF exceeds 50 MB limit', 413) });
      await pick();
      type(/^Document Title/, ' Fee list ');
      const form = screen.getByLabelText(/^PDF File/).closest('form');
      fireEvent.submit(form);
      expect(await screen.findByRole('alert')).toHaveTextContent('PDF exceeds 50 MB limit');
      expect(screen.getByLabelText(/^Document Title/)).toHaveValue(' Fee list ');
      expect(requests('POST', CONVERT)[0].body.get('title')).toBe('Fee list');
      answers[`POST ${CONVERT}`] = CONVERSION;
      fireEvent.submit(form);
      expect(await screen.findByText('Raw conversion text')).toBeInTheDocument();
      expect(screen.queryByText('PDF exceeds 50 MB limit')).not.toBeInTheDocument();
      expect(screen.queryByRole('button', { name: 'Save as Draft' })).not.toBeInTheDocument();
      press('Single View');
      expect(screen.queryByTitle('Original source PDF')).not.toBeInTheDocument();
    });

    it('fixes the title, language and text, and gives the file back', async () => {
      const FIX = '/api/pdf/remediate';
      const downloads = [];
      vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function click() { downloads.push([this.download, this.getAttribute('href')]); });
      await openUpload({ [`POST ${FIX}`]: refuse('Too many concurrent PDF remediation jobs. Please retry shortly.', 429) });
      press('Fix Metadata / OCR Only');
      expect(await screen.findByRole('alert')).toHaveTextContent('Select a PDF file first.');
      expect(screen.getByLabelText(/^PDF File/)).toHaveAttribute('aria-invalid', 'true');
      expect(changes()).toEqual([]);
      await pick();
      type(/^Document Title/, 'Fee list');
      type(/^Language/, 'es');
      fireEvent.click(screen.getByLabelText(/^Run OCR/));
      press('Fix Metadata / OCR Only');
      await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Too many concurrent PDF remediation jobs'));
      answers[`POST ${FIX}`] = {
        filename: 'fees_updated.pdf', changed: true, is_tagged: false, remediation_scope: 'metadata_ocr_only', remaining_problems: ['Not tagged'], actions_taken: ['Set the title'], pdf_base64: btoa('%PDF new'),
        before: { summary: 'Non-Compliant' }, after: { summary: 'Needs Attention', checks: [{ id: 'tags', label: 'Tags', status: 'fail', detail: 'No structure' }] },
      };
      press('Fix Metadata / OCR Only');
      expect(await screen.findByText('Set the title')).toBeInTheDocument();
      expect(screen.getByText('Document is still untagged.')).toBeInTheDocument();
      expect(screen.getByText(/No structure/)).toBeInTheDocument();
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
      const { body } = requests('POST', FIX).at(-1);
      expect(['title', 'language', 'run_ocr'].map((k) => body.get(k))).toEqual(['Fee list', 'es', 'false']);
      press('Download Updated PDF');
      expect(downloads).toEqual([['fees_updated.pdf', 'blob:made-here']]);
      expect(await URL.createObjectURL.mock.lastCall[0].text()).toBe('%PDF new');
    });
  });

  describe('requests from residents', () => {
    const LIST = '/api/pdf/remediation-requests';
    const ask = (over) => ({ id: 5, document_title: 'Budget', document_url: '', requester_name: 'Pat Reed', requester_email: 'pat@home.example', requester_phone: '', notes: 'Large print please', status: 'open', resolution_note: '', sla_target_days: 5, due_at: '2026-04-10T04:59:00+00:00', due_date: '2026-04-09', ...over });
    const openRequests = (more) => openPage(more, '/app/pdf-accessibility/requests');

    it('shows who asked, when it is due and whether a reply is possible', async () => {
      await openRequests({ [`GET ${LIST}`]: { items: [ask(), ask({ id: 6, requester_name: '', requester_email: '', status: 'fulfilled' })] } });
      expect(screen.getByText(/^Pat Reed/)).toHaveTextContent('Pat Reed (pat@home.example) · Answer within 5 business days · Due 9 Apr 2026');
      expect(screen.getByText(/^Anonymous/)).toHaveTextContent('No way to reply');
      expect(screen.getAllByText('Large print please')).toHaveLength(2);
      // Request 6 is done, so only request 5 offers actions, and each button says which request it is.
      expect(screen.getAllByRole('button', { name: /^(Start|Mark Fulfilled|Decline) request/ }).map((b) => b.textContent))
        .toEqual(['Start request 5', 'Mark Fulfilled request 5', 'Decline request 5']);
    });

    it('leaves the stored files unchecked until their tab is opened, then checks them once', async () => {
      await openRequests({ [`GET ${LIST}`]: { items: [ask()] }, [`PATCH ${LIST}/5`]: { result_emailed: false } });
      press('Start request 5');
      expect(await screen.findByText(/^Request #5 is now/)).toBeInTheDocument();
      await settle();
      expect(requests('GET', AUDIT)).toHaveLength(0);
      fireEvent.click(screen.getByRole('tab', { name: 'Stored Files' }));
      expect(await screen.findByRole('region', { name: 'PDF accessibility audit results' })).toBeInTheDocument();
      fireEvent.click(screen.getByRole('tab', { name: /^Accessibility Requests/ }));
      fireEvent.click(screen.getByRole('tab', { name: 'Stored Files' }));
      await settle();
      expect(requests('GET', AUDIT)).toHaveLength(1);
    });

    it('sends the answer with the note, and keeps the note when refused', async () => {
      await openRequests({ [`GET ${LIST}`]: { items: [ask()] }, [`PATCH ${LIST}/5`]: refuse('Try later', 500) });
      type('Resolution note for request 5', 'Mailed a copy');
      press('Mark Fulfilled request 5');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Try later', 'error'));
      expect(screen.getByLabelText('Resolution note for request 5')).toHaveValue('Mailed a copy');
      expect(sent('PATCH', `${LIST}/5`)).toEqual({ status: 'fulfilled', resolution_note: 'Mailed a copy' });
      answers[`PATCH ${LIST}/5`] = () => {
        answers[`GET ${LIST}`] = { items: [ask({ status: 'declined', resolution_note: 'Mailed a copy (edited by Lee)' })] };
        return jsonResponse({ result_emailed: true });
      };
      window.confirm.mockReturnValueOnce(false);
      press('Decline request 5');
      await settle();
      expect(window.confirm).toHaveBeenLastCalledWith(expect.stringMatching(/"Budget".*goes to pat@home.example now/));
      expect(requests('PATCH', `${LIST}/5`)).toHaveLength(1);
      press('Decline request 5');
      expect(await screen.findByText('Declined')).toBeInTheDocument();
      expect(screen.getByText('Request #5 is now: Declined. An email was sent to pat@home.example.')).toBeInTheDocument();
      expect(screen.getByLabelText('Resolution note for request 5')).toHaveValue('Mailed a copy (edited by Lee)');
      expect(sent('PATCH', `${LIST}/5`)).toEqual({ status: 'declined', resolution_note: 'Mailed a copy' });
      await waitFor(() => expect(screen.getByRole('heading', { name: 'Requests for Accessible Versions' })).toHaveFocus());
      await settle();
    });

    it('says what the note was when the person began to type, also after the list was loaded again', async () => {
      const both = (note) => ({ items: [ask({ resolution_note: note }), ask({ id: 6 })] });
      await openRequests({ [`GET ${LIST}`]: both('Called back'), [`PATCH ${LIST}/5`]: { result_emailed: false }, [`PATCH ${LIST}/6`]: { result_emailed: false } });
      type('Resolution note for request 5', 'My note');
      answers[`GET ${LIST}`] = both('Their note');
      press('Start request 6');
      expect(await screen.findByText(/^Request #6 is now/)).toBeInTheDocument();
      await settle();
      type('Resolution note for request 5', 'My longer note');
      press('Start request 5');
      expect(await screen.findByText(/^Request #5 is now/)).toBeInTheDocument();
      const marks = (id) => requests('PATCH', `${LIST}/${id}`).map(({ headers }) => new Headers(headers).get('X-Opened'));
      expect(marks(5)).toEqual([openedHeader({ resolution_note: 'Called back' })['X-Opened']]);
      expect(marks(6)).toEqual([null]);
      await settle();
    });

    it.each([
      ['/api/pdf/public/companions/record/3?format=html', 'The email links to the published web version.'],
      ['', 'No web version of this document is published, so the email has no link.'],
    ])('says before marking fulfilled whether the email has a link (%s)', async (url, said) => {
      await openRequests({ [`GET ${LIST}`]: { items: [ask({ web_version_url: url })] } });
      window.confirm.mockReturnValueOnce(false);
      press('Mark Fulfilled request 5');
      await settle();
      expect(window.confirm).toHaveBeenLastCalledWith(expect.stringContaining(said));
    });

    it('says beforehand and afterwards when nobody is emailed', async () => {
      await openRequests({ [`GET ${LIST}`]: { items: [ask({ requester_email: '', requester_phone: '555-0100' })] }, [`PATCH ${LIST}/5`]: { result_emailed: false } });
      press('Mark Fulfilled request 5');
      expect(await screen.findByText('Request #5 is now: Fulfilled. No email was sent.')).toBeInTheDocument();
      expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('No email will be sent, because the person gave no email address. Call 555-0100.'));
      await settle();
    });

    it('offers agenda staff only what they may use', async () => {
      window.history.replaceState(null, '', '/app/pdf-accessibility');
      routes.push(['GET', LIST, () => jsonResponse({ items: [ask({ status: 'in_progress' })] })]);
      render(<PdfAccessibilityPage canAnswerRequests />);
      expect(await screen.findByText('In Progress')).toBeInTheDocument();
      expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['Accessibility Requests', 'Check a File']);
      expect(screen.getByRole('tabpanel')).toHaveAccessibleName('Accessibility Requests');
      expect(calls.some((c) => c.url.includes('/audit') || c.url.includes('/settings'))).toBe(false);
    });

    it('does not say there are none when they could not be loaded', async () => {
      await openRequests({ [`GET ${LIST}`]: refuse('Database busy', 500) });
      expect(screen.getByRole('alert')).toHaveTextContent('Database busy');
      expect(screen.queryByText('No requests for accessible versions yet.')).not.toBeInTheDocument();
      answers[`GET ${LIST}`] = { items: [] };
      press('Try Again');
      expect(await screen.findByText('No requests for accessible versions yet.')).toBeInTheDocument();
    });
  });

  describe('policy', () => {
    const SETTINGS = '/api/pdf/settings';
    const STATEMENT = 'POST /api/pages/accessibility-statement/use-current-template';
    const stored = {
      publish_policy: 'strict', remediation_sla_days: 5, compliance_date: '2028-04-26', contact_name: 'Pat Reed', contact_title: 'Clerk', contact_phone: '', contact_email: '', remediation_target: '',
      warnings: ['Add the accessibility contact.'],
    };
    const openSettings = (more) => openPage({ [`GET ${SETTINGS}`]: stored, ...more }, '/app/pdf-accessibility/settings');

    it('saves the policy and contact, and keeps them typed when refused', async () => {
      await openSettings({ [`PUT ${SETTINGS}`]: refuse('compliance_date must be a date (YYYY-MM-DD)') });
      expect(screen.getByText('Add the accessibility contact.')).toBeInTheDocument();
      type('Publishing guardrail for PDFs and Office files', 'advisory');
      type(/^Remediation request turnaround/, '10');
      type('Accessibility contact name', 'Sam Fox');
      type('Contact job title', 'Deputy clerk');
      type('Contact phone', '555-0100');
      type('Contact email', 'access@oakridge.example');
      type(/^When older documents/, 'End of 2027');
      expect(screen.getByLabelText('Compliance date')).toHaveAccessibleDescription(
        /^26 Apr 2028 is used unless you change it\. .* Larger ones have 26 Apr 2027/,
      );
      expect(screen.getByLabelText('Contact email')).toHaveAccessibleDescription(/email about each new request/);
      type(/^Compliance date/, '2027-04-26');
      press('Save Policy Settings');
      expect(await screen.findByRole('alert')).toHaveTextContent('must be a date');
      expect(screen.getByLabelText('Accessibility contact name')).toHaveValue('Sam Fox');
      expect(sent('PUT', SETTINGS)).toEqual({
        publish_policy: 'advisory', remediation_sla_days: 10, compliance_date: '2027-04-26', contact_name: 'Sam Fox', contact_title: 'Deputy clerk',
        contact_phone: '555-0100', contact_email: 'access@oakridge.example', remediation_target: 'End of 2027',
      });
      expect(new Headers(requests('PUT', SETTINGS)[0].headers).get('X-Opened')).toBe(openedHeader(stored)['X-Opened']);
      answers[`PUT ${SETTINGS}`] = { ...stored, warnings: [] };
      press('Save Policy Settings');
      await waitFor(() => expect(screen.queryByText('Add the accessibility contact.')).not.toBeInTheDocument());
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    });

    it('replaces the accessibility statement only after confirming', async () => {
      await openSettings({ [STATEMENT]: refuse('There is no accessibility statement page yet', 404) });
      window.confirm.mockReturnValueOnce(false);
      press('Use the current accessibility statement template');
      await settle();
      expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('including any edits your staff made'));
      expect(changes()).toEqual([]);
      press('Use the current accessibility statement template');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith('There is no accessibility statement page yet', 'error'));
      answers[STATEMENT] = { updated: true, id: 3 };
      answers[`GET ${SETTINGS}`] = { ...stored, warnings: [] };
      type('Accessibility contact name', 'Sam Fox');
      press('Use the current accessibility statement template');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Accessibility statement replaced with the current template', 'ok'));
      await waitFor(() => expect(screen.queryByText('Add the accessibility contact.')).not.toBeInTheDocument());
      expect(screen.getByLabelText('Accessibility contact name')).toHaveValue('Sam Fox');
    });
  });
});
