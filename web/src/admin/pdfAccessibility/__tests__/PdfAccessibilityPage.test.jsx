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
      const call = { url: String(url), method: (opts.method || 'GET').toUpperCase(), body: opts.body };
      calls.push(call);
      const answer = answers[`${call.method} ${call.url}`];
      if (answer === undefined) return jsonResponse({ detail: 'Not found' }, 404);
      return typeof answer === 'function' ? answer(call) : jsonResponse(answer);
    });
    render(<PdfAccessibilityPage />);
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
          row({ checks: [{ id: 'a', label: 'Document Title', status: 'fail' }, { id: 'b', label: 'Language', status: 'pass' }], companion_status: 'stale', has_original: true, human_review: { reviewed_by: 'sam' } }),
          row({ ...doc(2), triage_status: 'archived_exempt', exempt_reason: 'Kept for history', is_finalized: true }),
        ], { total: 2, average_score: 45, needs_review: 3, needs_attention: 4, non_compliant: 5, open_requests: 6 }),
      });
      const total = (label) => screen.getByText(label, { selector: '.muted' }).nextElementSibling;
      expect(total('PDFs Scanned')).toHaveTextContent('2');
      expect(total('Average automatic score')).toHaveTextContent('45%');
      expect(total('Needs human review')).toHaveTextContent('3');
      expect(total('Needs Attention')).toHaveTextContent('4');
      expect(total('Non-Compliant')).toHaveTextContent('5');
      expect(screen.getByRole('tab', { name: 'Accessibility Requests (6)' })).toBeInTheDocument();
      const [, first, second] = screen.getAllByRole('row');
      expect(first).toHaveTextContent('Companion: stale');
      expect(first).toHaveTextContent('Reviewed by sam');
      expect(within(first).getByText(/Document Title/)).toBeInTheDocument();
      expect(within(first).queryByText(/Language/)).not.toBeInTheDocument();
      expect(within(first).getByRole('link', { name: /^Original file/ })).toHaveAttribute('href', '/api/pdf/audit/record/1/original');
      expect(second).toHaveTextContent('Exempt, not accessible');
      expect(second).toHaveTextContent('Kept for history');
      const fix = within(second).getByRole('button', { name: 'Finalized (Immutable): Doc 2' });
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
      await openPage({ [`GET ${AUDIT}`]: refuse('PDF compliance checker is busy. Please retry shortly.', 503) });
      expect(screen.getByRole('alert')).toHaveTextContent('PDF compliance checker is busy');
      expect(screen.queryByText(/No stored PDFs/)).not.toBeInTheDocument();
      answers[`GET ${AUDIT}`] = audit([row()]);
      press('Rescan PDFs');
      expect(await screen.findByText('Doc 1')).toBeInTheDocument();
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    });

    it('records a review by the person signed in', async () => {
      await openPage({ 'POST /api/pdf/reviews/record/1': refuse('Stored file not found', 404) });
      press('Mark reviewed: Doc 1');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Stored file not found', 'error'));
      answers['POST /api/pdf/reviews/record/1'] = () => {
        answers[`GET ${AUDIT}`] = audit([row({ human_review: { reviewed_by: 'sam' } })]);
        return jsonResponse({ reviewed_by: 'sam' });
      };
      press('Mark reviewed: Doc 1');
      expect(await screen.findByText('Reviewed by sam')).toBeInTheDocument();
    });

    it('says how many problems are left after a fix, or why it failed', async () => {
      const FIX = 'POST /api/pdf/audit/remediate';
      await openPage({ [FIX]: refuse('This PDF was replaced while it was being fixed.', 409) });
      press('Fix metadata and OCR: Doc 1');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith('This PDF was replaced while it was being fixed.', 'error'));
      answers[FIX] = { remaining_problems: ['Not tagged', 'No headings'] };
      press('Fix metadata and OCR: Doc 1');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith(expect.stringContaining('2 problem(s) remain.'), 'info'));
      answers[FIX] = { remaining_problems: [] };
      await waitFor(() => expect(screen.getByRole('button', { name: 'Fix metadata and OCR: Doc 1' })).not.toHaveAttribute('aria-disabled', 'true'));
      press('Fix metadata and OCR: Doc 1');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith(expect.stringContaining('It still needs human review.'), 'info'));
      await settle();
    });
  });

  describe('sorting active and archived files', () => {
    const TRIAGE = 'PUT /api/pdf/triage/record/1';
    const choose = (value) => type('Triage status for Doc 1 (saves when changed)', value);

    it('saves a plain choice at once and shows a refusal', async () => {
      await openPage({ [TRIAGE]: refuse("Permission 'records.manage' is required", 403) });
      choose('archive_candidate');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith("Permission 'records.manage' is required", 'error'));
      expect(screen.getByLabelText(/^Triage status for Doc 1/)).toHaveValue('active');
      answers[TRIAGE] = () => {
        answers[`GET ${AUDIT}`] = audit([row({ triage_status: 'archive_candidate' })]);
        return jsonResponse({});
      };
      choose('archive_candidate');
      await waitFor(() => expect(screen.getByLabelText(/^Triage status for Doc 1/)).toHaveValue('archive_candidate'));
      expect(sent('PUT', '/api/pdf/triage/record/1')).toEqual({ triage_status: 'archive_candidate', exempt_reason: '' });
    });

    it('needs a date, every condition and a reason before a file is exempt', async () => {
      await openPage({ [TRIAGE]: refuse('Only documents created before the compliance date can be exempt') });
      choose('archived_exempt');
      const save = () => screen.getByRole('button', { name: 'Save Exempt Status' });
      type(/^Date the document was created/, '2015-06-01');
      type(/^Justification/, 'Kept for history');
      fireEvent.click(screen.getByLabelText(/^It is kept only for reference/));
      expect(save()).toBeDisabled();
      fireEvent.click(screen.getByLabelText(/^It has not been changed/));
      expect(save()).toBeEnabled();
      type(/^Justification/, '  short  ');
      expect(save()).toBeDisabled();
      type(/^Justification/, 'Kept for history');
      type(/^Date the document was created/, '');
      expect(save()).toBeDisabled();
      type(/^Date the document was created/, '2015-06-01');
      // Another kind of exemption has its own conditions, none confirmed yet
      type('Which exemption applies', 'preexisting_document');
      expect(save()).toBeDisabled();
      for (const box of screen.getAllByRole('checkbox')) fireEvent.click(box);
      press('Save Exempt Status');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith(expect.stringContaining('before the compliance date'), 'error'));
      expect(screen.getByLabelText(/^Justification/)).toHaveValue('Kept for history');
      expect(sent('PUT', '/api/pdf/triage/record/1')).toEqual({
        triage_status: 'archived_exempt', exempt_reason: 'Kept for history', exemption_type: 'preexisting_document', document_date: '2015-06-01',
        conditions: { posted_before_compliance_date: true, not_in_current_use: true },
      });
      answers[TRIAGE] = {};
      press('Save Exempt Status');
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
      await settle();
    });

    it('changes nothing when the exemption is cancelled', async () => {
      await openPage();
      choose('archived_exempt');
      press('Cancel');
      await settle();
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
      expect(screen.getByLabelText(/^Triage status for Doc 1/)).toHaveValue('active');
      expect(changes()).toEqual([]);
    });
  });

  describe('the web version of a file', () => {
    const SAVED = '/api/pdf/companions/record/1';
    const saved = (over) => ({ ...COMPANION, source_sha256: 'abc', language: 'es', publication: 'alongside', gaps: [], ...over });
    const tick = () => { for (const name of [/Numbers, dates/, /Headings, lists/, /Meaningful images/]) fireEvent.click(screen.getByLabelText(name)); };
    const open = async () => {
      press('Accessible HTML: Doc 1');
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
      window.confirm.mockReturnValueOnce(false);
      press('Replace Saved Version');
      await settle();
      expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('replaces the published accessible version'));
      expect(changes()).toEqual([]);
      press('Replace Saved Version');
      expect(await screen.findByText('Companion: draft')).toBeInTheDocument();
      expect(requests('PUT', SAVED)).toHaveLength(1);
      await settle();
    });

    it('saves corrections made by hand, and keeps them when refused', async () => {
      await openPage({ [`GET ${SAVED}`]: saved(), [`PUT ${SAVED}`]: refuse('The PDF changed. Convert it again.', 409) });
      await open();
      press('Edit');
      type('Web page content (HTML)', '<p>Fee is $30.00</p>');
      press('Replace Saved Version');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith('The PDF changed. Convert it again.', 'error'));
      expect(screen.getByLabelText('Web page content (HTML)')).toHaveValue('<p>Fee is $30.00</p>');
      expect(sent('PUT', SAVED)).toMatchObject({ html_content: '<p>Fee is $30.00</p>', source_sha256: 'abc', language: 'es', title: 'Doc 1', source_page_count: 2 });
      press('Back to Saved Version');
      expect(screen.getByTitle('Saved accessible version').getAttribute('srcdoc')).toContain('Corrected by hand');
    });

    it('needs a reason to keep the PDF public, and shows why approval was refused', async () => {
      await openPage({ [`GET ${SAVED}`]: saved(), [`POST ${SAVED}/approve`]: refuse('1 table(s) in the web version have no header cells.') });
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
        expected_updated_at: 'v1', publication: 'alongside', keep_pdf_reason: 'Signed original required', resolved_gaps: [],
      });
    });

    it('shows the newer version, unchecked, when someone else saved one during the review', async () => {
      await openPage({ [`GET ${SAVED}`]: saved(), [`POST ${SAVED}/approve`]: refuse('Someone saved a newer version while you were reviewing.', 409) });
      await open();
      tick();
      answers[`GET ${SAVED}`] = saved({ html_content: '<p>Newer text</p>', updated_at: 'v2' });
      press(/Approve & Publish/);
      await waitFor(() => expect(screen.getByTitle('Saved accessible version').getAttribute('srcdoc')).toContain('Newer text'));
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

    it('shows the PDF beside the web version', async () => {
      await openPage({ [`GET ${SAVED}`]: saved(), 'GET /api/pdf/audit/record/1/file': refuse('Gone', 404) });
      await open();
      press('Show the PDF Beside It');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith('The source PDF could not be opened.', 'error'));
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
      expect(screen.getByText(/needs human review/)).toBeInTheDocument();
      expect(screen.queryByText(/This PDF is untagged/)).not.toBeInTheDocument();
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
      expect(screen.queryByRole('button', { name: 'Save Companion Draft' })).not.toBeInTheDocument();
      press('Single View');
      expect(screen.queryByTitle('Original source PDF')).not.toBeInTheDocument();
    });

    it('fixes the title, language and text, and gives the file back', async () => {
      const FIX = '/api/pdf/remediate';
      const downloads = [];
      vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function click() { downloads.push([this.download, this.getAttribute('href')]); });
      await openUpload({ [`POST ${FIX}`]: refuse('Too many concurrent PDF remediation jobs. Please retry shortly.', 429) });
      press('Fix Metadata / OCR Only');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Select a PDF file first', 'error'));
      expect(changes()).toEqual([]);
      await pick();
      type(/^Document Title/, 'Fee list');
      type(/^Language/, 'es');
      fireEvent.click(screen.getByLabelText(/^Run OCR/));
      press('Fix Metadata / OCR Only');
      expect(await screen.findByRole('alert')).toHaveTextContent('Too many concurrent PDF remediation jobs');
      answers[`POST ${FIX}`] = {
        filename: 'fees_updated.pdf', is_tagged: false, remediation_scope: 'metadata_ocr_only', remaining_problems: ['Not tagged'], actions_taken: ['Set the title'], pdf_base64: btoa('%PDF new'),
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
    const ask = (over) => ({ id: 5, document_title: 'Budget', document_url: '', requester_name: 'Pat Reed', requester_email: 'pat@home.example', requester_phone: '', notes: 'Large print please', status: 'open', resolution_note: '', sla_target_days: 5, due_at: '2026-04-09T12:00:00+00:00', ...over });
    const openRequests = (more) => openPage(more, '/app/pdf-accessibility/requests');

    it('shows who asked, when it is due and whether a reply is possible', async () => {
      await openRequests({ [`GET ${LIST}`]: { items: [ask(), ask({ id: 6, requester_name: '', requester_email: '', status: 'fulfilled' })] } });
      expect(screen.getByText(/^Pat Reed/)).toHaveTextContent('Pat Reed (pat@home.example) · SLA: 5 business days · Due 2026-04-09');
      expect(screen.getByText(/^Anonymous/)).toHaveTextContent('No way to reply');
      expect(screen.getAllByText('Large print please')).toHaveLength(2);
      expect(screen.getAllByRole('button', { name: 'Mark Fulfilled' })).toHaveLength(1);
      expect(screen.getAllByRole('button', { name: 'Decline' })).toHaveLength(1);
    });

    it('sends the answer with the note, and keeps the note when refused', async () => {
      await openRequests({ [`GET ${LIST}`]: { items: [ask()] }, [`PATCH ${LIST}/5`]: refuse('Try later', 500) });
      type('Resolution note for request 5', 'Mailed a copy');
      press('Mark Fulfilled');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Try later', 'error'));
      expect(screen.getByLabelText('Resolution note for request 5')).toHaveValue('Mailed a copy');
      expect(sent('PATCH', `${LIST}/5`)).toEqual({ status: 'fulfilled', resolution_note: 'Mailed a copy' });
      answers[`PATCH ${LIST}/5`] = () => {
        answers[`GET ${LIST}`] = { items: [ask({ status: 'declined', resolution_note: 'Mailed a copy (edited by Lee)' })] };
        return jsonResponse({});
      };
      press('Decline');
      expect(await screen.findByText('declined')).toBeInTheDocument();
      expect(screen.getByLabelText('Resolution note for request 5')).toHaveValue('Mailed a copy (edited by Lee)');
      expect(sent('PATCH', `${LIST}/5`)).toEqual({ status: 'declined', resolution_note: 'Mailed a copy' });
      expect(screen.getByRole('heading', { name: 'Accessibility Remediation Requests' })).toHaveFocus();
      await settle();
    });

    it('does not say there are none when they could not be loaded', async () => {
      await openRequests({ [`GET ${LIST}`]: refuse('Database busy', 500) });
      expect(screen.getByRole('alert')).toHaveTextContent('Database busy');
      expect(screen.queryByText('No accessibility remediation requests yet.')).not.toBeInTheDocument();
      answers[`GET ${LIST}`] = { items: [] };
      press('Try again');
      expect(await screen.findByText('No accessibility remediation requests yet.')).toBeInTheDocument();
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
      type(/^Publishing guardrail/, 'advisory');
      type(/^Remediation request turnaround/, '10');
      type('Accessibility contact name', 'Sam Fox');
      type('Contact job title', 'Deputy clerk');
      type('Contact phone', '555-0100');
      type('Contact email', 'access@oakridge.example');
      type(/^When older documents/, 'End of 2027');
      type(/^Compliance date/, '2027-04-26');
      press('Save Policy Settings');
      expect(await screen.findByRole('alert')).toHaveTextContent('must be a date');
      expect(screen.getByLabelText('Accessibility contact name')).toHaveValue('Sam Fox');
      expect(sent('PUT', SETTINGS)).toEqual({
        publish_policy: 'advisory', remediation_sla_days: 10, compliance_date: '2027-04-26', contact_name: 'Sam Fox', contact_title: 'Deputy clerk',
        contact_phone: '555-0100', contact_email: 'access@oakridge.example', remediation_target: 'End of 2027',
      });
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
