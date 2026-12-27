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

import words from './words.json';

/** A kind of stored code that has words. The lists are the server's, in api/app/words.py. */
export type WordKind = keyof typeof words;

const WORDS: Record<string, Record<string, string>> = words;

/** What a stored code is called on a screen. A code nobody listed, such as one of an added module, is at least readable. */
export function inWords(kind: WordKind, code: unknown): string {
  const text = String(code || '');
  const plain = text.replace(/_/g, ' ');
  return WORDS[kind]?.[text] || plain.charAt(0).toUpperCase() + plain.slice(1);
}

/** The same words in the middle of a sentence: "in progress", but "ACH" stays as it is. */
export function inSentence(kind: WordKind, code: unknown): string {
  return inWords(kind, code).split(' ')
    .map((word) => (word.length > 1 && word === word.toUpperCase() ? word : word.toLowerCase())).join(' ');
}

/** How the staff may say that something was paid. The server knows more: "stripe" is only written by an online payment. */
export const PAID_BY = ['check', 'cash', 'ach', 'card', 'money_order', 'other'];

/** Every code of a kind with its words, in the order of the list. */
export const wordChoices = (kind: WordKind) => Object.entries(WORDS[kind]).map(([value, label]) => ({ value, label }));

/** The noun that fits the number. Give `many` when it is more than an "s" at the end: ('row was', 'rows were'). */
export function pluralOf(count: number | null | undefined, one: string, many = `${one}s`) {
  return count === 1 ? one : many;
}

/** How many there are: "1 bill", "1,200 bills". */
export function counted(count: number | null | undefined, one: string, many?: string) {
  return `${(count ?? 0).toLocaleString('en-US')} ${pluralOf(count, one, many)}`;
}
