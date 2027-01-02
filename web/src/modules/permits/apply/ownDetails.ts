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

import { answersFromContact } from '../../../core/CustomFieldsRenderer.jsx';
import { questionsFor } from '../customAnswers.js';
import type { Catalog } from '../detailTypes.js';
import type { Application, Draft } from './application.js';

/**
 * The application with the city's own questions about the applicant answered from their account, where they have not
 * been answered. An answer that was emptied stays empty. A name is never filled in: permit forms ask for it as a signature.
 * What the city sent back is corrected by the applicant alone.
 */
export function withOwnDetails(values: Application, { draft, catalog, contact }: { draft: Draft | null; catalog: Catalog; contact: object }): Application {
  if (draft?.correcting) return values;
  const type = (catalog.types || []).find((t) => String(t.id) === values.permit_type_id);
  const use = (catalog.uses || []).find((u) => String(u.id) === values.permit_use_id);
  const own = answersFromContact(questionsFor(type, use).filter((q) => q.type !== 'name'), contact);
  return Object.keys(own).length ? { ...values, custom_data: { ...own, ...values.custom_data } } : values;
}
