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
import type { BlogCategory, SetTab } from './types.js';
import type { useBlogData } from './useBlogData.js';
import type { useCategoryFormState } from './useBlogFormState.js';
import { api } from '../../../core/api.js';
import { changedFields } from '../../../core/formFields.js';
import { scrollBehavior } from '../../../core/a11y.js';
import { pushAppUrl } from '../../../core/useUrlTab.js';
import { EMPTY_CATEGORY, categoryPayload, categoryToForm } from './blogFields.js';
import type { PublicBlogCategoryOut } from '../../../core/apiTypes/index.js';

interface CategoryActionsOptions {
  category: ReturnType<typeof useCategoryFormState>;
  data: ReturnType<typeof useBlogData>;
  setTab: SetTab;
  openedItemRef: RefObject<string>;
  leaveItemUrl: (section: string) => void;
  setSaving: (saving: boolean) => void;
  showToast: ShowToast;
}

/** Saving, opening and clearing the category form. */
export function useCategoryActions({ category, data, setTab, openedItemRef, leaveItemUrl, setSaving, showToast }: CategoryActionsOptions) {
  const {
    setCategoryError, catForm, setCatForm, editCatId, setEditCatId, editingCatObj, setEditingCatObj,
    catImageFile, setCatImageFile, setCatImageInputKey,
  } = category;
  const { loadPosts, loadCategories } = data;

  const resetCategoryForm = () => {
    leaveItemUrl('categories');
    setEditCatId(null);
    setEditingCatObj(null);
    setCatImageFile(null);
    setCatImageInputKey((k) => k + 1);
    setCatForm({ ...EMPTY_CATEGORY });
  };

  const handleSaveCategory = async (e: FormEvent) => {
    e.preventDefault();
    setCategoryError(null);
    if (!catForm.name.trim()) {
      setCategoryError({ message: 'Type a name for the category.', detail: [{ loc: ['name'], msg: 'Type a name for the category.' }] });
      return;
    }
    setSaving(true);
    try {
      const payload = categoryPayload(catForm);
      let saved: BlogCategory | undefined;
      if (editCatId) {
        const opened = editingCatObj!; // set with editCatId
        saved = await api<PublicBlogCategoryOut>(`/api/blog/categories/${editCatId}`, {
          method: 'PATCH',
          body: JSON.stringify(changedFields(payload, categoryPayload(categoryToForm(opened)))),
          opened,
        });
        showToast('Blog category updated', 'ok');
      } else {
        saved = await api<PublicBlogCategoryOut>('/api/blog/categories', {
          method: 'POST',
          body: JSON.stringify(payload),
        });
        showToast('Blog category created', 'ok');
      }
      if (catImageFile && saved?.id) {
        const fd = new FormData();
        fd.append('file', catImageFile);
        try {
          await api(`/api/blog/categories/${saved.id}/image`, { method: 'POST', body: fd });
        } catch (err) {
          setEditCatId(saved.id);
          setEditingCatObj(saved);
          setCatForm(categoryToForm(saved));
          loadCategories().catch(() => {});
          setCategoryError(`The category was saved, but its image was not uploaded: ${(err as Error /* api() throws nothing else */).message}. Save again to retry.`);
          return;
        }
      }
      resetCategoryForm();
      await Promise.all([loadCategories(), loadPosts()]);
    } catch (err) {
      setCategoryError(err);
    } finally {
      setSaving(false);
    }
  };

  const startEditCategory = useCallback((c: BlogCategory, pushUrl = true) => {
    setTab('categories', { skipUrl: true });
    if (pushUrl && typeof history !== 'undefined' && typeof location !== 'undefined') {
      const target = `/app/blog-manage/categories/${c.id}`;
      openedItemRef.current = `categories/${c.id}`;
      if (location.pathname !== target) pushAppUrl(target);
    }
    setEditCatId(c.id);
    setEditingCatObj(c);
    setCatImageFile(null);
    setCatImageInputKey((k) => k + 1);
    setCatForm(categoryToForm(c));
    window.scrollTo({ top: 0, behavior: scrollBehavior() });
  }, [setTab, openedItemRef, setEditCatId, setEditingCatObj, setCatImageFile, setCatImageInputKey, setCatForm]);

  return { resetCategoryForm, handleSaveCategory, startEditCategory };
}
