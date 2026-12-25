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
import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../../test/fetch.js';
import PdfComplianceButton from '../PdfComplianceButton.jsx';


const doc = (id) => ({ source_type: 'record', source_id: id, module: 'Records', title: `Doc ${id}`, filename: `${id}.pdf`, summary: 'Non-Compliant', score: 40, checks: [] });
const summary = (extra) => ({ total: 1, scanned: 1, total_available: 1, average_score: 40, non_compliant: 1, has_more: false, next_offset: null, ...extra });
let calls;
let routes;

beforeEach(() => {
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

describe('PdfComplianceButton', () => {
  it('names what a person must judge, however clean the results are', async () => {
    routes.push(['GET', '/compliance', () => jsonResponse({ summary: 'Needs human review', score: 100, page_count: 1, checks: [] })]);
    render(<PdfComplianceButton url="/api/records/files/3/compliance" title="Budget" />);
    fireEvent.click(screen.getByRole('button', { name: 'Check PDF: Budget' }));
    await screen.findByText('A person must judge these:');
    for (const name of ['Reading order:', 'Headings:', 'Picture descriptions:', 'Links:', 'Color and contrast:']) {
      expect(screen.getByText(name)).toBeInTheDocument();
    }
  });

  it.each([
    ['/api/records/files/3/compliance', '/api/records/files/3/download'],
    ['/api/agendas/4/documents/9/compliance', '/api/agendas/4/documents/9/download'],
    ['/api/agendas/4/packet.pdf/compliance?summary=1', '/api/agendas/4/packet.pdf?summary=1'],
  ])('a request made from %s names the document itself', async (checkUrl, documentUrl) => {
    routes.push(['GET', '/compliance', () => jsonResponse({ summary: 'Needs human review', score: 100, page_count: 1, checks: [] })]);
    routes.push(['POST', '/remediation-requests', () => jsonResponse({ message: 'Sent' })]);
    render(<PdfComplianceButton url={checkUrl} title="Budget" />);
    fireEvent.click(screen.getByRole('button', { name: 'Check PDF: Budget' }));
    fireEvent.click(await screen.findByRole('button', { name: /Request an accessible version/i }));
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'pat@example.org' } });
    fireEvent.submit(document.querySelector('form'));
    await screen.findByText('Sent');
    expect(bodyOf('POST', '/remediation-requests').document_url).toBe(documentUrl);
  });
});
