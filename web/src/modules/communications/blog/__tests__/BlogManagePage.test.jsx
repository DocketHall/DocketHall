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
import BlogManagePage from '../BlogManagePage.jsx';
import { findRowAction } from '../../../../test/rowMenu.js';

const mockApi = vi.fn();
vi.mock('../../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const category = { id: 1, name: 'News', slug: 'news', comment_policy: 'moderated', rss_policy: 'always_ask', allow_subscriptions: true, is_public: true };
const post = {
  id: 5, slug: 'trail', title: 'Trail update', category_id: 1, category_name: 'News', body: 'Body', lead_in: '', author_name: '',
  tags: ['Parks'], publish_at: '2030-01-05T15:00:00+00:00', expires_at: '2030-02-01', is_published: true, computed_status: 'scheduled',
  include_in_rss: true, notify_on_publish: true, comment_policy_override: 'inherit', effective_comment_policy: 'moderated',
  approved_comment_count: 0, pending_comment_count: 0,
};
const comment = { id: 9, author_name: 'Pat', body: 'Nice', status: 'pending', post_title: 'Trail update', created_at: '2030-01-01T00:00:00Z' };
let imageFails;
let postsFail;
let listed;
const writes = () => mockApi.mock.calls.filter(([, o]) => o?.method);

function show(props = {}) {
  return render(<ToastProvider><BlogManagePage {...props} /></ToastProvider>);
}

describe('BlogManagePage', () => {
  beforeEach(() => {
    imageFails = false;
    postsFail = false;
    listed = [post];
    window.scrollTo = vi.fn();
    history.replaceState(null, '', '/app/blog-manage');
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts) => {
      if (opts?.method) {
        if (path.endsWith('/image') && imageFails) throw new Error('Image is too large');
        return post;
      }
      if (path === '/api/blog/categories') return [category];
      if (path === '/api/blog/recipients') return { recipients: 3 };
      if (path.startsWith('/api/blog/posts')) {
        if (postsFail) throw new Error('Server unavailable');
        return listed;
      }
      if (path.startsWith('/api/blog/comments')) return { items: [comment], counts: { pending: 1 } };
      return {};
    });
  });

  it('asks before a post is taken off the public site', async () => {
    show();
    fireEvent.click(await findRowAction('Unpublish post Trail update'));
    const dialog = within(await screen.findByRole('dialog', { name: 'Unpublish "Trail update"?' }));
    fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(writes()).toHaveLength(0);
    fireEvent.click(await findRowAction('Unpublish post Trail update'));
    fireEvent.click(await screen.findByRole('button', { name: 'Unpublish' }));
    await waitFor(() => expect(writes().map(([, o]) => JSON.parse(o.body))).toEqual([{ is_published: false }]));
  });

  it('sends only the changed field and leaves the item address after saving', async () => {
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'Edit post Trail update' }));
    expect(location.pathname).toBe('/app/blog-manage/posts/5');
    expect(screen.getByLabelText('Notify Blog Subscribers When Published')).toBeChecked();
    fireEvent.change(screen.getByLabelText('Stop Display Date (optional)'), { target: { value: '' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    await waitFor(() => expect(writes()).toHaveLength(1));
    expect(JSON.parse(writes()[0][1].body)).toEqual({ expires_at: null });
    await waitFor(() => expect(location.pathname).toBe('/app/blog-manage'));
    await screen.findByRole('button', { name: '+ New Post' });
  });

  it('has the subscriber email ticked for a new post', async () => {
    show();
    await screen.findByRole('button', { name: 'Edit post Trail update' });
    fireEvent.click(screen.getByRole('button', { name: '+ New Post' }));
    expect(screen.getByLabelText('Notify Blog Subscribers When Published')).toBeChecked();
  });

  it('opens a linked post once and does not reopen it after Cancel', async () => {
    history.replaceState(null, '', '/app/blog-manage/posts/5');
    show({ initialTab: 'posts', initialItemId: 5 });
    await screen.findByRole('heading', { name: 'Edit Blog Post' });
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(location.pathname).toBe('/app/blog-manage');
    window.dispatchEvent(new CustomEvent('dockethall:ai-action'));
    await waitFor(() => expect(mockApi.mock.calls.filter(([p]) => p.startsWith('/api/blog/posts?')).length).toBeGreaterThan(1));
    expect(screen.getByRole('button', { name: '+ New Post' })).toBeInTheDocument();
  });

  it('does not create a second post when a failed image is retried', async () => {
    imageFails = true;
    show();
    await screen.findByRole('button', { name: 'Edit post Trail update' });
    fireEvent.click(screen.getByRole('button', { name: '+ New Post' }));
    fireEvent.change(screen.getByLabelText('Post Title (required)'), { target: { value: 'Trail update' } });
    fireEvent.change(screen.getByLabelText(/Featured Cover Image/), { target: { files: [new File(['x'], 'a.png', { type: 'image/png' })] } });
    fireEvent.click(screen.getByRole('radio', { name: 'Decorative (adds no information)' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save & Publish Post' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Publish and Email' }));
    expect(await screen.findByText(/image was not uploaded: Image is too large/)).toBeInTheDocument();
    imageFails = false;
    const retry = await screen.findByRole('button', { name: 'Save Changes' });
    // The message stays once the form has turned into the saved post's form.
    expect(screen.getByText(/image was not uploaded: Image is too large/)).toBeInTheDocument();
    fireEvent.click(retry);
    await screen.findByRole('button', { name: '+ New Post' });
    expect(screen.queryByText(/image was not uploaded/)).not.toBeInTheDocument();
    expect(writes().filter(([p, o]) => p === '/api/blog/posts' && o.method === 'POST')).toHaveLength(1);
    expect(writes().filter(([p]) => p === '/api/blog/posts/5/image')).toHaveLength(2);
  });

  it('asks before a new post emails subscribers, and keeps the form when staff go back', async () => {
    show();
    await screen.findByRole('button', { name: 'Edit post Trail update' });
    fireEvent.click(screen.getByRole('button', { name: '+ New Post' }));
    fireEvent.change(screen.getByLabelText('Post Title (required)'), { target: { value: 'Parade' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save & Publish Post' }));
    expect(await screen.findByRole('dialog', { name: 'Email 3 subscribers?' })).toHaveTextContent('signed up for blog posts');
    fireEvent.click(screen.getByRole('button', { name: 'Go Back' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Save & Publish Post' })).toBeEnabled());
    expect(screen.getByLabelText('Post Title (required)')).toHaveValue('Parade');
    expect(writes()).toHaveLength(0);
    fireEvent.click(screen.getByLabelText('Notify Blog Subscribers When Published'));
    fireEvent.click(screen.getByRole('button', { name: 'Save & Publish Post' }));
    await waitFor(() => expect(writes()).toHaveLength(1));
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('asks before the list publishes a draft', async () => {
    listed = [{ ...post, is_published: false, computed_status: 'draft', category_allow_subscriptions: true, category_is_public: true }];
    show();
    fireEvent.click(await findRowAction('Publish post Trail update'));
    fireEvent.click(await screen.findByRole('button', { name: 'Go Back' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(writes()).toHaveLength(0);
    fireEvent.click(await findRowAction('Publish post Trail update'));
    fireEvent.click(await screen.findByRole('button', { name: 'Publish and Email' }));
    await waitFor(() => expect(writes()).toHaveLength(1));
  });

  it('closes the editor of a post that is deleted', async () => {
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'Edit post Trail update' }));
    fireEvent.click(await findRowAction('Delete post Trail update'));
    listed = [];
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Delete' }));
    expect(await screen.findByRole('button', { name: '+ New Post' })).toBeInTheDocument();
    expect(location.pathname).toBe('/app/blog-manage');
  });

  it('says that a category needs a name', async () => {
    show({ initialTab: 'categories' });
    fireEvent.click(await screen.findByRole('button', { name: '+ Add Category' }));
    fireEvent.change(screen.getByLabelText('Blog Category Name (required)'), { target: { value: '  ' } });
    fireEvent.submit(screen.getByLabelText('Blog Category Name (required)').closest('form'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Type a name for the category.');
    expect(writes()).toHaveLength(0);
  });

  it('drops the message about one post when another is opened', async () => {
    imageFails = true;
    show();
    await screen.findByRole('button', { name: 'Edit post Trail update' });
    fireEvent.click(screen.getByRole('button', { name: '+ New Post' }));
    fireEvent.change(screen.getByLabelText('Post Title (required)'), { target: { value: 'Trail update' } });
    fireEvent.change(screen.getByLabelText(/Featured Cover Image/), { target: { files: [new File(['x'], 'a.png', { type: 'image/png' })] } });
    fireEvent.click(screen.getByRole('radio', { name: 'Decorative (adds no information)' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save & Publish Post' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Publish and Email' }));
    await screen.findByText(/image was not uploaded/);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit post Trail update' }));
    expect(screen.queryByText(/image was not uploaded/)).not.toBeInTheDocument();
  });

  it('shows an error with a retry instead of an empty list', async () => {
    postsFail = true;
    show();
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Server unavailable');
    expect(screen.queryByText('No matching blog posts yet.')).toBeNull();
    postsFail = false;
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByRole('button', { name: 'Edit post Trail update' })).toBeInTheDocument();
  });

  it('asks before deleting a comment', async () => {
    show({ initialTab: 'comments' });
    fireEvent.click(await findRowAction('Delete comment by Pat'));
    const dialog = await screen.findByRole('dialog');
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }));
    expect(writes()).toHaveLength(0);
  });
});
