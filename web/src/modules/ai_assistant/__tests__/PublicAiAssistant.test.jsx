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
import { afterEach, describe, expect, it, vi } from 'vitest';
import { stubFetch } from '../../../test/fetch.js';
import PublicAiAssistant from '../PublicAiAssistant.jsx';
import { pressEscape } from '../../../test/rowMenu.js';

describe('PublicAiAssistant drawer', () => {
  it('PublicAiAssistant drawer exposes dialog role, labeled input, and Escape dismissal', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ enabled: true, configured: true }),
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<PublicAiAssistant activeTab="home" />);
    const launcher = await screen.findByTestId('public-ai-launcher');
    expect(launcher).toHaveAttribute('aria-haspopup', 'dialog');

    launcher.focus();
    fireEvent.click(launcher);

    const panel = await screen.findByTestId('public-ai-panel');
    expect(panel).toHaveAttribute('role', 'dialog');
    expect(panel).not.toHaveAttribute('aria-modal'); // the page beside it can still be used
    expect(screen.getByLabelText('Ask a question about city services')).toBeInTheDocument();

    pressEscape();
    await waitFor(() => {
      expect(screen.queryByTestId('public-ai-panel')).not.toBeInTheDocument();
    });
    await waitFor(() => expect(screen.getByTestId('public-ai-launcher')).toHaveFocus());

    vi.unstubAllGlobals();
  });
});

describe('PublicAiAssistant answers', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
    document.title = '';
  });

  it('puts a question that got no answer back in the box', async () => {
    stubFetch({
      '/api/ai/public/status': { enabled: true, configured: true },
      '/api/ai/public/command/stream': () => ({ ok: false, status: 503, json: async () => ({ detail: 'Busy, try again' }) }),
    });
    render(<PublicAiAssistant embedded />);
    const input = await screen.findByLabelText('Ask a question about city services');
    fireEvent.change(input, { target: { value: 'When is trash day?' } });
    fireEvent.submit(input.closest('form'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Busy, try again');
    expect(input).toHaveValue('When is trash day?');
    expect(screen.queryByText('When is trash day?')).toBeNull();
  });

  it('links only to this site and the listed websites', async () => {
    const reply = '[Permits](/permits), [Hours](https://example.org/hours), [Pay](https://evil.example/pay)';
    stubFetch({
      '/api/ai/public/status': { enabled: true, configured: true, external_search_urls: ['https://example.org/'] },
      '/api/ai/public/command/stream': () => new Response(`event: done\ndata: ${JSON.stringify({ reply })}\n\n`),
    });
    render(<PublicAiAssistant embedded />);
    const input = await screen.findByLabelText('Ask a question about city services');
    fireEvent.change(input, { target: { value: 'Where do I pay?' } });
    fireEvent.submit(input.closest('form'));
    expect(await screen.findByRole('link', { name: /Hours/ })).toHaveAttribute('href', 'https://example.org/hours');
    expect(screen.getAllByRole('link')).toHaveLength(2);
    expect(screen.getByTestId('public-ai-panel')).toHaveTextContent('Pay (https://evil.example/pay)');
  });

  it('keeps focus on the assistant input and reads the finished answer once', async () => {
    const chunks = [
      'event: delta\ndata: {"text":"City Hall is "}\n\n',
      'event: delta\ndata: {"text":"**open** today."}\n\n',
      'event: done\ndata: {}\n\n',
    ].map((c) => new TextEncoder().encode(c));
    stubFetch({
      '/api/ai/public/status': { enabled: true, configured: true },
      '/api/ai/public/command/stream': () => ({
        ok: true,
        body: { getReader: () => ({ read: async () => (chunks.length ? { value: chunks.shift(), done: false } : { done: true }) }) },
      }),
    });
    render(<PublicAiAssistant embedded />);
    const input = await screen.findByLabelText('Ask a question about city services');
    fireEvent.change(input, { target: { value: 'Is City Hall open?' } });
    input.focus();
    fireEvent.submit(input.closest('form'));
    expect(input).not.toBeDisabled();
    await waitFor(() => expect(screen.getByTestId('public-ai-status')).toHaveTextContent('City Hall is open today.'));
    await waitFor(() => expect(input).toHaveFocus());
    expect(screen.getByTestId('public-ai-panel').querySelector('[aria-live]')).toBeNull();
  });

  it('keeps what is typed while an answer is on its way', async () => {
    stubFetch({
      '/api/ai/public/status': { enabled: true, configured: true },
      '/api/ai/public/command/stream': () => new Promise(() => {}),
    });
    render(<PublicAiAssistant embedded />);
    const input = await screen.findByLabelText('Ask a question about city services');
    fireEvent.change(input, { target: { value: 'Is City Hall open?' } });
    fireEvent.submit(input.closest('form'));
    expect(input).not.toHaveAttribute('readonly');
    fireEvent.change(input, { target: { value: 'And on Friday?' } });
    fireEvent.submit(input.closest('form'));
    expect(input).toHaveValue('And on Friday?');
  });

  it('scrolls to the question, so that a long answer is read from its start', async () => {
    const scrolled = vi.fn();
    Element.prototype.scrollIntoView = function scrollIntoView(options) { scrolled(this.textContent, options.block); };
    stubFetch({
      '/api/ai/public/status': { enabled: true, configured: true },
      '/api/ai/public/command/stream': () => new Response(`event: done\ndata: ${JSON.stringify({ reply: 'A long answer.' })}\n\n`),
    });
    render(<PublicAiAssistant embedded />);
    const input = await screen.findByLabelText('Ask a question about city services');
    fireEvent.change(input, { target: { value: 'Where do I pay?' } });
    fireEvent.submit(input.closest('form'));
    await waitFor(() => expect(screen.getByTestId('public-ai-status')).toHaveTextContent('A long answer.'));
    expect(scrolled).toHaveBeenLastCalledWith('Where do I pay?', 'start');
    delete Element.prototype.scrollIntoView;
  });
});
