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

import { formPayload } from '../../../core/formFields.js';
import type { Program } from '../types.js';

export const EMPTY_FORM = {
  title: '',
  category: 'Recreation',
  age_group: '',
  instructor: '',
  location: '',
  schedule_summary: '',
  start_date: '',
  end_date: '',
  registration_deadline: '',
  capacity: '20',
  no_limit: false,
  fee_amount: '$0.00',
  fee_note: '',
  description: '',
  status: 'open',
  is_public: true,
};

/** The program form as typed. */
export type ProgramDraft = typeof EMPTY_FORM;

export const PROGRAM_CATEGORIES = ['Recreation', 'Youth Sports', 'Fitness', 'Arts & Crafts', 'Aquatics', 'Camp', 'Community Class'];

// The server stores "no limit" as a capacity of 0. Staff choose it with a checkbox, so an
// emptied number can never open unlimited registration by accident.
export function toForm(p: Program): ProgramDraft {
  // formPayload answers with the form's own keys.
  return { ...(formPayload(EMPTY_FORM, p) as ProgramDraft), no_limit: !(p.capacity > 0), capacity: p.capacity > 0 ? String(p.capacity) : '' };
}

export function toPayload(form: ProgramDraft) {
  const { no_limit: noLimit, ...payload } = formPayload(EMPTY_FORM, form) as ProgramDraft;
  return { ...payload, capacity: noLimit ? 0 : Number(payload.capacity) };
}
