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

import type {
  BlogCommentQueueOut,
  BlogPostOut,
  PublicBlogCategoryOut,
  PublicBlogCommentOut,
  PublicBlogPostOut,
  PublicBlogPostPageOut,
  QueuedBlogCommentOut,
} from '../../../core/apiTypes/index.js';

/** The shapes of the blog's API data and of the forms that edit it. */

export type BlogCategory = PublicBlogCategoryOut;

export type BlogPost = BlogPostOut;

/** A post as readers get it. Staff who read the site get their own. */
export type ReadPost = PublicBlogPostOut | BlogPost;

export type PublicComment = PublicBlogCommentOut;

/** A comment as the moderation queue lists it. */
export type QueuedComment = QueuedBlogCommentOut;

export type CommentQueue = BlogCommentQueueOut;

/** An article with its approved comments. */
export type PostDetail = PublicBlogPostPageOut;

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
  /** That post as the server sent it. */
  loaded?: ReadPost;
}

export interface CategoryModalForm {
  id: number;
  name: string;
  description: string;
  header_text: string;
  comment_policy: string;
  rss_policy: string;
  /** The same fields as they were when the dialog opened. */
  original?: CategoryModalForm;
}

/** Sets, changes or closes the draft of an open dialog. */
export type ModalSetter<T> = (next: T | null | ((draft: T) => T)) => void;

/** Switches the tab of the Blog screen. */
export type SetTab = (tab: string, options?: { skipUrl?: boolean }) => void;
