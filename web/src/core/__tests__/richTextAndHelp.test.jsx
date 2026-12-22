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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';

const mockApi = vi.fn();
vi.mock('../api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (...args) => mockApi(...args) }));

import { fetchAllPages } from '../fetchAllPages.js';
import { changedFields } from '../formFields.js';
import HelpDocsPage from '../HelpDocsPage.jsx';
import { MarkdownMessage } from '../MarkdownMessage.jsx';
import RichTextContent from '../RichTextContent.jsx';
import { ToastProvider } from '../toast.jsx';

const admin = { username: 'admin', role: 'admin', permissions: ['*'] };
const guide = {
  id: 7, slug: 'intro', title: 'Intro guide', category: 'General', audience: 'all', sort_order: 0, body: 'Hello', is_published: true,
};

describe('RichTextContent', () => {
  it('keeps numbering across blank lines and interruptions', () => {
    const { container } = render(<RichTextContent text={'1. One\n\n2. Two\n\nA note\n\n3. Three'} />);
    const lists = container.querySelectorAll('ol');
    expect(lists).toHaveLength(2);
    expect(lists[0].querySelectorAll('li')).toHaveLength(2);
    expect(lists[1].getAttribute('start')).toBe('3');
  });

  it('starts a new list when the numbering starts over', () => {
    const { container } = render(<RichTextContent text={'1. One\n2. Two\n\n1. Other'} />);
    expect(container.querySelectorAll('ol')).toHaveLength(2);
  });

  it('applies a colour that spans lines and list items', () => {
    const { container } = render(<RichTextContent text={'{color:navy}First\n- Item{/color}\n\nPlain'} />);
    expect(container.textContent).not.toMatch(/\{\/?color/);
    expect(screen.getByText('First')).toHaveStyle({ color: 'rgb(0, 0, 128)' });
    expect(screen.getByText('Item')).toHaveStyle({ color: 'rgb(0, 0, 128)' });
    expect(screen.getByText('Item').closest('li')).toBeInTheDocument();
    expect(screen.getByText('Plain').tagName).toBe('P');
  });
});

describe('MarkdownMessage', () => {
  it('does not add links inside a link that is already in the message', () => {
    const { container } = render(<MarkdownMessage text={'See [City Code § 12.04.010](https://example.com/code) and § 12.04.020.'} />);
    expect(container.querySelector('a a')).toBeNull();
    expect(container.querySelectorAll('a')).toHaveLength(2);
  });
});

describe('list and form helpers', () => {
  beforeEach(() => { mockApi.mockReset(); });

  it('loads every page and drops repeated rows', async () => {
    const all = Array.from({ length: 501 }, (_, i) => ({ id: i }));
    mockApi.mockImplementation(async (path) => (path.endsWith('offset=0') ? all.slice(0, 500) : [all[499], all[500]]));
    expect(await fetchAllPages('/api/x?status=')).toHaveLength(501);
    expect(mockApi.mock.calls[1][0]).toBe('/api/x?status=&limit=500&offset=500');
  });

  it('sends changed fields only, including cleared ones', () => {
    expect(changedFields({ a: 1, b: null, c: ['x'] }, { a: 1, b: '2030-01-01', c: ['x'] })).toEqual({ b: null });
  });
});

describe('HelpDocsPage', () => {
  const show = () => render(<ToastProvider><HelpDocsPage me={admin} /></ToastProvider>);

  beforeEach(() => { mockApi.mockReset(); });

  it('shows a guide with a non-breaking space after a heading marker', async () => {
    mockApi.mockResolvedValue([{ ...guide, body: '##\u00a0Pasted heading\nText' }]);
    show();
    expect((await screen.findByText('Pasted heading')).tagName).toBe('H3');
    expect(screen.getByText('Text')).toBeInTheDocument();
  });

  it('updates the open guide after a new guide was cancelled, and keeps order 0', async () => {
    mockApi.mockImplementation(async (path, opts) => (opts?.method ? guide : [guide]));
    show();
    await screen.findByText('Hello');
    fireEvent.click(screen.getByRole('button', { name: '+ New Guide' }));
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Edit' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save Guide' }));
    await waitFor(() => expect(mockApi.mock.calls.some(([, o]) => o?.method)).toBe(true));
    const [path, opts] = mockApi.mock.calls.find(([, o]) => o?.method);
    expect([path, opts.method]).toEqual(['/api/docs/7', 'PUT']);
    expect(JSON.parse(opts.body).sort_order).toBe(0);
  });

  it('offers a retry when the guides cannot be loaded', async () => {
    mockApi.mockRejectedValueOnce(new Error('Server unavailable')).mockResolvedValue([guide]);
    show();
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Server unavailable');
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('Hello')).toBeInTheDocument();
  });
});
