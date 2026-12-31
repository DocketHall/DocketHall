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

import type { FormEvent } from 'react';
import type { ShowToast } from '../../../core/toast.jsx';
import type { BlogPost } from './types.js';
import type { usePostFormState } from './useBlogFormState.js';
import { api } from '../../../core/api.js';
import { changedFields } from '../../../core/formFields.js';
import { scrollBehavior } from '../../../core/a11y.js';
import { refresh } from '../../../core/loaded.js';
import { EMPTY_POST, postPayload, postToForm } from './blogFields.js';
import type { useOpenRecord } from '../../../core/address.js';
import type { BlogPostOut } from '../../../core/apiTypes/index.js';

interface PostActionsOptions {
  post: ReturnType<typeof usePostFormState>;
  /** Change the address to another post, or to none. */
  openPost: ReturnType<typeof useOpenRecord>[1];
  setSaving: (saving: boolean) => void;
  showToast: ShowToast;
}

/** Saving, opening and clearing the post form. */
export function usePostActions({ post, openPost, setSaving, showToast }: PostActionsOptions) {
  const {
    postForm, setPostForm, editPostId, setEditPostId, setPostError, editingPostObj, setEditingPostObj,
    postImageFile, setPostImageFile, setPostImageInputKey,
  } = post;

  const clear = () => {
    setPostError(null);
    setEditPostId(null);
    setEditingPostObj(null);
    setPostImageFile(null);
    setPostImageInputKey((k) => k + 1);
    setPostForm({ ...EMPTY_POST });
  };

  const resetPostForm = () => {
    clear();
    openPost(null, { saved: true });
  };

  const closeDeletedPost = (id: number) => { if (id === editPostId) resetPostForm(); };

  const handleSavePost = async (e: FormEvent) => {
    e.preventDefault();
    setPostError(null);
    const catId = Number(postForm.category_id);
    if (!catId) {
      setPostError({ message: 'Create or select a blog category first', detail: [{ loc: ['category_id'], msg: 'Create or select a blog category first' }] });
      return;
    }
    setSaving(true);
    try {
      const payload = postPayload(postForm);
      let saved: BlogPost | undefined;
      if (editPostId) {
        const opened = editingPostObj!; // set with editPostId
        saved = await api<BlogPostOut>(`/api/blog/posts/${editPostId}`, {
          method: 'PATCH',
          body: JSON.stringify(changedFields(payload, postPayload(postToForm(opened)))),
          opened,
        });
        showToast('Blog post updated', 'ok');
      } else {
        saved = await api<BlogPostOut>('/api/blog/posts', {
          method: 'POST',
          body: JSON.stringify(payload),
        });
        showToast('Blog post saved', 'ok');
      }
      if (postImageFile && saved?.id) {
        // The post itself exists now: keep editing it, so that saving again does not add a second one.
        setEditPostId(saved.id);
        openPost(saved.id, { saved: true });
        setEditingPostObj(saved);
        // Keep the description typed for the picture that still has to be uploaded.
        setPostForm({ ...postToForm(saved), image_mode: postForm.image_mode, image_alt: postForm.image_alt });
        const fd = new FormData();
        fd.append('file', postImageFile);
        fd.append('image_alt', payload.image_alt);
        fd.append('image_decorative', String(payload.image_decorative));
        try {
          await api(`/api/blog/posts/${saved.id}/image`, { method: 'POST', body: fd });
        } catch (err) {
          void refresh('/api/blog');
          setPostError(`The post was saved, but its image was not uploaded: ${(err as Error /* api() throws nothing else */).message}. Save again to retry.`);
          return;
        }
      }
      resetPostForm();
      await refresh('/api/blog');
    } catch (err) {
      setPostError(err);
    } finally {
      setSaving(false);
    }
  };

  /** Fill the form in with the post in the address, or empty it. */
  const showPost = (p: BlogPost | null) => {
    clear();
    if (!p) return;
    setEditPostId(p.id);
    setEditingPostObj(p);
    setPostForm(postToForm(p));
    window.scrollTo({ top: 0, behavior: scrollBehavior() });
  };

  return { resetPostForm, closeDeletedPost, handleSavePost, showPost };
}
