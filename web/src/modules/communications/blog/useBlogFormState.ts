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

import { useMemo, useState } from 'react';
import { useViewFocus } from '../../../core/useViewFocus.js';
import { EMPTY_CATEGORY, EMPTY_POST } from './blogFields.js';
import type { BlogCategory, BlogPost, CategoryForm, PostForm } from './types.js';

/** The post form and the post it is editing. A post goes in the first category until another is chosen. */
export function usePostFormState(categories: BlogCategory[]) {
  const [typed, setPostForm] = useState<PostForm>({ ...EMPTY_POST });
  const first = categories[0]?.id;
  const postForm = useMemo(() => ({ ...typed, category_id: typed.category_id || String(first ?? '') }), [typed, first]);
  const [editPostId, setEditPostId] = useState<number | null>(null);
  const postHeadingRef = useViewFocus(editPostId);
  const [postError, setPostError] = useState<unknown>(null);
  const [editingPostObj, setEditingPostObj] = useState<BlogPost | null>(null);
  const [postImageFile, setPostImageFile] = useState<File | null>(null);
  const [postImageInputKey, setPostImageInputKey] = useState(0);
  return {
    postForm, setPostForm, editPostId, setEditPostId, postHeadingRef, postError, setPostError,
    editingPostObj, setEditingPostObj, postImageFile, setPostImageFile, postImageInputKey, setPostImageInputKey,
  };
}

/** The category form and the category it is editing. */
export function useCategoryFormState() {
  const [categoryError, setCategoryError] = useState<unknown>(null);
  const [catForm, setCatForm] = useState<CategoryForm>({ ...EMPTY_CATEGORY });
  const [editCatId, setEditCatId] = useState<number | null>(null);
  const catHeadingRef = useViewFocus(editCatId);
  const [editingCatObj, setEditingCatObj] = useState<BlogCategory | null>(null);
  const [catImageFile, setCatImageFile] = useState<File | null>(null);
  const [catImageInputKey, setCatImageInputKey] = useState(0);
  return {
    categoryError, setCategoryError, catForm, setCatForm, editCatId, setEditCatId, catHeadingRef,
    editingCatObj, setEditingCatObj, catImageFile, setCatImageFile, catImageInputKey, setCatImageInputKey,
  };
}
