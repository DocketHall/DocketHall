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

const POLICY = /PDF accessibility policy (blocks|requires)/i;
const FAILED = /Failed checks: (.+?)\.?\s*$/;

// What each automatic check means to the person holding the file, by the start of the check's name.
const PROBLEMS = [
  ['Document Language', 'The file does not say which language it is in.'],
  ['Tagged PDF', 'It has no tags: the hidden structure that gives a screen reader the headings, lists and reading order.'],
  ['Selectable Text', 'One or more pages have no real text. They may be scans.'],
  ['Tagged Content', 'Some text or pictures are outside the tags, so a screen reader skips them.'],
  ['Image Descriptions', 'Some pictures have no description (alt text).'],
  ['Table Header Cells', 'Some tables have no header cells.'],
  ['Interactive Form Field Tooltips', 'Some form fields have no label.'],
  ['Document Title', 'The file has no title in its properties.'],
];

const inWords = (label) => PROBLEMS.find(([name]) => label.startsWith(name))?.[1] || `${label}.`;

/** The server's refusal of a PDF in words that say what to do. Any other message is returned as it is. */
export function plainUploadRefusal(message, { canOverride = false } = {}) {
  const text = String(message || '');
  if (!POLICY.test(text)) return text;
  // A comma inside a check's name is followed by a digit: "Tagged Content (WCAG 1.3.1, 1.3.2)".
  const labels = (text.match(FAILED)?.[1] || '').split(/,\s+(?=\D)/).filter(Boolean);
  return [
    'This PDF was not accepted, because some residents could not read it.',
    ...labels.map(inWords),
    'Correct this in the program that made the file (such as Word) and export it again as a tagged PDF, or publish the content as a web page.',
    canOverride ? '' : 'If it must go out as it is, ask an administrator to upload it.',
  ].filter(Boolean).join(' ');
}
