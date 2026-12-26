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

import React, { useState } from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { reply, stubFetch } from '../../../../test/fetch.js';
import BlogPublicTab from '../BlogPublicTab.jsx';

describe('BlogPublicTab', () => {
  const category = { id: 1, name: 'News', slug: 'news', published_count: 2, post_count: 2 };
  const post = (id, over = {}) => ({
    id, slug: `post-${id}`, title: `Post ${id}`, category_id: 1, category_slug: 'news', category_name: 'News', body: 'Body', tags: [],
    is_published: true, computed_status: 'published', publish_at: '2026-01-01T00:00:00Z', effective_comment_policy: 'moderated',
    approved_comment_count: 0, ...over,
  });
  const manager = { username: 'ed', permissions: ['blog.manage'] };
  let routes;
  const calls = () => fetch.mock.calls.map(([url, opts]) => ({ url, method: opts?.method || 'GET', body: opts?.body ? JSON.parse(opts.body) : null }));

  beforeEach(() => {
    routes = () => reply({ categories: [category], posts: [post(1)], tags: [], has_more: false });
    vi.stubGlobal('fetch', vi.fn(async (url, opts) => routes(url, opts)));
  });

  afterEach(() => vi.unstubAllGlobals());

  it('keeps the moderation notice after a comment is sent', async () => {
    routes = (url, opts) => {
      if (opts?.method === 'POST') return reply({ message: 'Thank you. Staff will review your comment.' });
      if (url.includes('/public/posts/')) return reply({ post: post(1), comments: [] });
      return reply({ categories: [category], posts: [post(1)], tags: [] });
    };
    render(<BlogPublicTab initialPostSlug="post-1" />);
    // announce() copies the message into a screen reader region 50ms later; look only at the page.
    const onPage = { ignore: 'script, style, [id^="cd-announcer-"]' };
    fireEvent.change(await screen.findByLabelText('Your Name *'), { target: { value: 'Pat' } });
    fireEvent.change(screen.getByLabelText('Comment *'), { target: { value: 'Hello' } });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Comment' }));
    expect(await screen.findByText('Thank you. Staff will review your comment.', onPage)).toBeInTheDocument();
    await waitFor(() => expect(calls().filter((c) => c.url.includes('/public/posts/post-1') && c.method === 'GET')).toHaveLength(2));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Submit Comment' })).toBeEnabled());
    expect(screen.getByText('Thank you. Staff will review your comment.', onPage)).toBeInTheDocument();
  });

  it('shows validation errors as text', async () => {
    routes = (url, opts) => (opts?.method === 'POST'
      ? reply({ detail: [{ msg: 'Value error, Enter a valid email address' }] }, 422)
      : reply({ categories: [], posts: [], tags: [] }));
    render(<BlogPublicTab />);
    fireEvent.click(await screen.findByRole('button', { name: 'Subscribe by Email' }));
    fireEvent.change(screen.getByLabelText('Enter your email for new blog post alerts (required)'), { target: { value: 'a@b' } });
    fireEvent.click(screen.getByRole('button', { name: 'Subscribe' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter a valid email address');
  });

  it('offers a retry when posts cannot be loaded', async () => {
    const good = routes;
    routes = () => reply({ detail: 'Down' }, 500);
    render(<BlogPublicTab />);
    const alert = await screen.findByRole('alert');
    expect(screen.queryByText(/No published blog posts/)).toBeNull();
    routes = good;
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('Post 1')).toBeInTheDocument();
  });

  it('loads older posts', async () => {
    routes = (url) => reply({
      categories: [category], tags: [], posts: [url.includes('offset=1') ? post(2) : post(1)], has_more: !url.includes('offset=1'),
    });
    render(<BlogPublicTab />);
    fireEvent.click(await screen.findByRole('button', { name: 'Load Older Posts' }));
    expect(await screen.findByText('Post 2')).toBeInTheDocument();
    expect(screen.getByText('Post 1')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Load Older Posts' })).toBeNull();
  });

  it('publishes a scheduled post now, and keeps the schedule when only the title changes', async () => {
    const scheduled = post(3, { computed_status: 'scheduled', publish_at: '2099-01-01T00:00:00Z' });
    routes = (url, opts) => {
      if (opts?.method) return reply(scheduled);
      if (url.startsWith('/api/blog/categories')) return reply([category]);
      if (url.startsWith('/api/blog/posts')) return reply([scheduled]);
      return reply({ categories: [category], posts: [], tags: [] });
    };
    render(<BlogPublicTab me={manager} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Live Edit: OFF' }));

    fireEvent.click(await screen.findByRole('button', { name: 'Edit: Post 3' }));
    fireEvent.change(screen.getByLabelText('Post Title *'), { target: { value: 'New title' } });
    fireEvent.submit(screen.getByLabelText('Post Title *').closest('form'));
    await waitFor(() => expect(calls().filter((c) => c.method === 'PATCH')).toHaveLength(1));
    expect(calls().find((c) => c.method === 'PATCH').body).toEqual({ title: 'New title' });
    await waitFor(() => expect(screen.queryByLabelText('Post Title *')).toBeNull());

    fireEvent.click(await screen.findByRole('button', { name: 'Edit: Post 3' }));
    fireEvent.click(screen.getByLabelText('Publish Now Instead of on Schedule'));
    fireEvent.submit(screen.getByLabelText('Post Title *').closest('form'));
    await waitFor(() => expect(calls().filter((c) => c.method === 'PATCH')).toHaveLength(2));
    expect(calls().filter((c) => c.method === 'PATCH')[1].body).toEqual({ is_published: true, publish_at: null });
  });

  it('asks before a new post emails subscribers', async () => {
    routes = (url) => {
      if (url.startsWith('/api/blog/recipients')) return reply({ recipients: 3 });
      if (url.startsWith('/api/blog/categories')) return reply([category]);
      if (url.startsWith('/api/blog/posts')) return reply([]);
      return reply({ categories: [category], posts: [], tags: [] });
    };
    const confirm = vi.fn(() => false);
    vi.stubGlobal('confirm', confirm);
    render(<BlogPublicTab me={manager} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Live Edit: OFF' }));
    fireEvent.click(await screen.findByRole('button', { name: /New Blog Post/ }));
    fireEvent.change(screen.getByLabelText('Post Title *'), { target: { value: 'Parade' } });
    fireEvent.submit(screen.getByLabelText('Post Title *').closest('form'));
    await waitFor(() => expect(confirm).toHaveBeenCalledTimes(1));
    expect(calls().filter((c) => c.method === 'POST')).toHaveLength(0);
    confirm.mockReturnValue(true);
    await waitFor(() => expect(screen.getByLabelText('Post Title *').closest('form').querySelector('[type=submit]')).toBeEnabled());
    fireEvent.submit(screen.getByLabelText('Post Title *').closest('form'));
    await waitFor(() => expect(calls().filter((c) => c.method === 'POST')).toHaveLength(1));
  });
});

describe('focus', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
    document.title = '';
  });

  it('moves focus to a blog post and back to the button that opened it', async () => {
    const post = { id: 2, slug: 'spring', title: 'Spring cleanup', body: 'Text', tags: [], effective_comment_policy: 'disabled', computed_status: 'published' };
    stubFetch({
      '/api/blog/public': { posts: [post], categories: [], tags: [] },
      '/api/blog/public/posts/spring': { post, comments: [] },
    });
    function Routed() {
      const [slug, setSlug] = useState('');
      return <BlogPublicTab initialPostSlug={slug} onSlugChange={setSlug} />;
    }
    render(<Routed />);
    const open = await screen.findByRole('button', { name: 'Read Full Post: Spring cleanup' });
    open.focus();
    fireEvent.click(open);
    await screen.findByRole('button', { name: /Back to All Posts/ });
    await screen.findByText('Copy Link');
    await waitFor(() => expect(screen.queryByText('Loading article…')).not.toBeInTheDocument());
    const heading = screen.getByRole('heading', { name: 'Spring cleanup' });
    await waitFor(() => expect(heading).toHaveFocus());
    expect(document.title).toContain('Spring cleanup');
    fireEvent.click(screen.getByRole('button', { name: /Back to All Posts/ }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Read Full Post: Spring cleanup' })).toHaveFocus());
  });
});
