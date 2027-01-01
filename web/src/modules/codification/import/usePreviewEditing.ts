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


import { flattenedText } from './importHelpers.js';
import type { Dispatch, SetStateAction } from 'react';
import type { ImportPreview } from '../types.js';
import type { Preview } from './useImportRun.js';

/** Edits to the preview tree before it is committed. */
export type PreviewEditing = ReturnType<typeof usePreviewEditing>;

export function usePreviewEditing(setPreview: Dispatch<SetStateAction<Preview | null>>) {
  /** Change a copy of the tree. Without anything left in it, the preview closes. */
  const changeTree = (change: (tree: ImportPreview) => ImportPreview | null) => setPreview((prev) => {
    const tree = prev && change(structuredClone(prev.tree));
    return tree && { ...prev, tree };
  });

  const updatePreviewNodeField = (path: number[], field: 'section_number' | 'title', val: string) => {
    changeTree((next) => {
      let ref = next.chapters[path[0]].sections[path[1]];
      for (let i = 2; i < path.length; i += 1) ref = ref.children[path[i]];
      ref[field] = val;
      return next;
    });
  };

  const flattenPreviewNode = (path: number[]) => {
    changeTree((next) => {
      let ref = next.chapters[path[0]].sections[path[1]];
      for (let i = 2; i < path.length; i += 1) ref = ref.children[path[i]];
      ref.body = flattenedText(ref);
      ref.body_preview = ref.body.slice(0, 360);
      ref.node_type = 'section';
      ref.children = [];
      return next;
    });
  };

  const removePreviewNode = (path: number[]) => {
    changeTree((next) => {
      if (path.length === 2) {
        next.chapters[path[0]].sections.splice(path[1], 1);
        next.chapters = next.chapters.filter((ch) => ch.sections.length > 0);
        return next.chapters.length ? next : null;
      }
      let parent = next.chapters[path[0]].sections[path[1]];
      for (let i = 2; i < path.length - 1; i += 1) parent = parent.children[path[i]];
      parent.children.splice(path[path.length - 1], 1);
      return next;
    });
  };

  return { updatePreviewNodeField, flattenPreviewNode, removePreviewNode };
}
