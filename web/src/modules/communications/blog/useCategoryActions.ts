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
import type { useOpenRecord } from '../../../core/address.js';
import type { BlogCategory } from './types.js';
import type { useCategoryFormState } from './useBlogFormState.js';
import { api } from '../../../core/api.js';
import { changedFields } from '../../../core/formFields.js';
import { scrollBehavior } from '../../../core/a11y.js';
import { refresh } from '../../../core/loaded.js';
import { EMPTY_CATEGORY, categoryPayload, categoryToForm } from './blogFields.js';
import type { PublicBlogCategoryOut } from '../../../core/apiTypes/index.js';

interface CategoryActionsOptions {
  category: ReturnType<typeof useCategoryFormState>;
  /** Change the address to another category, or to none. */
  openCategory: ReturnType<typeof useOpenRecord>[1];
  setSaving: (saving: boolean) => void;
  showToast: ShowToast;
}

/** Saving, opening and clearing the category form. */
export function useCategoryActions({ category, openCategory, setSaving, showToast }: CategoryActionsOptions) {
  const {
    setCategoryError, catForm, setCatForm, editCatId, setEditCatId, editingCatObj, setEditingCatObj,
    catImageFile, setCatImageFile, setCatImageInputKey,
  } = category;

  const clear = () => {
    setEditCatId(null);
    setEditingCatObj(null);
    setCatImageFile(null);
    setCatImageInputKey((k) => k + 1);
    setCatForm({ ...EMPTY_CATEGORY });
  };

  const resetCategoryForm = () => {
    clear();
    openCategory(null, { saved: true });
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
        // The category itself exists now: keep editing it, so that saving again does not add a second one.
        setEditCatId(saved.id);
        openCategory(saved.id, { saved: true });
        setEditingCatObj(saved);
        setCatForm(categoryToForm(saved));
        const fd = new FormData();
        fd.append('file', catImageFile);
        try {
          await api(`/api/blog/categories/${saved.id}/image`, { method: 'POST', body: fd });
        } catch (err) {
          void refresh('/api/blog');
          setCategoryError(`The category was saved, but its image was not uploaded: ${(err as Error /* api() throws nothing else */).message}. Save again to retry.`);
          return;
        }
      }
      resetCategoryForm();
      await refresh('/api/blog');
    } catch (err) {
      setCategoryError(err);
    } finally {
      setSaving(false);
    }
  };

  /** Fill the form in with the category in the address, or empty it. */
  const showCategory = (c: BlogCategory | null) => {
    clear();
    if (!c) return;
    setEditCatId(c.id);
    setEditingCatObj(c);
    setCatForm(categoryToForm(c));
    window.scrollTo({ top: 0, behavior: scrollBehavior() });
  };

  return { resetCategoryForm, handleSaveCategory, showCategory };
}
