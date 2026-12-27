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

/**
 * What each field held when the form was opened, sent along with a save. The server (`api/app/two_editors.py`) compares
 * it with what is stored now, and asks before the text of somebody else is replaced. A form that changes a saved record
 * passes `opened` to `api()`: the record as it was loaded, by the names that the request uses.
 */
import type { JsonAnswer } from './types.js';

/** The same value always gives the same text, whatever the order of its keys. */
function steadyJson(value: JsonAnswer): string {
  if (Array.isArray(value)) return `[${value.map(steadyJson).join(',')}]`;
  if (value && typeof value === 'object') {
    const keys = Object.keys(value).filter((key) => value[key] !== undefined).sort();
    return `{${keys.map((key) => `${JSON.stringify(key)}:${steadyJson(value[key])}`).join(',')}}`;
  }
  return JSON.stringify(value) ?? 'null';
}

/** The CRC-32 of a text, which Python has as `zlib.crc32`. It tells texts apart; it protects nothing. */
function crc32(text: string): string {
  let crc = -1;
  for (const byte of new TextEncoder().encode(text)) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit += 1) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
  }
  return ((crc ^ -1) >>> 0).toString(16).padStart(8, '0');
}

/** The mark of one value. Numbers and yes/no are not text and get none. An empty list counts as no text. */
export function mark(value: JsonAnswer): string | null {
  if (typeof value === 'number' || typeof value === 'boolean' || value === undefined) return null;
  const isEmpty = value === null || (typeof value === 'object' && !Object.keys(value).length);
  const text = typeof value === 'object' && !isEmpty ? steadyJson(value) : (value ?? '');
  return crc32(isEmpty ? '' : String(text).replaceAll('\r\n', '\n').replace(/^[ \t\r\n]+|[ \t\r\n]+$/g, ''));
}

/**
 * What the changed parts of one stored value held, such as the answers to a form: for `opened`, beside the other fields.
 * A part that `opened` does not have was empty.
 */
export function openedParts(whole: string, changed: object, opened: object | null | undefined): Record<string, JsonAnswer> {
  const before = (opened || {}) as Record<string, JsonAnswer>;
  return Object.fromEntries(Object.keys(changed).map((name) => [`${whole}.${name}`, before[name] ?? '']));
}

/** The header that says what the fields held. */
export function openedHeader(opened: object): HeadersInit {
  const marks = Object.entries(opened).map(([name, value]) => [name, mark(value)]).filter(([, made]) => made);
  return marks.length ? { 'X-Opened': marks.map(([name, made]) => `${encodeURIComponent(name ?? '')}:${made}`).join(',') } : {};
}
