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

import type { AppForm } from '../../../core/form.js';
import type { SectionValues, TreeSection } from '../types.js';

export type SectionForm = AppForm<SectionValues>;

export const savedFields = (section: TreeSection): SectionValues => ({
  section_number: section.section_number || '',
  article: section.article || '',
  title: section.title || '',
  ordinance_ref: section.ordinance_ref || '',
  effective_date: section.effective_date || '',
  summary: section.summary || '',
  body: section.body || '',
  source_pdf_url: section.source_pdf_url || '',
  is_published: !!section.is_published,
});

/** What was typed as it is saved: the text keeps its spaces, the rest is trimmed. */
export const fieldsToSave = (typed: SectionValues): SectionValues => ({
  section_number: typed.section_number.trim(),
  article: typed.article.trim(),
  title: typed.title.trim(),
  ordinance_ref: typed.ordinance_ref.trim(),
  effective_date: typed.effective_date.trim(),
  summary: typed.summary.trim(),
  body: typed.body,
  source_pdf_url: typed.source_pdf_url.trim(),
  is_published: typed.is_published,
});
