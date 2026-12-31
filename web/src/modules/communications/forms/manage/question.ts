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

import type { FormField } from '../../types.js';
import { otherDates } from './constants.js';

/** A question as it is typed, before it is one of the form's. */
export interface QuestionDraft {
  section: string;
  type: FormField['type'];
  label: string;
  options: string[];
  required: boolean;
  not_before: string;
}

export const EMPTY_QUESTION: QuestionDraft = {
  section: 'Form Details', type: 'text', label: '', options: ['', ''], required: false, not_before: '',
};

export const hasOptions = (type: string) => type === 'select' || type === 'radio';

export function questionToDraft(field: FormField): QuestionDraft {
  const options = Array.isArray(field.options) ? field.options.filter(Boolean) : [];
  return {
    section: field.section || EMPTY_QUESTION.section,
    type: field.type || 'text',
    label: field.label || '',
    options: [...options, ...Array<string>(Math.max(0, 2 - options.length)).fill('')],
    required: Boolean(field.required),
    not_before: field.not_before || '',
  };
}

function draftToQuestion(draft: QuestionDraft, current: FormField[], index: number) {
  const existing = current[index];
  const label = draft.label.trim();
  const base = label.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 40) || `field_${index + 1}`;
  const question: FormField = {
    ...(existing || {}),
    // Two questions with one label need keys of their own, for a date rule to say which it means.
    key: existing?.key || (current.some((f) => f.key === base) ? `${base}_${index + 1}` : base),
    section: draft.section.trim() || EMPTY_QUESTION.section,
    label,
    type: draft.type,
    required: draft.required,
  };
  if (hasOptions(draft.type)) question.options = draft.options.map((s) => s.trim()).filter(Boolean);
  else delete question.options;
  if (draft.type === 'date' && otherDates(current, index).some((f) => f.key === draft.not_before)) question.not_before = draft.not_before;
  else delete question.not_before;
  return question;
}

/** The questions with this one in the place of number `index`, or at the end when that is null. */
export function withQuestion(current: FormField[], draft: QuestionDraft, index: number | null) {
  const at = index ?? current.length;
  const next = [...current];
  next[at] = draftToQuestion(draft, current, at);
  return next;
}
