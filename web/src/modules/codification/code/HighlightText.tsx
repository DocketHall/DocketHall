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


import React from 'react';
import { searchedWords } from '../../../core/searchWords.js';

function escapeRegex(s: string) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

export function HighlightText({ text, query }: { text?: string | null; query?: string }) {
  const str = String(text || '');
  const words = searchedWords(String(query || ''));
  if (!words.length || !str) return <>{str}</>;
  const re = new RegExp(`(${words.map(escapeRegex).join('|')})`, 'gi');
  const parts = str.split(re);
  if (parts.length === 1) return <>{str}</>;
  return (
    <>
      {parts.map((part, idx) =>
        words.includes(part.toLowerCase()) ? (
          <mark key={idx}>
            {part}
          </mark>
        ) : (
          <React.Fragment key={idx}>{part}</React.Fragment>
        ),
      )}
    </>
  );
}
