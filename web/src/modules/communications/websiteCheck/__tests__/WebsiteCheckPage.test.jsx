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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '../../../../core/toast.jsx';
import WebsiteCheckPage from '../WebsiteCheckPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const report = {
  broken: [
    { url: 'https://gone.example.com/', problem: 'The page was not found there (404)', since: '2026-03-02T12:00:00+00:00', is_outside: true, places: [{ kind: 'City page', title: 'Rules', path: '/app/pages-manage/pages?edit=page-3' }] },
    { url: '/pages/gone', problem: 'This page is not on your website, or is not public now', since: '', is_outside: false, places: [{ kind: 'FAQ', title: 'When?', path: '/app/directory-manage/faqs?edit=faq-4' }] },
  ],
  old: [{ content: 'page-3', kind: 'City page', title: 'Snow', path: '/app/pages-manage/pages?edit=page-3', last_looked_at: '2024-03-02T12:00:00+00:00' }],
  outside_links: 1, not_checked_yet: 0,
};
const sent = () => mockApi.mock.calls.filter(([, o]) => o?.method === 'POST').map(([path, o]) => [path, JSON.parse(o.body)]);

describe('WebsiteCheckPage', () => {
  beforeEach(() => {
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts) => {
      if (!opts?.method) return report;
      return path.endsWith('/links') ? { problem: 'The page was not found there (404)' } : { content: 'page-3' };
    });
    render(<ToastProvider><WebsiteCheckPage /></ToastProvider>);
  });

  it('leads to the page that has the link, and checks an outside link again', async () => {
    expect(await screen.findByRole('link', { name: 'Rules' })).toHaveAttribute('href', '/app/pages-manage/pages?edit=page-3');
    expect(screen.queryByRole('button', { name: 'Check again: /pages/gone' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Check again: https://gone.example.com/' }));
    await waitFor(() => expect(sent()).toEqual([['/api/website-check/links', { url: 'https://gone.example.com/' }]]));
    expect(await screen.findByText(/^Still broken/)).toBeInTheDocument();
  });

  it('marks an old page as still right', async () => {
    fireEvent.click(await screen.findByRole('button', { name: 'Still right: Snow' }));
    await waitFor(() => expect(sent()).toEqual([['/api/website-check/reviews', { content: 'page-3' }]]));
  });
});
