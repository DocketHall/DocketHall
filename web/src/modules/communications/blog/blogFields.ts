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

import { toDatetimeLocalValue } from '../../../core/formFields.js';
import type { CSSProperties } from 'react';
import type { BlogCategory, BlogPost, CategoryForm, PostForm } from './types.js';
export const BLOG_TABS = ['posts', 'categories', 'comments', 'settings'];

export const COMMENT_POLICY_OPTIONS = [
  { value: 'moderated', label: 'Moderated (requires approval)' },
  { value: 'open', label: 'Unmoderated (publish immediately)' },
  { value: 'disabled', label: 'No comments' },
];

export const RSS_POLICY_OPTIONS = [
  { value: 'always_ask', label: 'Always ask per post' },
  { value: 'include', label: 'Always include in RSS' },
  { value: 'exclude', label: 'Exclude from RSS' },
];

export const POLICY_LABELS: Record<string, string> = {
  moderated: 'Moderated',
  open: 'Unmoderated',
  disabled: 'No comments',
  always_ask: 'Ask per post',
  include: 'Included',
  exclude: 'Excluded',
  inherit: 'Inherit category default',
};

export const STATUS_BADGE: Record<string, { cls: string; label: string; style?: CSSProperties }> = {
  published: { cls: 'active', label: 'Published' },
  draft: { cls: 'draft', label: 'Draft' },
  scheduled: { cls: '', style: { background: 'var(--cd-blue-50)', color: 'var(--cd-blue-700)' }, label: 'Scheduled' },
  expired: { cls: 'disabled', label: 'Expired' },
  pending: { cls: '', style: { background: 'var(--cd-amber-100)', color: 'var(--cd-amber-800)' }, label: 'Pending' },
  approved: { cls: 'active', label: 'Approved' },
  rejected: { cls: 'disabled', label: 'Rejected' },
};

export const EMPTY_CATEGORY: CategoryForm = {
  name: '',
  description: '',
  header_text: '',
  comment_policy: 'moderated',
  allow_subscriptions: true,
  rss_policy: 'always_ask',
  show_on_home: true,
  sort_order: 0,
  is_public: true,
};

export const EMPTY_POST: PostForm = {
  category_id: '',
  title: '',
  author_name: '',
  lead_in: '',
  body: '',
  tags_text: '',
  publish_at: '',
  expires_at: '',
  is_featured: false,
  is_published: true,
  include_in_rss: true,
  comment_policy_override: 'inherit',
  notify_subscribers: true,
  image_mode: '',
  image_alt: '',
};

export const BLOG_NOTIFICATION_EVENTS = [
  {
    key: 'blog_published',
    label: 'Blog Post Published',
    description: 'Sent to configured staff recipients whenever a blog article goes live.',
  },
  {
    key: 'blog_comment_pending',
    label: 'Resident Comment Awaiting Moderation',
    description: 'Sent to configured staff recipients when a resident submits a moderated comment.',
  },
];

export function postToForm(p: BlogPost): PostForm {
  return {
    category_id: String(p.category_id),
    title: p.title || '',
    author_name: p.author_name || '',
    lead_in: p.lead_in || '',
    body: p.body || '',
    tags_text: Array.isArray(p.tags) ? p.tags.join(', ') : '',
    publish_at: toDatetimeLocalValue(p.publish_at),
    expires_at: p.expires_at || '',
    is_featured: Boolean(p.is_featured),
    is_published: Boolean(p.is_published),
    include_in_rss: Boolean(p.include_in_rss),
    comment_policy_override: p.comment_policy_override || 'inherit',
    // A draft starts ticked, as a new post does. Once published, ticking it would send the email again.
    notify_subscribers: p.is_published ? Boolean(p.notify_on_publish) : true,
    image_mode: p.image_decorative ? 'decorative' : (p.image_alt ? 'describe' : ''),
    image_alt: p.image_alt || '',
  };
}

export function postPayload(form: PostForm) {
  return {
      image_alt: form.image_mode === 'describe' ? form.image_alt.trim() : '',
      image_decorative: form.image_mode === 'decorative',
    category_id: Number(form.category_id),
    title: form.title.trim(),
    author_name: form.author_name.trim(),
    lead_in: form.lead_in.trim(),
    body: form.body.trim(),
    tags: form.tags_text,
    publish_at: form.publish_at ? new Date(form.publish_at).toISOString() : null,
    expires_at: form.expires_at || null,
    is_featured: Boolean(form.is_featured),
    is_published: Boolean(form.is_published),
    include_in_rss: Boolean(form.include_in_rss),
    comment_policy_override: form.comment_policy_override || 'inherit',
    notify_subscribers: Boolean(form.notify_subscribers && form.is_published),
  };
}

/** Whether saving emails the blog's subscribers, or sets it up for later, when that was not already so. */
export function startsEmailing(form: PostForm, category: BlogCategory | undefined, original: BlogPost | null) {
  const { is_published, notify_subscribers, publish_at } = postPayload(form);
  if (!is_published || !notify_subscribers || !category?.allow_subscriptions || !category.is_public) return false;
  if (!original?.is_published || !original.notify_on_publish) return true;
  return publish_at !== postPayload(postToForm(original)).publish_at;
}

export function categoryToForm(c: BlogCategory): CategoryForm {
  return {
    name: c.name || '',
    description: c.description || '',
    header_text: c.header_text || '',
    comment_policy: c.comment_policy || 'moderated',
    allow_subscriptions: Boolean(c.allow_subscriptions),
    rss_policy: c.rss_policy || 'always_ask',
    show_on_home: Boolean(c.show_on_home),
    sort_order: Number(c.sort_order) || 0,
    is_public: Boolean(c.is_public),
  };
}

export function categoryPayload(form: CategoryForm) {
  return {
    ...form,
    name: form.name.trim(),
    description: form.description.trim(),
    header_text: form.header_text.trim(),
    sort_order: Number(form.sort_order) || 0,
  };
}

export const ITEM_PATH_RE = /^\/app\/blog-manage\/(posts|categories)\/(\d+)$/;
