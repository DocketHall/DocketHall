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
    const onPage = { ignore: 'script, style, [id^="cd-announcer-"], [id^="cd-announcer-"] *' };
    fireEvent.change(await screen.findByLabelText('Your Name (required)'), { target: { value: 'Pat' } });
    fireEvent.change(screen.getByLabelText('Comment (required)'), { target: { value: 'Hello' } });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Comment' }));
    expect(await screen.findByText('Thank you. Staff will review your comment.', onPage)).toBeInTheDocument();
    await waitFor(() => expect(calls().filter((c) => c.url.includes('/public/posts/post-1') && c.method === 'GET')).toHaveLength(2));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Submit Comment' })).toBeEnabled());
    expect(screen.getByText('Thank you. Staff will review your comment.', onPage)).toBeInTheDocument();
  });

  it('keeps a refused comment, and the name for the next one', async () => {
    let refuse = true;
    routes = (url, opts) => {
      if (opts?.method === 'POST') return refuse ? reply({ detail: 'Too many comments' }, 429) : reply({ message: 'Thank you.' });
      if (url.includes('/public/posts/')) return reply({ post: post(1), comments: [] });
      return reply({ categories: [category], posts: [post(1)], tags: [] });
    };
    const at = (me) => <BlogPublicTab initialPostSlug="post-1" me={me} />;
    const { rerender } = render(at(null));
    fireEvent.change(await screen.findByLabelText('Your Name (required)'), { target: { value: 'Pat' } });
    fireEvent.change(screen.getByLabelText('Comment (required)'), { target: { value: 'Hello ' } });
    // Who is signed in is known late: only the empty box is filled in.
    rerender(at({ first_name: 'Patricia', email: 'pat@example.com', permissions: [] }));
    expect(screen.getByLabelText('Your Name (required)')).toHaveValue('Pat');
    expect(screen.getByLabelText(/^Email/)).toHaveValue('pat@example.com');
    fireEvent.click(screen.getByRole('button', { name: 'Submit Comment' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Too many comments');
    expect(screen.getByLabelText('Comment (required)')).toHaveValue('Hello ');

    refuse = false;
    fireEvent.click(screen.getByRole('button', { name: 'Submit Comment' }));
    await waitFor(() => expect(screen.getByLabelText('Comment (required)')).toHaveValue(''));
    expect(calls().filter((c) => c.method === 'POST')[1].body).toEqual({ author_name: 'Pat', author_email: 'pat@example.com', body: 'Hello', website: '' });
    expect(screen.getByLabelText('Your Name (required)')).toHaveValue('Pat');
  });

  it('keeps the address when the confirmation email could not be sent', async () => {
    let sent = false;
    routes = (url, opts) => (opts?.method === 'POST'
      ? reply({ message: sent ? 'Check your inbox' : 'The email could not be sent', email_sent: sent })
      : reply({ categories: [], posts: [], tags: [] }));
    render(<BlogPublicTab />);
    fireEvent.click(await screen.findByRole('button', { name: 'Subscribe by Email' }));
    const email = screen.getByLabelText('Enter your email for new blog post alerts (required)');
    fireEvent.change(email, { target: { value: 'pat@example.com' } });
    fireEvent.click(screen.getByRole('button', { name: 'Subscribe' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('The email could not be sent');
    expect(email).toHaveValue('pat@example.com');
    sent = true;
    fireEvent.click(screen.getByRole('button', { name: 'Subscribe' }));
    expect(await screen.findByRole('heading', { name: 'Check your inbox' })).toBeInTheDocument();
    expect(email).toHaveValue('');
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
    fireEvent.change(screen.getByLabelText('Post Title (required)'), { target: { value: 'New title' } });
    fireEvent.submit(screen.getByLabelText('Post Title (required)').closest('form'));
    await waitFor(() => expect(calls().filter((c) => c.method === 'PATCH')).toHaveLength(1));
    expect(calls().find((c) => c.method === 'PATCH').body).toEqual({ title: 'New title' });
    await waitFor(() => expect(screen.queryByLabelText('Post Title (required)')).toBeNull());

    fireEvent.click(await screen.findByRole('button', { name: 'Edit: Post 3' }));
    fireEvent.click(screen.getByLabelText('Publish Now Instead of on Schedule'));
    fireEvent.submit(screen.getByLabelText('Post Title (required)').closest('form'));
    await waitFor(() => expect(calls().filter((c) => c.method === 'PATCH')).toHaveLength(2));
    expect(calls().filter((c) => c.method === 'PATCH')[1].body).toEqual({ is_published: true, publish_at: null });
  });

  it('adds a post on the page itself, and keeps it open when that is refused', async () => {
    let refuse = true;
    routes = (url, opts) => {
      if (opts?.method) return refuse ? reply({ detail: 'Not allowed' }, 400) : reply(post(9));
      if (url.startsWith('/api/blog/categories')) return reply([category]);
      return reply(url.startsWith('/api/blog/posts') ? [] : { categories: [category], posts: [], tags: [] });
    };
    render(<BlogPublicTab me={manager} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Live Edit: OFF' }));
    fireEvent.click(await screen.findByRole('button', { name: '+ New Blog Post' }));
    await waitFor(() => expect(screen.getByLabelText('Category (required)')).toHaveValue('1'));
    fireEvent.change(screen.getByLabelText('Post Title (required)'), { target: { value: 'Parade' } });
    fireEvent.change(screen.getByLabelText('Full Post Content'), { target: { value: 'At noon' } });
    fireEvent.click(screen.getByLabelText('Publish Immediately'));
    fireEvent.click(screen.getByRole('button', { name: 'Save Post' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Not allowed');
    expect(screen.getByLabelText('Full Post Content')).toHaveValue('At noon');

    refuse = false;
    fireEvent.click(screen.getByRole('button', { name: 'Save Post' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(calls().filter((c) => c.method === 'POST')[1].body).toEqual({
      category_id: 1, title: 'Parade', author_name: 'ed', lead_in: '', body: 'At noon', tags: '',
      is_featured: false, is_published: false, include_in_rss: true, notify_subscribers: false,
    });
  });

  it('saves only what was changed in the text of a category', async () => {
    routes = (url, opts) => {
      if (opts?.method) return reply(category);
      if (url.startsWith('/api/blog/categories')) return reply([category]);
      return reply(url.startsWith('/api/blog/posts') ? [post(1)] : { categories: [category], posts: [post(1)], tags: [] });
    };
    render(<BlogPublicTab me={manager} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Live Edit: OFF' }));
    fireEvent.click(await screen.findByRole('button', { name: /^News/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Category & Custom Text' }));
    fireEvent.change(screen.getByLabelText('Custom Header Text on Category Page'), { target: { value: 'Hello ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Category Text' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(calls().find((c) => c.method === 'PATCH')).toMatchObject({ url: '/api/blog/categories/1', body: { header_text: 'Hello' } });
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
