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
import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { reply, serveFetch, stubFetch } from '../../../test/fetch.js';
import RecordsPublicTab from '../RecordsPublicTab.jsx';

describe('records requests', () => {
  let routes;
  let calls;
  const EMAIL_ERROR = { detail: [{ loc: ['body', 'email'], msg: 'value is not a valid email address', type: 'value_error' }] };

  beforeEach(() => {
    routes = {
      'GET /api/records/public': () => reply([]),
    };
    calls = serveFetch(routes);
  });

  const sent = (key) => calls.filter((c) => c.key === key);

  it('records request shows a readable message and is sent once', async () => {
    let finish;
    routes['POST /api/records/requests/public'] = () => new Promise((resolve) => { finish = resolve; });
    render(<RecordsPublicTab />);
    fireEvent.click(screen.getByRole('button', { name: /Request Public Record/ }));
    const form = screen.getByLabelText(/^Your Name/).closest('form');
    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(sent('POST /api/records/requests/public')).toHaveLength(1);
    await act(async () => finish(reply(EMAIL_ERROR, 422)));
    expect(await screen.findByRole('alert')).toHaveTextContent(/valid email address/);
  });
});

describe('public record files', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
    document.title = '';
  });

  const file = (id, extra) => ({ id, filename: `file${id}.pdf`, size_bytes: 10, web_page_url: '', web_only: false, archived: false, ...extra });
  const page = (id) => `/api/pdf/public/companions/record/${id}?format=html`;

  it('puts the web page first, hides a retired PDF and labels archived and updating files', async () => {
    stubFetch({
      '/api/records/public': [{
        id: 1,
        category: 'Policy',
        title: 'Policy',
        files: [file(1, { web_page_url: page(1) }), file(2, { web_page_url: page(2), web_only: true }), file(3, { archived: true }), file(4)],
      }],
      '/api/pdf/public/companions': { items: [], updating: [{ source_type: 'record', source_id: 4 }] },
    });
    render(<RecordsPublicTab />);
    expect(await screen.findByText('Accessible version being updated')).toBeInTheDocument();
    const hrefs = screen.getAllByRole('link').map((a) => a.getAttribute('href'));
    expect(hrefs.indexOf(page(1))).toBeLessThan(hrefs.indexOf('/api/records/public/files/1/download'));
    expect(hrefs).toContain(page(2));
    expect(screen.getByRole('link', { name: /^Read file1 as a web page/ })).toHaveAttribute('href', page(1));
    expect(hrefs).not.toContain('/api/records/public/files/2/download');
    expect(screen.getByText('Archived')).toHaveTextContent('file3.pdf');
    expect(screen.getByRole('link', { name: 'Document archive' })).toHaveAttribute('href', '/api/pdf/public/archive?format=html');
  });
});
