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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { NotConfirmed } from '../../../../core/api.js';
import { ConfirmDialogHost } from '../../../../core/ConfirmDialog.jsx';
import { ToastProvider } from '../../../../core/toast.jsx';
import BlogManagePage from '../BlogManagePage.jsx';
import { findRowAction } from '../../../../test/rowMenu.js';
import { refresh } from '../../../../core/loaded.js';

const mockApi = vi.fn();
vi.mock('../../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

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

function show(at = '') {
  if (at) history.replaceState(null, '', `/app/blog-manage${at}`);
  return render(<ToastProvider><BlogManagePage /><ConfirmDialogHost /></ToastProvider>);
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
        return opts.method === 'DELETE' ? {} : post;
      }
      if (path === '/api/blog/categories') return [category];
      if (path.startsWith('/api/blog/posts')) {
        if (postsFail) throw new Error('Server unavailable');
        return listed;
      }
      if (path.startsWith('/api/blog/comments')) return { items: [comment], counts: { pending: 1 } };
      return {};
    });
  });

  it('takes a post off the public site at once, because Publish puts it back', async () => {
    show();
    fireEvent.click(await findRowAction('Unpublish post Trail update'));
    await waitFor(() => expect(writes().map(([, o]) => JSON.parse(o.body))).toEqual([{ is_published: false }]));
  });

  it('says which tags the server had sent, not the text that the form makes of them', async () => {
    show();
    fireEvent.click(await findRowAction('Edit post Trail update'));
    fireEvent.change(await screen.findByLabelText(/^Tags/), { target: { value: 'Parks, Water' } });
    fireEvent.submit(screen.getByLabelText(/^Tags/).closest('form'));
    await waitFor(() => expect(writes()).toHaveLength(1));
    const [[, sent]] = writes();
    expect(JSON.parse(sent.body)).toEqual({ tags: 'Parks, Water' });
    expect(sent.opened.tags).toEqual(['Parks']);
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
    show();
    await screen.findByRole('heading', { name: 'Edit Blog Post' });
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(location.pathname).toBe('/app/blog-manage');
    act(() => { void refresh(); });
    await waitFor(() => expect(mockApi.mock.calls.filter(([p]) => p.startsWith('/api/blog/posts?')).length).toBeGreaterThan(1));
    expect(screen.getByRole('button', { name: '+ New Post' })).toBeInTheDocument();
  });

  it('does not create a second post when a failed image is retried', async () => {
    imageFails = true;
    listed = [post, { ...post, id: 6, slug: 'pool', title: 'Pool hours' }];
    show();
    await screen.findByRole('button', { name: 'Edit post Trail update' });
    fireEvent.click(screen.getByRole('button', { name: '+ New Post' }));
    fireEvent.change(screen.getByLabelText('Post Title (required)'), { target: { value: 'Trail update' } });
    fireEvent.change(screen.getByLabelText(/Featured Cover Image/), { target: { files: [new File(['x'], 'a.png', { type: 'image/png' })] } });
    fireEvent.click(screen.getByRole('radio', { name: 'Decorative (adds no information)' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save & Publish Post' }));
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

  it.each([['scheduled', true], ['published', false]])('lets staff choose about the email until the post is out (%s)', async (computed_status, offered) => {
    listed = [{ ...post, computed_status }];
    show();
    fireEvent.click(await findRowAction('Edit post Trail update'));
    await screen.findByRole('button', { name: 'Save Changes' });
    expect(Boolean(screen.queryByLabelText('Notify Blog Subscribers When Published'))).toBe(offered);
  });

  it('keeps the form when staff decide not to publish', async () => {
    show();
    await screen.findByRole('button', { name: 'Edit post Trail update' });
    fireEvent.click(screen.getByRole('button', { name: '+ New Post' }));
    fireEvent.change(screen.getByLabelText('Post Title (required)'), { target: { value: 'Parade' } });
    mockApi.mockRejectedValueOnce(new NotConfirmed());
    fireEvent.click(screen.getByRole('button', { name: 'Save & Publish Post' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Save & Publish Post' })).toBeEnabled());
    expect(screen.getByLabelText('Post Title (required)')).toHaveValue('Parade');
    expect(screen.queryByText(/Nothing was changed/)).toBeNull();
  });

  it('keeps the text of a post, and the picture chosen for it, when the save is refused', async () => {
    show('/posts/5');
    await screen.findByRole('heading', { name: 'Edit Blog Post' });
    await waitFor(() => expect(document.title).toContain('Editing: Trail update'));
    fireEvent.change(screen.getByLabelText(/^Full Post Content/), { target: { value: 'New text' } });
    fireEvent.change(screen.getByLabelText(/Featured Cover Image/), { target: { files: [new File(['x'], 'a.png', { type: 'image/png' })] } });
    fireEvent.click(screen.getByRole('radio', { name: 'Describe this image' }));
    fireEvent.change(screen.getByLabelText('Image description (required)'), { target: { value: 'A trail' } });
    mockApi.mockRejectedValueOnce(new Error('Not allowed'));
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Not allowed');
    expect(screen.getByLabelText(/^Full Post Content/)).toHaveValue('New text');
    expect(screen.getByLabelText('Image description (required)')).toHaveValue('A trail');

    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    await screen.findByRole('button', { name: '+ New Post' });
    const [, [, patch], [path, upload]] = writes();
    expect(JSON.parse(patch.body)).toEqual({ body: 'New text', image_alt: 'A trail' });
    expect(path).toBe('/api/blog/posts/5/image');
    expect(upload.body.get('image_alt')).toBe('A trail');
    expect(upload.body.get('file').name).toBe('a.png');
  });

  it('closes the editor of a post that is deleted', async () => {
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'Edit post Trail update' }));
    const remove = await findRowAction('Delete post Trail update');
    listed = [];
    fireEvent.click(remove);
    expect(await screen.findByRole('button', { name: '+ New Post' })).toBeInTheDocument();
    expect(location.pathname).toBe('/app/blog-manage');
  });

  it('says that a category needs a name', async () => {
    show('/categories');
    fireEvent.click(await screen.findByRole('button', { name: '+ Add Category' }));
    fireEvent.change(screen.getByLabelText('Blog Category Name (required)'), { target: { value: '  ' } });
    fireEvent.submit(screen.getByLabelText('Blog Category Name (required)').closest('form'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Type a name for the category.');
    expect(writes()).toHaveLength(0);
  });

  it('drops the message about one post when another is opened', async () => {
    imageFails = true;
    listed = [post, { ...post, id: 6, slug: 'pool', title: 'Pool hours' }];
    show();
    await screen.findByRole('button', { name: 'Edit post Trail update' });
    fireEvent.click(screen.getByRole('button', { name: '+ New Post' }));
    fireEvent.change(screen.getByLabelText('Post Title (required)'), { target: { value: 'Trail update' } });
    fireEvent.change(screen.getByLabelText(/Featured Cover Image/), { target: { files: [new File(['x'], 'a.png', { type: 'image/png' })] } });
    fireEvent.click(screen.getByRole('radio', { name: 'Decorative (adds no information)' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save & Publish Post' }));
    await screen.findByText(/image was not uploaded/);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit post Pool hours' }));
    // The picture is still waiting to be sent.
    fireEvent.click(await screen.findByRole('button', { name: 'Discard changes' }));
    await waitFor(() => expect(screen.getByLabelText('Post Title (required)')).toHaveValue('Pool hours'));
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

  it('deletes a comment, which the server asks about', async () => {
    show('/comments');
    fireEvent.click(await findRowAction('Delete comment by Pat'));
    await waitFor(() => expect(writes().map(([path, o]) => `${o.method} ${path}`)).toEqual([`DELETE /api/blog/comments/${comment.id}`]));
  });
});
