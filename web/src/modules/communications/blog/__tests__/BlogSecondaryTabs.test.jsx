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
import { BlogCategoriesTab, BlogCommentsTab, BlogSettingsTab } from '../BlogSecondaryTabs.jsx';
import { rowAction } from '../../../../test/rowMenu.js';

import { refresh } from '../../../../core/loaded.js';

vi.mock('../../../../core/loaded.js', async (importOriginal) => ({ ...(await importOriginal()), refresh: vi.fn() }));
const mockApi = vi.fn();
vi.mock('../../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (await import('../../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const NEWS = {
  id: 2, name: 'City News', slug: 'city-news', comment_policy: 'moderated', rss_policy: 'include',
  published_count: 1, post_count: 2, is_public: false,
};
const COMMENT = { id: 8, author_name: 'Ann', body: 'Great news', status: 'pending', post_title: 'Leaf pickup' };
const BADGES = { pending: { label: 'Awaiting review' }, approved: { label: 'Approved' } };
beforeEach(() => { mockApi.mockReset(); refresh.mockClear(); });
afterEach(() => vi.restoreAllMocks());

describe('BlogCategoriesTab', () => {
  const nameBox = () => screen.getByLabelText('Blog Category Name (required)');
  const lastWrite = () => { const [path, { method, body }] = mockApi.mock.calls.at(-1); return [method, path, JSON.parse(body)]; };
  beforeEach(() => { window.scrollTo = vi.fn(); history.replaceState(null, '', '/app/blog-manage/categories'); });

  it('lists each category and saves what is changed in one', async () => {
    mockApi.mockResolvedValue(NEWS);
    render(<BlogCategoriesTab categories={[NEWS]} />);
    expect(screen.getByRole('heading', { name: 'Blog Categories (1)' })).toBeInTheDocument();
    expect(screen.getByText('1 published / 2 total')).toBeInTheDocument();
    expect(screen.getByText('Hidden')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Edit category City News' }));
    await screen.findByRole('heading', { name: 'Edit Blog Category' });
    expect(location.pathname).toBe('/app/blog-manage/categories/2');
    expect(nameBox()).toHaveValue('City News');
    fireEvent.change(screen.getByLabelText(/^Custom Page/), { target: { value: '# News' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Category' }));
    await waitFor(() => expect(refresh).toHaveBeenCalledWith('/api/blog'));
    expect(lastWrite()).toEqual(['PATCH', '/api/blog/categories/2', { header_text: '# News' }]);
    expect(await screen.findByRole('button', { name: '+ Add Category' })).toBeInTheDocument();
    expect(location.pathname).toBe('/app/blog-manage/categories');
  });

  it('keeps what was typed when the save is refused', async () => {
    render(<BlogCategoriesTab categories={[NEWS]} />);
    fireEvent.click(screen.getByRole('button', { name: '+ Add Category' }));
    fireEvent.change(nameBox(), { target: { value: 'Parks' } });
    mockApi.mockRejectedValueOnce(new Error('That name is taken'));
    fireEvent.click(screen.getByRole('button', { name: 'Add Category' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That name is taken');
    expect(nameBox()).toHaveValue('Parks');
  });

  it('goes on with the new category when only its picture is refused', async () => {
    render(<BlogCategoriesTab categories={[NEWS]} />);
    fireEvent.click(screen.getByRole('button', { name: '+ Add Category' }));
    fireEvent.change(nameBox(), { target: { value: 'Parks' } });
    fireEvent.change(screen.getByLabelText(/Category Banner Image/), { target: { files: [new File(['x'], 'a.png', { type: 'image/png' })] } });
    mockApi.mockImplementation(async (path) => {
      if (path.endsWith('/image')) throw new Error('Image is too large');
      return { ...NEWS, id: 7, name: 'Parks' };
    });
    fireEvent.click(screen.getByRole('button', { name: 'Add Category' }));
    expect(await screen.findByText(/category was saved, but its image was not uploaded: Image is too large/)).toBeInTheDocument();
    mockApi.mockResolvedValue({ ...NEWS, id: 7, name: 'Parks' });
    fireEvent.click(await screen.findByRole('button', { name: 'Save Category' }));
    await screen.findByRole('button', { name: '+ Add Category' });
    expect(mockApi.mock.calls.map(([path, { method }]) => `${method} ${path}`)).toEqual([
      'POST /api/blog/categories', 'POST /api/blog/categories/7/image', 'PATCH /api/blog/categories/7', 'POST /api/blog/categories/7/image',
    ]);
  });

  it('deletes a category, which the server asks about', async () => {
    mockApi.mockResolvedValue({});
    render(<BlogCategoriesTab categories={[NEWS]} />);
    fireEvent.click(rowAction('Delete category City News'));
    await waitFor(() => expect(refresh).toHaveBeenCalledWith('/api/blog'));
    expect(mockApi).toHaveBeenCalledWith('/api/blog/categories/2', { method: 'DELETE' });
  });
});

describe('BlogCommentsTab', () => {
  const props = () => ({
    commentData: { items: [COMMENT], counts: { pending: 1 } }, commentFilter: 'pending',
    setCommentFilter: vi.fn(), STATUS_BADGE: BADGES, onRetry: vi.fn(),
  });

  it('approves a comment and reloads the queue', async () => {
    mockApi.mockResolvedValue({});
    const given = props();
    render(<BlogCommentsTab {...given} />);
    fireEvent.click(screen.getByRole('button', { name: 'Approve comment by Ann' }));
    await waitFor(() => expect(refresh).toHaveBeenCalledWith('/api/blog'));
    expect(mockApi).toHaveBeenCalledWith('/api/blog/comments/8', { method: 'PATCH', body: '{"status":"approved"}' });
  });

  it('filters by status', () => {
    const given = props();
    render(<BlogCommentsTab {...given} />);
    expect(screen.getByRole('button', { name: 'Pending (1)' })).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(screen.getByRole('button', { name: 'Rejected (0)' }));
    expect(given.setCommentFilter).toHaveBeenCalledWith('rejected');
  });

  it('offers to reload comments that failed to load', () => {
    const given = props();
    render(<BlogCommentsTab {...given} commentsError="Server busy" />);
    expect(screen.getByRole('alert')).toHaveTextContent('Comments could not be loaded: Server busy');
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    expect(given.onRetry).toHaveBeenCalled();
  });
});

describe('BlogSettingsTab', () => {
  const SETTINGS = { home_blog_enabled: true, home_blog_count: 3, home_blog_style: 'cards', home_blog_position: 'below_services', home_blog_heading: '' };
  let save;
  const show = (settings) => {
    mockApi.mockImplementation((path, opts) => {
      if (opts?.method === 'PUT') return save(JSON.parse(opts.body));
      return Promise.resolve(path === '/api/branding' ? { ...SETTINGS, ...settings } : []);
    });
    render(<BlogSettingsTab />);
  };
  const saveButton = () => screen.findByRole('button', { name: 'Save Display Settings' });

  it('saves the main page display settings', async () => {
    save = vi.fn(async (body) => ({ ...body, home_blog_heading: 'News' }));
    show();
    await saveButton();
    fireEvent.change(screen.getByRole('combobox', { name: 'Display Style' }), { target: { value: 'full' } });
    fireEvent.change(screen.getByLabelText('Section Heading (optional)'), { target: { value: ' news ' } });
    fireEvent.click(await saveButton());
    await waitFor(() => expect(save).toHaveBeenCalledWith({ ...SETTINGS, home_blog_style: 'full', home_blog_heading: 'news' }));
    // As the server tidied it.
    await waitFor(() => expect(screen.getByLabelText('Section Heading (optional)')).toHaveValue('News'));
    expect(await screen.findByRole('button', { name: 'Save Notification Routing' })).toBeInTheDocument();
  });

  it('keeps what was typed when the save is refused', async () => {
    save = vi.fn(async () => { throw new Error('Not allowed'); });
    show();
    await saveButton();
    fireEvent.change(screen.getByLabelText('Section Heading (optional)'), { target: { value: 'News' } });
    fireEvent.click(await saveButton());
    expect(await screen.findByRole('alert')).toHaveTextContent('Not allowed');
    expect(screen.getByLabelText('Section Heading (optional)')).toHaveValue('News');
  });

  it('offers nothing to save until the settings are here', async () => {
    mockApi.mockImplementation((path) => (path === '/api/branding' ? new Promise(() => {}) : Promise.resolve([])));
    render(<BlogSettingsTab />);
    expect(await screen.findByRole('button', { name: 'Save Notification Routing' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Save Display Settings' })).not.toBeInTheDocument();
  });

  it('hides the display choices while the feed is off', async () => {
    show({ home_blog_enabled: false });
    await saveButton();
    expect(screen.queryByRole('combobox', { name: 'Display Style' })).not.toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Save Notification Routing' })).toBeInTheDocument();
  });
});
