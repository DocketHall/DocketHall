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

import { useCallback, type FormEvent, type RefObject } from 'react';
import type { ShowToast } from '../../../core/toast.jsx';
import type { BlogPost, SetTab } from './types.js';
import type { useBlogData } from './useBlogData.js';
import type { usePostFormState } from './useBlogFormState.js';
import { api } from '../../../core/api.js';
import { changedFields } from '../../../core/formFields.js';
import { confirmEmailing } from '../confirmEmailing.js';
import { scrollBehavior } from '../../../core/a11y.js';
import { pushAppUrl } from '../../../core/useUrlTab.js';
import { EMPTY_POST, postPayload, postToForm, startsEmailing } from './blogFields.js';

interface PostActionsOptions {
  post: ReturnType<typeof usePostFormState>;
  data: ReturnType<typeof useBlogData>;
  setTab: SetTab;
  openedItemRef: RefObject<string>;
  leaveItemUrl: (section: string) => void;
  setSaving: (saving: boolean) => void;
  showToast: ShowToast;
}

/** Saving, opening and clearing the post form. */
export function usePostActions({ post, data, setTab, openedItemRef, leaveItemUrl, setSaving, showToast }: PostActionsOptions) {
  const {
    postForm, setPostForm, editPostId, setEditPostId, setPostError, editingPostObj, setEditingPostObj,
    postImageFile, setPostImageFile, setPostImageInputKey,
  } = post;
  const { categories, loadPosts, loadCategories } = data;

  const resetPostForm = () => {
    leaveItemUrl('posts');
    setPostError(null);
    setEditPostId(null);
    setEditingPostObj(null);
    setPostImageFile(null);
    setPostImageInputKey((k) => k + 1);
    setPostForm({
      ...EMPTY_POST,
      category_id: categories[0] ? String(categories[0].id) : '',
    });
  };

  const closeDeletedPost = (id: number) => { if (id === editPostId) resetPostForm(); };

  const handleSavePost = async (e: FormEvent) => {
    e.preventDefault();
    setPostError(null);
    if (!postForm.title.trim()) return;
    const catId = Number(postForm.category_id);
    if (!catId) {
      setPostError({ message: 'Create or select a blog category first', detail: [{ loc: ['category_id'], msg: 'Create or select a blog category first' }] });
      return;
    }
    setSaving(true);
    try {
      const category = categories.find((c) => c.id === catId);
      if (startsEmailing(postForm, category, editPostId ? editingPostObj : null) && (await confirmEmailing('blog')) === null) return;
      const payload = postPayload(postForm);
      let saved: BlogPost | undefined;
      if (editPostId) {
        saved = await api(`/api/blog/posts/${editPostId}`, {
          method: 'PATCH',
          body: JSON.stringify(changedFields(payload, postPayload(postToForm(editingPostObj! /* set with editPostId */)))),
        });
        showToast('Blog post updated', 'ok');
      } else {
        saved = await api('/api/blog/posts', {
          method: 'POST',
          body: JSON.stringify(payload),
        });
        showToast('Blog post saved', 'ok');
      }
      if (postImageFile && saved?.id) {
        const fd = new FormData();
        fd.append('file', postImageFile);
        fd.append('image_alt', payload.image_alt);
        fd.append('image_decorative', String(payload.image_decorative));
        try {
          await api(`/api/blog/posts/${saved.id}/image`, { method: 'POST', body: fd });
        } catch (err) {
          // The post itself exists now: keep editing it, so that saving again does not add a second one.
          setEditPostId(saved.id);
          setEditingPostObj(saved);
          // Keep the description typed for the picture that still has to be uploaded.
          setPostForm({ ...postToForm(saved), image_mode: postForm.image_mode, image_alt: postForm.image_alt });
          loadPosts();
          setPostError(`The post was saved, but its image was not uploaded: ${(err as Error /* api() throws nothing else */).message}. Save again to retry.`);
          return;
        }
      }
      resetPostForm();
      await Promise.all([loadPosts(), loadCategories()]);
    } catch (err) {
      setPostError(err);
    } finally {
      setSaving(false);
    }
  };

  const startEditPost = useCallback((p: BlogPost, pushUrl = true) => {
    setTab('posts', { skipUrl: true });
    if (pushUrl && typeof history !== 'undefined' && typeof location !== 'undefined') {
      const target = `/app/blog-manage/posts/${p.id}`;
      openedItemRef.current = `posts/${p.id}`;
      if (location.pathname !== target) pushAppUrl(target);
    }
    setPostError(null);
    setEditPostId(p.id);
    setEditingPostObj(p);
    setPostImageFile(null);
    setPostImageInputKey((k) => k + 1);
    setPostForm(postToForm(p));
    window.scrollTo({ top: 0, behavior: scrollBehavior() });
  }, [setTab, openedItemRef, setPostError, setEditPostId, setEditingPostObj, setPostImageFile, setPostImageInputKey, setPostForm]);

  return { resetPostForm, closeDeletedPost, handleSavePost, startEditPost };
}
