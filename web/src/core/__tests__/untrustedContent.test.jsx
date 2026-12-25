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
import PermitsPublicTab from '../../modules/permits/PermitsPublicTab.jsx';
import PdfAccessibilityPage from '../../admin/pdfAccessibility/PdfAccessibilityPage.jsx';
import RichTextContent from '../RichTextContent.jsx';

vi.mock('../toast.jsx', () => ({ useToast: () => vi.fn() }));

let routes;

beforeEach(() => {
  routes = {};
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
    const key = Object.keys(routes).find((k) => String(url).includes(k));
    return new Response(JSON.stringify(key ? routes[key] : { detail: 'Not found' }), {
      status: key ? 200 : 404, headers: { 'Content-Type': 'application/json' },
    });
  });
});

afterEach(() => vi.restoreAllMocks());

describe('text written by other people', () => {
  it.each(['//evil.example/x', '/\\evil.example', '/%5Cevil.example', 'javascript:alert(1)'])('does not link or load %s', (url) => {
    const { container } = render(<RichTextContent text={`[Read more](${url})\n\n![Map](${url})`} />);
    expect(container.querySelectorAll('a, img')).toHaveLength(0);
  });

  it('still links to pages of the city and loads its pictures', () => {
    const { container } = render(<RichTextContent text={'[Read more](/pages/a)\n\n![Map](/api/gallery/public/photos/4/image)'} />);
    expect(container.querySelector('a')).toHaveAttribute('href', '/pages/a');
    expect(container.querySelector('img')).toHaveAttribute('src', '/api/gallery/public/photos/4/image');
  });

  it.each(['/api/backup/export', '/api/gallery/public/photos/4/../../../../me', '/a.png', 'https://example.com/a.png'])(
    'asks for nothing at %s, which is no picture of the city',
    (url) => {
      const { container } = render(<RichTextContent text={`![Map](${url})`} />);
      expect(container.querySelector('img')).toBeNull();
      expect(container).toHaveTextContent('Map');
    },
  );

  it.each([
    ['javascript:alert(1)', 'javascript:alert(2)', 0],
    ['//evil.example/pay', '//evil.example/fees', 0],
    ['/pay', '/fees', 1],
    ['https://pay.example.com/', 'https://example.com/fees', 2],
  ])('offers a payment link only to another site, and a fee link only to a safe address: %s', async (pay, fees, shown) => {
    routes['/api/permits/public/catalog'] = { types: [], uses: [], settings: { payment_url: pay, fee_schedule_url: fees, payment_instructions: 'Pay at the counter' } };
    render(<PermitsPublicTab />);
    expect(await screen.findByText('Pay at the counter')).toBeInTheDocument();
    expect(screen.queryAllByRole('link', { name: /Online Payment|Fee Schedule/ })).toHaveLength(shown);
  });

  it('shows markup found in a PDF as plain text', async () => {
    const markup = '<img src=x onerror=alert(1)>';
    routes['/api/pdf/audit?'] = {
      summary: { total: 1, scanned: 1, total_available: 1, average_score: 40, non_compliant: 1, has_more: false, next_offset: null },
      items: [{ source_type: 'record', source_id: 1, module: 'Records', title: 'Doc 1', filename: '1.pdf', summary: 'Non-Compliant', score: 40, checks: [] }],
    };
    routes['/api/pdf/audit/record/1/html'] = {
      title: 'Doc 1', page_count: 1, used_ocr: false, language: 'en', source_sha256: 'abc', html: `<article>${markup}</article>`,
      pages: [{ page: 1, paragraphs: [markup] }], warnings: [], unread_pages: [],
    };
    const { container } = render(<PdfAccessibilityPage canManageSettings />);
    fireEvent.click(await screen.findByRole('button', { name: 'Web version: Doc 1' }));
    await waitFor(() => expect(screen.getByRole('region', { name: 'Converted text' })).toHaveTextContent(markup));
    expect(container.querySelector('img[src="x"]')).toBeNull();
  });
});
