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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import HelpDocsPage from '../HelpDocsPage.jsx';
import { guideSections } from '../HelpMarkdown.jsx';
import { ToastProvider } from '../toast.jsx';
import { watchUnsavedChanges } from '../unsavedChanges.js';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const admin = { username: 'admin', role: 'admin', permissions: ['*'] };
const guide = {
  slug: 'intro', title: 'Intro guide', category: 'General', audience: 'all', sort_order: 0, body: 'Hello', is_published: true,
};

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
    expect([path, opts.method]).toEqual(['/api/docs/intro', 'PUT']);
    expect(JSON.parse(opts.body).sort_order).toBe(0);
  });

  it.each([[['all', 'all'], []], [['all', 'staff'], ['', 'all', 'staff']]])('offers only audiences that have a guide (%s)', async (written, offered) => {
    mockApi.mockResolvedValue(written.map((audience, n) => ({ ...guide, slug: `g${n}`, audience })));
    show();
    await screen.findByText('Hello');
    const filter = screen.queryByRole('combobox', { name: 'Filter help topics by audience' });
    expect(filter ? [...filter.options].map((o) => o.value) : []).toEqual(offered);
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

describe('HelpDocsPage guides', () => {
  const show = () => render(<ToastProvider><HelpDocsPage me={admin} /></ToastProvider>);
  const first = { ...guide, slug: 'first', title: 'First guide', source: 'customized', builtin_changed: true, body: 'See [the other](second.md#steps).' };
  const second = { ...guide, slug: 'second', title: 'Second guide', source: 'city', body: '## Steps\n\n| Role | Can |\n| --- | --- |\n| Clerk | Publish |\n\n<img src=x onerror=alert(1)>' };

  beforeEach(() => {
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts) => (opts?.method ? null : [first, second]));
    window.history.replaceState(null, '', '/app/help');
  });

  it('asks before another guide replaces an edited one, and keeps the edit when told to stay', async () => {
    const stop = watchUnsavedChanges();
    render(<ToastProvider><main><HelpDocsPage me={admin} /></main></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit' }));
    const title = screen.getByDisplayValue('First guide');
    fireEvent.focusIn(title);
    fireEvent.change(title, { target: { value: 'Half-typed' } });
    fireEvent.click(screen.getByRole('button', { name: /^Second guide/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'Keep editing' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(screen.getByDisplayValue('Half-typed')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /^Second guide/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'Discard changes' }));
    expect(await screen.findByRole('heading', { level: 2, name: 'Second guide' })).toBeInTheDocument();
    stop();
  });

  it('opens a linked guide at its own address and renders tables, not raw HTML', async () => {
    const { container } = show();
    fireEvent.click(await screen.findByRole('link', { name: 'the other' }));
    expect(window.location.pathname + window.location.hash).toBe('/app/help/second#steps');
    expect(screen.getByRole('table')).toHaveTextContent('Publish');
    expect(container.querySelector('img[onerror]')).toBeNull();
  });

  it('shows only the words of a link to a guide that is hidden from the reader', async () => {
    mockApi.mockResolvedValue([{ ...first, body: 'See [the other](second.md#steps) and [this one](first.md).' }]);
    show();
    expect(await screen.findByText(/See the other and/)).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'the other' })).toBeNull();
    expect(screen.getByRole('link', { name: 'this one' })).toHaveAttribute('href', '/app/help/first');
  });

  it('drops a link that would run script, and keeps a web link', async () => {
    mockApi.mockResolvedValue([{ ...second, body: '[run](javascript:alert(1)) and [site](https://example.gov)' }]);
    show();
    const link = await screen.findByRole('link', { name: /^site\s*\(example\.gov\)\s*\(opens in new tab\)$/ });
    expect(link).toHaveAttribute('href', 'https://example.gov');
    expect(screen.queryByRole('link', { name: 'run' })).toBeNull();
  });

  it('does not name the site of an address that is written out, or of a page here', async () => {
    mockApi.mockResolvedValue([{ ...second, body: `https://example.gov/a and [permits](${window.location.origin}/permits)` }]);
    show();
    expect(await screen.findByRole('link', { name: /^https:\/\/example\.gov\/a\s*\(opens in new tab\)$/ })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^permits\s*\(opens in new tab\)$/ })).toBeInTheDocument();
  });

  it.each([['spaces', `## a${' '.repeat(100_000)}b`], ['blank lines', `${'\n'.repeat(100_000)}## a`]])(
    'lists the sections of a guide with many %s without freezing the page',
    (_name, body) => {
      const started = performance.now();
      expect(guideSections(body)).toHaveLength(1);
      expect(performance.now() - started).toBeLessThan(1000);
    },
  );

  it('sends an anonymous answer to "Was this helpful?"', async () => {
    const send = vi.fn().mockResolvedValue({});
    vi.stubGlobal('fetch', send);
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'Yes' }));
    expect(JSON.parse(send.mock.calls[0][1].body)).toEqual({ kind: 'helpful', subject: 'first' });
    expect(screen.getByText('Thank you for telling us.')).toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it('opens the guide named in the address', async () => {
    window.history.replaceState(null, '', '/app/help/second');
    show();
    expect(await screen.findByRole('heading', { level: 2, name: 'Second guide' })).toBeInTheDocument();
  });

  it('reverts a customized built-in guide, and says when the built-in has changed', async () => {
    show();
    expect(await screen.findByRole('note')).toHaveTextContent('has changed since your city edited it');
    fireEvent.click(screen.getByRole('button', { name: 'Revert to built-in' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Revert' }));
    await waitFor(() => expect(mockApi).toHaveBeenCalledWith('/api/docs/first', { method: 'DELETE' }));
  });
});
