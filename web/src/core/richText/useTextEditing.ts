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

import { useLayoutEffect, useRef } from 'react';

/**
 * Edits to the textarea's selection.
 */
export function useTextEditing(current: string, onChange: (text: string) => void) {
  const taRef = useRef<HTMLTextAreaElement>(null);
  // Uploads finish later: always edit the newest text, not the text at click time.
  const latestRef = useRef(current);
  useLayoutEffect(() => { latestRef.current = current; }, [current]);

  const applyEdit = (
    buildNext: (src: string, start: number, end: number, selected: string) => { text: string; selStart?: number; selEnd?: number },
  ) => {
    const el = taRef.current;
    const src = latestRef.current;
    const start = el ? el.selectionStart : src.length;
    const end = el ? el.selectionEnd : src.length;
    const selected = src.slice(start, end);
    const { text, selStart, selEnd } = buildNext(src, start, end, selected);
    onChange(text);
    requestAnimationFrame(() => {
      if (!taRef.current) return;
      taRef.current.focus();
      if (typeof selStart === 'number' && typeof selEnd === 'number') {
        taRef.current.setSelectionRange(selStart, selEnd);
      }
    });
  };

  const wrapSelection = (before: string, after: string, fallback = 'text') => {
    applyEdit((src, start, end, selected) => {
      const inner = selected || fallback;
      const inserted = `${before}${inner}${after}`;
      const next = `${src.slice(0, start)}${inserted}${src.slice(end)}`;
      return {
        text: next,
        selStart: start + before.length,
        selEnd: start + before.length + inner.length,
      };
    });
  };

  const prefixLine = (prefix: string, fallback = 'Item') => {
    applyEdit((src, start, end, selected) => {
      const lineStart = start === 0 ? 0 : src.lastIndexOf('\n', start - 1) + 1;
      if (!selected) {
        const nl = src.indexOf('\n', start);
        const line = src.slice(lineStart, nl === -1 ? src.length : nl);
        if (line.trim()) {
          return {
            text: `${src.slice(0, lineStart)}${prefix}${src.slice(lineStart)}`,
            selStart: start + prefix.length,
            selEnd: start + prefix.length,
          };
        }
      }
      const chunk = selected || fallback;
      const formatted = chunk
        .split('\n')
        .map((ln) => `${prefix}${ln}`)
        .join('\n');
      const targetStart = selected ? start : lineStart;
      const next = `${src.slice(0, targetStart)}${formatted}${src.slice(end)}`;
      return {
        text: next,
        selStart: targetStart + prefix.length,
        selEnd: targetStart + formatted.length,
      };
    });
  };

  const insertDivider = () => {
    applyEdit((src, start, end) => {
      const needBefore = start > 0 && src[start - 1] !== '\n' ? '\n\n' : (start > 1 && src[start - 2] !== '\n' ? '\n' : '');
      const snippet = `${needBefore}---\n\n`;
      const next = `${src.slice(0, start)}${snippet}${src.slice(end)}`;
      const pos = start + snippet.length;
      return { text: next, selStart: pos, selEnd: pos };
    });
  };

  const insertImageMarkdown = (url: string, alt?: string, caption = '') => {
    // Never invent a description: an empty one is reported by the accessibility check.
    const cleanAlt = (alt || '').replace(/[[\]]/g, '').trim();
    const capLine = caption && caption.trim() ? `\n*${caption.trim()}*` : '';
    applyEdit((src, start, end) => {
      const needBefore = start > 0 && src[start - 1] !== '\n' ? '\n\n' : '';
      const snippet = `${needBefore}![${cleanAlt}](${url})${capLine}\n\n`;
      const next = `${src.slice(0, start)}${snippet}${src.slice(end)}`;
      const pos = start + snippet.length;
      return { text: next, selStart: pos, selEnd: pos };
    });
  };

  return { taRef, applyEdit, wrapSelection, prefixLine, insertDivider, insertImageMarkdown };
}
