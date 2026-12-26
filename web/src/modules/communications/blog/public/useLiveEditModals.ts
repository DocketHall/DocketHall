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

import { useState, type FormEvent } from 'react';
import type { UserPayload } from '../../../../core/types.js';
import type { BlogCategory, BlogPost, CategoryModalForm, PostModalFields, PostModalForm } from '../types.js';
import { changedFields } from '../../../../core/formFields.js';
import { confirmEmailing } from '../../confirmEmailing.js';
import { jsonReq } from './jsonReq.js';

const postModalPayload = (form: PostModalFields) => ({
  category_id: Number(form.category_id),
  title: form.title.trim(),
  author_name: form.author_name.trim(),
  lead_in: form.lead_in.trim(),
  body: form.body.trim(),
  tags: form.tags_text,
  is_featured: Boolean(form.is_featured),
  is_published: Boolean(form.is_published),
  include_in_rss: Boolean(form.include_in_rss),
  notify_subscribers: Boolean(form.notify_subscribers),
});

interface LiveEditOptions {
  me?: UserPayload | null;
  categories: BlogCategory[];
  activeCategoryObj: BlogCategory | null;
  activePostSlug: string;
  selectPostSlug: (slug: string) => void;
  loadFeed: () => Promise<void>;
  loadPostDetail: () => Promise<void>;
}

export function useLiveEditModals({
  me, categories, activeCategoryObj, activePostSlug, selectPostSlug, loadFeed, loadPostDetail,
}: LiveEditOptions) {
  const [postModal, setPostModal] = useState<PostModalForm | null>(null);
  const [catModal, setCatModal] = useState<CategoryModalForm | null>(null);
  const [modalBusy, setModalBusy] = useState(false);
  const [modalErr, setModalErr] = useState('');

  const openNewPostModal = () => {
    const defaultCat = activeCategoryObj?.id || categories[0]?.id || '';
    setModalErr('');
    setPostModal({
      id: null,
      category_id: String(defaultCat),
      title: '',
      author_name: me?.username || '',
      lead_in: '',
      body: '',
      tags_text: '',
      is_featured: false,
      is_published: true,
      include_in_rss: true,
      notify_subscribers: true,
    });
  };

  const openEditPostModal = (post: BlogPost) => {
    setModalErr('');
    // A scheduled post is not live yet, so the box starts clear; leaving it clear keeps the schedule.
    const scheduled = post.computed_status === 'scheduled';
    const live = Boolean(post.is_published) && !scheduled;
    const goLiveLabel = live ? 'Published' : (scheduled ? 'Publish Now Instead of on Schedule' : 'Publish Immediately');
    const form = {
      id: post.id,
      category_id: String(post.category_id),
      title: post.title || '',
      author_name: post.author_name || '',
      lead_in: post.lead_in || '',
      body: post.body || '',
      tags_text: Array.isArray(post.tags) ? post.tags.join(', ') : '',
      is_featured: Boolean(post.is_featured),
      is_published: live,
      include_in_rss: Boolean(post.include_in_rss),
      notify_subscribers: live || scheduled ? Boolean(post.notify_on_publish) : true,
      goLiveLabel,
    };
    setPostModal({ ...form, original: postModalPayload(form) });
  };

  const savePostModal = async (e: FormEvent) => {
    e.preventDefault();
    if (!postModal || !postModal.title.trim()) return;
    setModalBusy(true);
    setModalErr('');
    try {
      // A new post sends every field, an edit only the changed ones.
      let payload: Record<string, unknown> = postModalPayload(postModal);
      if (postModal.id) {
        payload = changedFields(payload, postModal.original!);
        // No start date means "now"; an older date in the future would keep the post hidden.
        if (payload.is_published) payload.publish_at = null;
      } else if (!payload.is_published) {
        payload.notify_subscribers = false;
      }
      const category = categories.find((c) => c.id === Number(postModal.category_id));
      const emails = postModal.is_published && postModal.notify_subscribers && category?.allow_subscriptions !== false
        && !(postModal.original?.is_published && postModal.original.notify_subscribers);
      if (emails && (await confirmEmailing('blog')) === null) return;
      const saved = postModal.id
        ? await jsonReq(`/api/blog/posts/${postModal.id}`, { method: 'PATCH', body: JSON.stringify(payload) })
        : await jsonReq('/api/blog/posts', { method: 'POST', body: JSON.stringify(payload) });
      setPostModal(null);
      await loadFeed();
      if (activePostSlug && saved?.slug) {
        selectPostSlug(saved.slug);
        await loadPostDetail();
      }
    } catch (err) {
      setModalErr((err as Error /* jsonReq throws nothing else */).message);
    } finally {
      setModalBusy(false);
    }
  };

  const saveCatModal = async (e: FormEvent) => {
    e.preventDefault();
    if (!catModal || !catModal.name.trim()) return;
    setModalBusy(true);
    setModalErr('');
    try {
      await jsonReq(`/api/blog/categories/${catModal.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          name: catModal.name.trim(),
          description: catModal.description.trim(),
          header_text: catModal.header_text.trim(),
          comment_policy: catModal.comment_policy,
          rss_policy: catModal.rss_policy,
        }),
      });
      setCatModal(null);
      await Promise.all([loadFeed(), loadPostDetail()]);
    } catch (err) {
      setModalErr((err as Error /* jsonReq throws nothing else */).message);
    } finally {
      setModalBusy(false);
    }
  };

  const openEditCatModal = () => {
    setModalErr('');
    // The button that opens this is shown with a category.
    const activeCategory = activeCategoryObj!;
    setCatModal({
      id: activeCategory.id,
      name: activeCategory.name || '',
      description: activeCategory.description || '',
      header_text: activeCategory.header_text || '',
      comment_policy: activeCategory.comment_policy || 'moderated',
      rss_policy: activeCategory.rss_policy || 'always_ask',
    });
  };

  return {
    postModal, setPostModal, catModal, setCatModal, modalBusy, modalErr,
    openNewPostModal, openEditPostModal, openEditCatModal, savePostModal, saveCatModal,
  };
}
