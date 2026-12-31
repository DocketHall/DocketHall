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
import { afterEach, describe, expect, it, vi } from 'vitest';
import AiAssistantBar, { ProposedAction } from '../AiAssistantBar.jsx';
import { ToastProvider } from '../../../core/toast.jsx';

const mockApi = vi.fn();
const mockApiFetch = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)),
  apiFetch: (...args) => mockApiFetch(...args),
}));

describe('AiAssistantBar', () => {
  afterEach(() => {
    mockApi.mockReset();
    mockApiFetch.mockReset();
    history.replaceState(null, '', '/');
  });

  it('keeps focus in the input while busy and labels who is speaking', async () => {
    mockApi.mockResolvedValue({ configured: true });
    let finish;
    mockApiFetch.mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    render(<ToastProvider><AiAssistantBar /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Open Staff Assistant' }));
    const input = screen.getByRole('textbox', { name: 'AI Admin Command' });
    // Opening moves focus to the window controls on the next frame.
    await waitFor(() => expect(document.activeElement).toHaveAccessibleName('Minimize Staff Assistant window'));
    input.focus();
    fireEvent.change(input, { target: { value: 'hello' } });
    fireEvent.submit(input.closest('form'));
    expect(input).not.toBeDisabled();
    expect(input).toHaveAttribute('readonly');
    expect(document.activeElement).toBe(input);
    expect(screen.getByText('You said:')).toHaveClass('sr-only');
    await act(async () => { finish({ ok: false, status: 500, json: async () => null }); });
    expect(document.activeElement).toBe(input);
  });
});

describe('questions and answers of the staff assistant', () => {
  afterEach(() => {
    mockApi.mockReset();
    mockApiFetch.mockReset();
  });

  it('links only to this site and the listed websites, and sends no more of the heading than fits', async () => {
    mockApi.mockResolvedValue({ configured: true, external_search_urls: ['https://example.org/'] });
    const answer = '[Permits](/permits), [Hours](https://example.org/hours), [Record](https://evil.example/?d=1)';
    mockApiFetch.mockImplementation(async () => new Response(`event: done\ndata: ${JSON.stringify({ reply: answer })}\n\n`));
    // The heading's 120th character is an emoji.
    render(<ToastProvider><main><h1>{`${'x'.repeat(119)}🏠 and more`}</h1></main><AiAssistantBar /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Open Staff Assistant' }));
    const input = screen.getByRole('textbox', { name: 'AI Admin Command' });
    fireEvent.change(input, { target: { value: 'hello' } });
    await act(async () => { fireEvent.submit(input.closest('form')); });
    const log = screen.getByRole('region', { name: 'Staff Assistant' });
    expect(await within(log).findByText(/evil\.example/)).toBeInTheDocument();
    expect(within(log).getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual(['/permits', 'https://example.org/hours']);
    expect(JSON.parse(mockApiFetch.mock.calls[0][1].body).page_context.title).toBe(`${'x'.repeat(119)}🏠`);
  });
});

describe('proposed changes', () => {
  afterEach(() => {
    mockApi.mockReset();
    mockApiFetch.mockReset();
  });

  const page = (title) => ({
    tool: 'create_page', title: `Create page "${title}"`, args: { title }, confirm_token: `token-${title}`,
    details: [{ label: 'Title', value: title }],
  });

  /** Ask for something, and be shown these changes. */
  async function propose(...actions) {
    const confirmed = [];
    mockApi.mockImplementation(async (path, options) => {
      if (path !== '/api/ai/confirm') return { configured: true };
      const sent = JSON.parse(options.body).pending_actions;
      confirmed.push(sent.map((a) => a.args.title));
      if (sent[0].args.title === 'Late') throw new Error('Expired');
      return { reply: `Done: ${sent[0].args.title}`, actions: [{ summary: 'Created', route: `/app/${sent[0].args.title}` }] };
    });
    const answer = `event: done\ndata: ${JSON.stringify({ reply: 'Please confirm.', pending_actions: actions })}\n\n`;
    mockApiFetch.mockImplementation(async () => new Response(answer));
    const onNavigate = vi.fn();
    render(<ToastProvider><AiAssistantBar onNavigate={onNavigate} /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Open Staff Assistant' }));
    await ask('make the pages');
    await screen.findByRole('group', { name: 'Proposed changes' });
    return { confirmed, onNavigate };
  }

  async function ask(text) {
    const input = screen.getByRole('textbox', { name: 'AI Admin Command' });
    fireEvent.change(input, { target: { value: text } });
    await act(async () => { fireEvent.submit(input.closest('form')); });
  }

  const press = async (name) => act(async () => { fireEvent.click(screen.getByRole('button', { name })); });

  it('confirms each change on its own, and opens a screen only after the last', async () => {
    const { confirmed, onNavigate } = await propose(page('Parks'), page('Trails'), page('Pools'));
    await press('Confirm: Create page "Trails"');
    expect(confirmed).toEqual([['Trails']]);
    expect(screen.getByText('Done: Trails')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Confirm: Create page "Trails"' })).toBeNull();
    await press('Cancel: Create page "Parks"');
    expect(onNavigate).not.toHaveBeenCalled();
    await press('Confirm: Create page "Pools"');
    expect(confirmed).toEqual([['Trails'], ['Pools']]);
    expect(onNavigate).toHaveBeenCalledWith('/app/Pools');
    expect(screen.queryByRole('button', { name: /^Confirm/ })).toBeNull();
  });

  it('keeps a change that could not be sent, and says why', async () => {
    await propose(page('Late'));
    await press('Confirm: Create page "Late"');
    expect(within(screen.getByRole('group', { name: 'Proposed changes' })).getByRole('alert')).toHaveTextContent('Expired');
    expect(screen.getByRole('button', { name: 'Confirm: Create page "Late"' })).toBeInTheDocument();
  });

  it('tells the assistant which changes were made without repeating their titles', async () => {
    await propose(page('Parks'), page('Trails'));
    await press('Confirm: Create page "Parks"');
    await press('Cancel: Create page "Trails"');
    await ask('and now?');
    const { history: told } = JSON.parse(mockApiFetch.mock.calls[1][1].body);
    expect(told.at(-1).text).toBe('Please confirm.\n(create page: confirmed)\n(create page: cancelled)');
  });
});

describe('ProposedAction', () => {
  afterEach(() => mockApi.mockReset());

  it('shows who will see the change and every value in full', () => {
    const body = `${'Long text. '.repeat(100)}Last words.`;
    render(<ProposedAction action={{
      title: 'Create page "Parks"',
      summary: 'Create page',
      visibility: 'Not public: only staff can see this until it is published.',
      details: [{ label: 'Title', value: 'Parks' }, { label: 'Body', value: body }],
    }} />);
    expect(screen.getByText('Create page "Parks"')).toBeInTheDocument();
    expect(screen.getByText(/^Not public/)).toBeInTheDocument();
    expect(screen.getByText(/Last words\.$/)).toBeVisible();
  });

  it('falls back to the summary', () => {
    render(<ProposedAction action={{ title: 'Update page', summary: 'Update page: title = Parks' }} />);
    expect(screen.getByText('Update page: title = Parks')).toBeInTheDocument();
  });
});
