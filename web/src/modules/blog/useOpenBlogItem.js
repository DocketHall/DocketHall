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

import { useEffect } from 'react';
import { ITEM_PATH_RE } from './blogFields.js';

/** Open the post or category named in the address, once per address. */
export function useOpenBlogItem({
  categories, posts, editCatId, editPostId, initialItemId, initialTab, setTab,
  startEditCategory, startEditPost, openedItemRef,
}) {
  useEffect(() => {
    if (typeof location === 'undefined') return;
    const m = location.pathname.match(ITEM_PATH_RE);
    if (!m) {
      openedItemRef.current = '';
      return;
    }
    const key = `${m[1]}/${m[2]}`;
    if (openedItemRef.current === key) return;
    const isPost = m[1] === 'posts';
    const id = Number(m[2]);
    const found = (isPost ? posts : categories).find((row) => row.id === id);
    if (!found) return;
    openedItemRef.current = key;
    // Coming back to the item that is still open must not discard unsaved typing.
    if (id === (isPost ? editPostId : editCatId)) setTab(m[1], { skipUrl: true });
    else if (isPost) startEditPost(found, false);
    else startEditCategory(found, false);
  }, [categories, editCatId, editPostId, initialItemId, initialTab, posts, setTab, startEditCategory, startEditPost, openedItemRef]);
}
