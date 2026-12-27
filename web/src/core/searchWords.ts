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

/** The most that a search box takes. It is SEARCH_LENGTH in api/app/paging.py. */
export const SEARCH_LENGTH = 200;

/** The words of a search, in lower case. */
export const searchedWords = (typed: string) => typed.toLowerCase().split(/\s+/).filter(Boolean);

/**
 * Whether each word that was typed is in one of the texts, in any order. A plural also finds the singular.
 * Every search in the browser uses it. It is `has_every_word` in api/app/search_words.py.
 */
export function hasEveryWord(typed: string, ...texts: (string | null | undefined)[]) {
  const all = texts.map((text) => text || '').join(' ').toLowerCase();
  return searchedWords(typed).every((word) => all.includes(word) || (word.length > 3 && word.endsWith('s') && all.includes(word.slice(0, -1))));
}
