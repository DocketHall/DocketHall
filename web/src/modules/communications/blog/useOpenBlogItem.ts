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

import { useEffect, useState, type RefObject } from 'react';
import type { BlogCategory, BlogPost, SetTab } from './types.js';
import { ITEM_PATH_RE } from './blogFields.js';

interface OpenBlogItemOptions {
  categories: BlogCategory[];
  posts: BlogPost[];
  /** Which of the lists have been read. */
  postsLoaded: boolean;
  categoriesLoaded: boolean;
  editCatId: number | null;
  editPostId: number | null;
  initialItemId: number | null;
  initialTab: string;
  setTab: SetTab;
  startEditCategory: (category: BlogCategory, pushUrl?: boolean) => void;
  startEditPost: (post: BlogPost, pushUrl?: boolean) => void;
  openedItemRef: RefObject<string>;
}

/** Open the post or category named in the address, once per address. Returns what was not found, or "". */
export function useOpenBlogItem({
  categories, posts, postsLoaded, categoriesLoaded, editCatId, editPostId, initialItemId, initialTab, setTab,
  startEditCategory, startEditPost, openedItemRef,
}: OpenBlogItemOptions) {
  const [missing, setMissing] = useState('');
  useEffect(() => {
    if (typeof location === 'undefined') return;
    const m = location.pathname.match(ITEM_PATH_RE);
    setMissing('');
    if (!m) {
      openedItemRef.current = '';
      return;
    }
    const key = `${m[1]}/${m[2]}`;
    if (openedItemRef.current === key) return;
    const isPost = m[1] === 'posts';
    const id = Number(m[2]);
    const found = (isPost ? posts : categories).find((row) => row.id === id);
    if (!found) {
      if (isPost ? postsLoaded : categoriesLoaded) setMissing(isPost ? 'post' : 'category');
      return;
    }
    openedItemRef.current = key;
    // Coming back to the item that is still open must not discard unsaved typing.
    if (id === (isPost ? editPostId : editCatId)) setTab(m[1], { skipUrl: true });
    else if (isPost) startEditPost(found as BlogPost /* looked for among the posts */, false);
    else startEditCategory(found as BlogCategory, false);
  }, [categories, editCatId, editPostId, initialItemId, initialTab, postsLoaded, categoriesLoaded, posts, setTab, startEditCategory, startEditPost, openedItemRef]);
  return missing;
}
