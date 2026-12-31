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

/** The same value always gives the same text, whatever the order of its keys. */
function steadyJson(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(steadyJson).join(',')}]`;
  if (value && typeof value === 'object') {
    const entries = Object.entries(value).filter(([, held]) => held !== undefined).sort(([a], [b]) => (a < b ? -1 : 1));
    return `{${entries.map(([key, held]) => `${JSON.stringify(key)}:${steadyJson(held)}`).join(',')}}`;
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

const MOMENT = /^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?(Z|[+-]\d\d:\d\d)$/;

/** Numbers and texts, with a moment written in UTC to the minute, as `_as_text` on the server does. */
function asText(value: unknown): string {
  const moment = typeof value === 'string' && MOMENT.test(value) ? new Date(value) : null;
  return moment && !Number.isNaN(moment.getTime()) ? `${moment.toISOString().slice(0, 16)}Z` : String(value);
}

/** The mark of one value. Yes/no gets none: nobody types that. An empty list counts as no text. */
export function mark(value: unknown): string | null {
  if (typeof value === 'boolean' || value === undefined) return null;
  const isEmpty = value === null || (typeof value === 'object' && !Object.keys(value).length);
  if (isEmpty) return crc32('');
  const text = typeof value === 'object' ? steadyJson(value) : asText(value);
  return crc32(text.replaceAll('\r\n', '\n').replace(/^[ \t\r\n]+|[ \t\r\n]+$/g, ''));
}

/** What a line of a list is known by: the first of these that it has. The same names as in `two_editors.py`. */
const NAMED_BY = ['key', 'item', 'member', 'step_name', 'label', 'name'];

function lineName(line: unknown): string {
  if (typeof line === 'string') return line;
  if (!line || typeof line !== 'object' || Array.isArray(line)) return '';
  const held = new Map<string, unknown>(Object.entries(line));
  return String(NAMED_BY.map((name) => held.get(name)).find((name) => name && typeof name === 'string') ?? '');
}

/** The marks of the lines of a list, so that two people can change different ones. None when two have the same name. */
function lineMarks(name: string, lines: unknown[]): [string, string | null][] {
  const names = lines.map(lineName);
  if (names.includes('') || new Set(names).size < names.length) return [];
  return lines.map((line, at) => [`${name}#${crc32(names[at])}`, mark(line)]);
}

/**
 * What the changed parts of one stored value held, such as the answers to a form: for `opened`, beside the other fields.
 * A part that `opened` does not have was empty.
 */
export function openedParts(whole: string, changed: object, opened: object | null | undefined): Record<string, unknown> {
  const before = (opened || {}) as Record<string, unknown>;
  return Object.fromEntries(Object.keys(changed).map((name) => [`${whole}.${name}`, before[name] ?? '']));
}

// The web server refuses a request with a header line over 8 KB.
const MOST_HEADER_CHARACTERS = 7000;

const written = (marks: [string, string | null][]) => marks
  .filter(([, made]) => made).map(([name, made]) => `${encodeURIComponent(name)}:${made}`).join(',');

/** The header that says what the fields held. When all lines of the lists are too many for it, each list is compared as one. */
export function openedHeader(opened: object): HeadersInit {
  const fields = Object.entries(opened).map(([name, value]): [string, string | null] => [name, mark(value)]);
  const lines = Object.entries(opened).flatMap(([name, value]) => (Array.isArray(value) ? lineMarks(name, value) : []));
  const all = written([...fields, ...lines]);
  const said = all.length > MOST_HEADER_CHARACTERS ? written(fields) : all;
  return said ? { 'X-Opened': said } : {};
}
