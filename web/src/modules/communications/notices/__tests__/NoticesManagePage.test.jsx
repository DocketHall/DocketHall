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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../../../core/api.js';
import { ConfirmDialogHost } from '../../../../core/ConfirmDialog.jsx';
import { rowAction } from '../../../../test/rowMenu.js';
import NoticesManagePage from '../NoticesManagePage.jsx';

const mockApi = vi.fn();
vi.mock('../../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));
vi.mock('../../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));

describe('posts and files', () => {
  const notice = (id, extra = {}) => ({ id, title: `Notice ${id}`, category: 'news', is_published: true, publish_at: '2026-12-01T09:00:00Z', ...extra });
  let handlers;

  beforeEach(() => {
    handlers = { 'GET /api/notices': () => [notice(1), notice(2)] };
    window.history.replaceState(null, '', '/app/notices-manage');
    window.scrollTo = vi.fn();
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts = {}) => {
      const handler = handlers[`${opts.method || 'GET'} ${path}`];
      return handler ? handler(opts) : {};
    });
  });

  const writes = () => mockApi.mock.calls.filter(([, o]) => o?.method).map(([p, o]) => [
    `${o.method} ${p}`, o.body instanceof FormData ? o.body.get('file').name : JSON.parse(o.body),
  ]);
  const file = () => new File(['x'], 'specs.docx');
  const choose = () => fireEvent.change(screen.getByLabelText('Upload notice attachment'), { target: { files: [file()] } });

  it('does not call a post past its hide date published', async () => {
    handlers['GET /api/notices'] = () => [notice(1, { past_hide_date: true }), notice(2), notice(3, { is_published: false, past_hide_date: true })];
    render(<NoticesManagePage me={{ role: 'admin' }} />);
    const row = async (name) => (await screen.findByRole('button', { name: `Edit notice ${name}` })).closest('tr');
    expect(await row('Notice 1')).toHaveTextContent('Past Hide Date');
    expect(await row('Notice 2')).toHaveTextContent('Published');
    expect(await row('Notice 3')).toHaveTextContent('Draft');
  });

  it('does not say that there are no posts when a search finds none', async () => {
    mockApi.mockImplementation(async () => []);
    render(<NoticesManagePage me={{ role: 'admin' }} />);
    expect(await screen.findByText(/No posts yet\. Create your first/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Search posts'), { target: { value: 'zebra' } });
    expect(await screen.findByText('No posts match your search or category.')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Search posts'), { target: { value: '' } });
    fireEvent.change(screen.getByLabelText('Filter notices by category'), { target: { value: 'news' } });
    expect(await screen.findByText('No posts match your search or category.')).toBeInTheDocument();
  });

  it('asks before a post is taken off the public site', async () => {
    render(<><NoticesManagePage me={{ role: 'admin' }} /><ConfirmDialogHost /></>);
    await screen.findByText('Notice 1');
    fireEvent.click(rowAction('Unpublish notice Notice 1'));
    expect(await screen.findByRole('dialog', { name: 'Unpublish "Notice 1"?' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(writes()).toEqual([]);
    fireEvent.click(rowAction('Unpublish notice Notice 1'));
    fireEvent.click(await screen.findByRole('button', { name: 'Unpublish' }));
    await waitFor(() => expect(writes()).toEqual([['PATCH /api/notices/1', { is_published: false }]]));
  });

  const emailing = async () => {
    render(<><NoticesManagePage me={{ role: 'admin_staff' }} /><ConfirmDialogHost /></>);
    await screen.findByText('Notice 1');
    fireEvent.click(screen.getByRole('button', { name: '+ Create Post' }));
    fireEvent.change(screen.getByLabelText('Title (required)'), { target: { value: 'Water off' } });
    return screen.getByRole('checkbox', { name: 'Email News, Notices & Bids Subscribers When Published' });
  };
  const publish = () => fireEvent.click(screen.getByRole('button', { name: 'Publish Post' }));

  it('emails nobody unless the box is checked', async () => {
    handlers['POST /api/notices'] = ({ body }) => notice(9, JSON.parse(body));
    expect(await emailing()).not.toBeChecked();
    publish();
    await waitFor(() => expect(writes()).toHaveLength(1));
    expect(writes()[0][1].notify_subscribers).toBe(false);
    expect(mockApi).not.toHaveBeenCalledWith('/api/notices/recipients');
  });

  it('says how many people a new post emails, and sends only once staff agree', async () => {
    handlers['POST /api/notices'] = ({ body }) => notice(9, JSON.parse(body));
    handlers['GET /api/notices/recipients'] = () => ({ recipients: 12 });
    fireEvent.click(await emailing());
    publish();
    expect(await screen.findByText('Email 12 subscribers?')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Go Back' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Publish Post' })).toBeEnabled());
    expect(writes()).toEqual([]);
    publish();
    fireEvent.click(await screen.findByRole('button', { name: 'Publish and Email' }));
    await waitFor(() => expect(writes()).toHaveLength(1));
    expect(writes()[0][1]).toMatchObject({ is_published: true, notify_subscribers: true, confirmed_recipients: 12 });
  });

  it('shows why the number could not be read, and publishes nothing', async () => {
    handlers['GET /api/notices/recipients'] = () => { throw new ApiError('Service unavailable', 503); };
    fireEvent.click(await emailing());
    publish();
    expect(await screen.findByRole('alert')).toHaveTextContent('Service unavailable');
    expect(writes()).toEqual([]);
  });

  it('asks before publishing a draft from the list, when it emails subscribers', async () => {
    handlers['GET /api/notices'] = () => [notice(1, { is_published: false, notify_subscribers: true }), notice(2, { is_published: false })];
    handlers['GET /api/notices/recipients'] = () => ({ recipients: 1 });
    render(<><NoticesManagePage me={{ role: 'admin' }} /><ConfirmDialogHost /></>);
    await screen.findByText('Notice 1');
    fireEvent.click(rowAction('Publish notice Notice 2'));
    await waitFor(() => expect(writes()).toEqual([['PATCH /api/notices/2', { is_published: true }]]));
    fireEvent.click(rowAction('Publish notice Notice 1'));
    expect(await screen.findByText('Email 1 subscriber?')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Go Back' }));
    await waitFor(() => expect(screen.queryByText('Email 1 subscriber?')).toBeNull());
    expect(writes()).toHaveLength(1);
    fireEvent.click(rowAction('Publish notice Notice 1'));
    fireEvent.click(await screen.findByRole('button', { name: 'Publish and Email' }));
    await waitFor(() => expect(writes()[1]).toEqual(['PATCH /api/notices/1', { is_published: true, confirmed_recipients: 1 }]));
  });

  it('drops a chosen file when another post is opened', async () => {
    handlers['PATCH /api/notices/2'] = () => notice(2);
    render(<NoticesManagePage me={{ role: 'admin' }} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit notice Notice 1' }));
    choose();
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Edit notice Notice 2' }));
    fireEvent.change(screen.getByLabelText('Title (required)'), { target: { value: 'Renamed' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    await screen.findByRole('button', { name: 'Edit notice Notice 2' });
    expect(writes()).toEqual([['PATCH /api/notices/2', { title: 'Renamed' }]]);
  });

  it('keeps a new post as a draft until its file is accepted, and retries the same post', async () => {
    let accept = false;
    handlers['POST /api/notices'] = ({ body }) => notice(9, JSON.parse(body));
    handlers['POST /api/notices/9/attachment'] = () => {
      if (!accept) throw new ApiError('Strict PDF accessibility policy blocks publishing', 422);
      return notice(9, { attachment_url: '/files/9' });
    };
    handlers['PATCH /api/notices/9'] = () => notice(9);
    render(<NoticesManagePage me={{ role: 'admin_staff' }} />);
    await screen.findByText('Notice 1');
    fireEvent.click(screen.getByRole('button', { name: '+ Create Post' }));
    fireEvent.change(screen.getByLabelText('Title (required)'), { target: { value: 'Paving bid' } });
    choose();
    fireEvent.click(screen.getByRole('button', { name: 'Publish Post' }));
    const save = await screen.findByRole('button', { name: 'Save Changes' });
    expect(writes()[0][1].is_published).toBe(false);
    accept = true;
    await waitFor(() => expect(save).toBeEnabled());
    fireEvent.click(save);
    await waitFor(() => expect(writes()).toHaveLength(4));
    expect(writes().map(([k]) => k)).toEqual([
      'POST /api/notices', 'POST /api/notices/9/attachment', 'POST /api/notices/9/attachment', 'PATCH /api/notices/9',
    ]);
    expect(writes()[3][1]).toEqual({ is_published: true });
  });

  it('stays closed after a post opened from a link is cancelled', async () => {
    window.history.replaceState(null, '', '/app/notices-manage/2');
    const { rerender } = render(<NoticesManagePage initialNoticeId={2} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }));
    expect(window.location.pathname).toBe('/app/notices-manage');
    rerender(<NoticesManagePage initialNoticeId={null} />);
    await act(async () => { window.dispatchEvent(new Event('dockethall:ai-action')); });
    expect(screen.queryByLabelText('Title (required)')).not.toBeInTheDocument();
  });

  it('reports a failed load', async () => {
    handlers['GET /api/notices'] = () => { throw new ApiError('Service unavailable', 503); };
    render(<NoticesManagePage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Service unavailable');
    expect(screen.queryByText(/No posts yet/)).not.toBeInTheDocument();
  });
});

describe('editor focus and save errors', () => {
  const notice = { id: 3, title: 'Street sweeping', category: 'news', is_published: true };

  beforeEach(() => {
    window.history.replaceState({}, '', '/app/notices-manage');
    window.scrollTo = vi.fn();
    mockApi.mockReset();
    mockApi.mockImplementation(async (url, opts) => {
      if (opts?.method === 'PATCH') {
        throw Object.assign(new Error('Title is taken'), { detail: [{ loc: ['body', 'title'], msg: 'Taken' }] });
      }
      return [notice];
    });
  });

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
    await waitFor(() => expect(title.getAttribute('aria-invalid')).toBe('true'));

    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(document.activeElement?.getAttribute('aria-label')).toBe('Edit notice Street sweeping'));
  });
});
