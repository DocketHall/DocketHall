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
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import AiAssistantBar, { ProposedAction } from '../AiAssistantBar.jsx';
import { ToastProvider } from '../../../core/toast.jsx';

const mockApi = vi.fn();
const mockApiFetch = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (...args) => mockApi(...args),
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
    expect(screen.getByText('Show all details').closest('details')).toHaveTextContent('Last words.');
  });

  it('falls back to the summary', () => {
    render(<ProposedAction action={{ title: 'Update page', summary: 'Update page: title = Parks' }} />);
    expect(screen.getByText('Update page: title = Parks')).toBeInTheDocument();
  });
});
