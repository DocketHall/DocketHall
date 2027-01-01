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
import { ToastProvider } from '../../../../core/toast.jsx';
import PagesManagePage from '../PagesManagePage.jsx';
import { findRowAction } from '../../../../test/rowMenu.js';

const mockApi = vi.fn();
vi.mock('../../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const page = { id: 3, slug: 'trash', title: 'Trash', category: 'City Services', summary: 'Old', body: 'Body', sort_order: 2, is_public: true, updated_by: 'someone' };
const link = { id: 7, label: 'Pay a bill', description: '', url: '/pay', sort_order: 0, is_public: true };
let failing;
const calls = (method) => mockApi.mock.calls.filter(([, o]) => o?.method === method);
const show = (tab = '') => {
  history.replaceState(null, '', `/app/pages-manage/${tab}`);
  render(<ToastProvider><PagesManagePage /></ToastProvider>);
};

describe('PagesManagePage', () => {
  beforeEach(() => {
    failing = false;
    window.scrollTo = vi.fn();
    history.replaceState(null, '', '/app/pages-manage');
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts) => {
      if (opts?.method) return path.endsWith('seed-legal-templates') ? { created: ['privacy'] } : {};
      if (failing) throw new Error('Server unavailable');
      return path.endsWith('quick-links') ? [link] : [page];
    });
  });

  it('saves only what was changed', async () => {
    show('pages');
    fireEvent.click(await screen.findByRole('button', { name: 'Edit page Trash' }));
    fireEvent.change(screen.getByLabelText('Short Summary'), { target: { value: 'New' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Page' }));
    await waitFor(() => expect(calls('PATCH')).toHaveLength(1));
    expect(JSON.parse(calls('PATCH')[0][1].body)).toEqual({ summary: 'New' });
  });

  it('adds a page, and keeps what was typed when that is refused', async () => {
    show('pages');
    fireEvent.click(await screen.findByRole('button', { name: '+ Add Page' }));
    fireEvent.change(screen.getByLabelText('Page Title (required)'), { target: { value: 'Parks' } });
    fireEvent.change(screen.getByLabelText(/^Page Content/), { target: { value: '# Parks' } });
    mockApi.mockRejectedValueOnce(new Error('Not allowed'));
    fireEvent.click(screen.getByRole('button', { name: 'Publish Page' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Not allowed');
    expect(screen.getByLabelText(/^Page Content/)).toHaveValue('# Parks');

    fireEvent.click(screen.getByRole('button', { name: 'Publish Page' }));
    await waitFor(() => expect(screen.getByLabelText(/^Page Content/)).toHaveValue(''));
    expect(JSON.parse(calls('POST')[1][1].body)).toEqual({ title: 'Parks', category: 'City Services', summary: '', body: '# Parks', sort_order: 0, is_public: true });
  });

  it('changes a quick link', async () => {
    show('links');
    fireEvent.click(await screen.findByRole('button', { name: 'Edit quick link Pay a bill' }));
    fireEvent.change(screen.getByLabelText('Button Label (required)'), { target: { value: 'Pay a water bill' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Link' }));
    await waitFor(() => expect(calls('PATCH')).toHaveLength(1));
    expect(calls('PATCH')[0][0]).toBe('/api/pages/quick-links/7');
    expect(JSON.parse(calls('PATCH')[0][1].body)).toEqual({ label: 'Pay a water bill' });
    expect(await screen.findByRole('button', { name: '+ Add Quick Link' })).toBeInTheDocument();
  });

  it('removes a quick link, which the server asks about', async () => {
    show('links');
    fireEvent.click(await findRowAction('Delete quick link Pay a bill'));
    await waitFor(() => expect(calls('DELETE')).toHaveLength(1));
  });

  it('adds hidden drafts of the legal pages, and says that they still have to be reviewed', async () => {
    show('pages');
    fireEvent.click(await screen.findByRole('button', { name: /Seed Legal/ }));
    expect(await screen.findByText(/hidden draft pages?\. Review each one/)).toBeInTheDocument();
  });

  it('says when pages cannot be loaded', async () => {
    failing = true;
    show('pages');
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Server unavailable');
    failing = false;
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('Trash')).toBeInTheDocument();
  });
});
