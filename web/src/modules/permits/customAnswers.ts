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

import type { CustomField } from './detailTypes.js';

interface YesNoAnswer {
  answer?: string;
  explanation?: string;
}

type ImperviousAnswer = Record<string, { existing?: string; proposed?: string; change?: string }>;

/** What an application is asked beyond the standard fields: the questions of its category, then those of its item. */
export function questionsFor(kind?: { custom_fields?: CustomField[] | null } | null, item?: { custom_fields?: CustomField[] | null } | null) {
  return [...(kind?.custom_fields || []), ...(item?.custom_fields || [])];
}

/** An answer to one of a permit type's own questions, in words. Empty when it was not answered. */
export function answerText(field: { type?: string | null }, answer: unknown) {
  if (field.type === 'yes_no_explain') {
    // Stored JSON: the field's type says which shape its answer has.
    const yesNo = answer as YesNoAnswer | null | undefined;
    const words: Record<string, string> = { yes: 'Yes', no: 'No' };
    const given = words[yesNo?.answer ?? ''] || '';
    return [given, yesNo?.explanation].filter(Boolean).join('. ');
  }
  if (field.type === 'impervious_table') {
    // Stored JSON again: the shape of this type of field.
    return Object.entries((answer || {}) as ImperviousAnswer)
      .filter(([, cells]) => (['existing', 'proposed', 'change'] as const).some((col) => cells?.[col]))
      .map(([row, cells]) => `${row}: existing ${cells.existing || '—'}, proposed ${cells.proposed || '—'}, change ${cells.change || '—'} sq ft`)
      .join('\n');
  }
  return answer === undefined || answer === null ? '' : String(answer);
}
