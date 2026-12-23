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

export const PAGE_SIZE = 200;

export const NOTICE_TABS = ['list', 'create', 'notifications'];

export const NOTICE_CATEGORIES = [
  { value: 'news', label: 'City News' },
  { value: 'public_notice', label: 'Public Notice' },
  { value: 'bid', label: 'Bid / RFP' },
  { value: 'job', label: 'Job Opening' },
];

export const CATEGORY_LABELS = Object.fromEntries(NOTICE_CATEGORIES.map((c) => [c.value, c.label]));

export const EMPTY_FORM = {
  title: '',
  category: 'news',
  summary: '',
  body: '',
  department: '',
  contact_info: '',
  attachment_url: '',
  attachment_alt: '',
  deadline_at: '',
  expires_at: '',
  is_pinned: false,
  is_published: true,
};

export const noticeToForm = (n) => ({
  title: n.title || '',
  category: n.category || 'news',
  summary: n.summary || '',
  body: n.body || '',
  department: n.department || '',
  contact_info: n.contact_info || '',
  attachment_url: n.attachment_url || '',
  attachment_alt: n.attachment_alt || '',
  deadline_at: n.deadline_at || '',
  expires_at: n.expires_at || '',
  is_pinned: Boolean(n.is_pinned),
  is_published: Boolean(n.is_published),
});

export const IMAGE_FILE_RE = /\.(png|jpe?g|webp|gif)$/i;

/** Let the server's "add an image description" refusal mark the description field. */
export function markDescriptionError(err) {
  if (!/image description/i.test(err?.message || '')) return err;
  return Object.assign(new Error(err.message), { detail: [{ loc: ['body', 'attachment_alt'], msg: err.message }] });
}

export const NOTICE_NOTIFICATION_EVENTS = [
  {
    key: 'notices_responses',
    label: 'New Job Application or Bid Plan-Holder Response',
    description: 'Triggered when a resident or vendor submits an application or bid plan-holder registration.',
  },
  {
    key: 'notices_published',
    label: 'New Public Notice / News / Bid Published',
    description: 'Sent to configured staff recipients whenever a published notice, news post, bid, or job is created.',
  },
];
