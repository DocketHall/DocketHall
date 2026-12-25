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

/** The shapes of the blog's API data and of the forms that edit it. */

export interface BlogCategory {
  id: number;
  slug: string;
  name: string;
  description: string;
  header_text: string;
  has_image: boolean;
  image_url: string;
  comment_policy: string;
  allow_subscriptions: boolean;
  rss_policy: string;
  show_on_home: boolean;
  sort_order: number;
  is_public: boolean;
  updated_at: string | null;
  post_count: number;
  published_count: number;
}

export interface BlogPost {
  id: number;
  category_id: number;
  slug: string;
  title: string;
  lead_in: string;
  body: string;
  tags: string[];
  author_name: string;
  has_image: boolean;
  image_url: string;
  image_alt: string;
  image_decorative: boolean;
  is_featured: boolean;
  is_published: boolean;
  publish_at: string | null;
  expires_at: string | null;
  include_in_rss: boolean;
  in_rss: boolean;
  comment_policy_override: string;
  effective_comment_policy: string;
  updated_at: string | null;
  category_slug: string;
  category_name: string;
  computed_status: string;
  approved_comment_count: number;
  /** Sent to staff only, as is the next. */
  pending_comment_count?: number;
  notify_on_publish?: boolean;
}

export interface PublicComment {
  id: number;
  author_name: string;
  body: string;
  created_at: string | null;
}

/** A comment as the moderation queue lists it. */
export interface QueuedComment extends PublicComment {
  author_email: string;
  status: string;
  post_title: string;
  category_name: string;
}

export interface CommentQueue {
  items: QueuedComment[];
  counts: { pending: number; approved: number; rejected: number };
}

/** An article with its approved comments. */
export interface PostDetail {
  post?: BlogPost;
  comments?: PublicComment[];
}

export interface CategoryForm {
  name: string;
  description: string;
  header_text: string;
  comment_policy: string;
  allow_subscriptions: boolean;
  rss_policy: string;
  show_on_home: boolean;
  /** Text while it is typed. */
  sort_order: number | string;
  is_public: boolean;
}

export interface PostForm {
  category_id: string;
  title: string;
  author_name: string;
  lead_in: string;
  body: string;
  tags_text: string;
  publish_at: string;
  expires_at: string;
  is_featured: boolean;
  is_published: boolean;
  include_in_rss: boolean;
  comment_policy_override: string;
  notify_subscribers: boolean;
  image_mode: string;
  image_alt: string;
}

/** What Live Edit on the public page edits of a post. */
export interface PostModalFields {
  category_id: string;
  title: string;
  author_name: string;
  lead_in: string;
  body: string;
  tags_text: string;
  is_featured: boolean;
  is_published: boolean;
  include_in_rss: boolean;
  notify_subscribers: boolean;
}

export interface PostModalForm extends PostModalFields {
  /** Null for a new post. */
  id: number | null;
  goLiveLabel?: string;
  /** What an edited post was opened with. */
  original?: Record<string, unknown>;
}

export interface CategoryModalForm {
  id: number;
  name: string;
  description: string;
  header_text: string;
  comment_policy: string;
  rss_policy: string;
}

/** Sets, changes or closes the draft of an open dialog. */
export type ModalSetter<T> = (next: T | null | ((draft: T) => T)) => void;

/** Switches the tab of the Blog screen. */
export type SetTab = (tab: string, options?: { skipUrl?: boolean }) => void;
