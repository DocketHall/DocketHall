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
import NoticesManagePage from '../NoticesManagePage.jsx';
import { api } from '../../../core/api.js';

vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: vi.fn() }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => vi.fn() }));
vi.mock('../../../core/ConfirmDialog.jsx', () => ({
  confirmAction: vi.fn(() => Promise.resolve(true)),
  useConfirmDialog: () => ({ askConfirm: vi.fn(), confirmDialog: null }),
}));

const notice = { id: 3, title: 'Street sweeping', category: 'news', is_published: true };

beforeEach(() => {
  window.history.replaceState({}, '', '/app/notices-manage');
  window.scrollTo = vi.fn();
  api.mockReset();
  api.mockImplementation(async (url, opts) => {
    if (opts?.method === 'PATCH') {
      throw Object.assign(new Error('Title is taken'), { detail: [{ loc: ['body', 'title'], msg: 'Taken' }] });
    }
    return [notice];
  });
});

describe('notice editing accessibility', () => {
  it('focuses the editor, keeps a save error on the form, and returns focus on cancel', async () => {
    render(<NoticesManagePage />);
    const edit = await screen.findByRole('button', { name: 'Edit notice Street sweeping' });
    edit.focus();
    fireEvent.click(edit);
    const heading = await screen.findByRole('heading', { name: 'Edit Post' });
    await waitFor(() => expect(document.activeElement).toBe(heading));
    await waitFor(() => expect(document.title).toContain('Edit: Street sweeping'));

    const title = screen.getByLabelText('Title (required)');
    fireEvent.change(title, { target: { value: 'Other' } });
    fireEvent.submit(title.closest('form'));
    expect((await screen.findByRole('alert')).textContent).toBe('Title is taken');
    expect(title.getAttribute('aria-invalid')).toBe('true');

    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(document.activeElement?.getAttribute('aria-label')).toBe('Edit notice Street sweeping'));
  });
});
