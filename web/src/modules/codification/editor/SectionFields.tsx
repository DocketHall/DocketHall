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

import React from 'react';
import Field from '../../../core/Field.jsx';
import type { SectionForm } from './sectionValues.js';

/** Number, title, references and summary. */
export default function SectionFields({ register }: Pick<SectionForm, 'register'>) {
  return (
    <>
      <div className="row gap-below">
        <Field label="Section #" className="min-xs" required>
          <input id="sectioneditor-section" {...register('section_number')} />
        </Field>
        <Field label="Section Title" className="field-main" required>
          <input id="sectioneditor-section-title" {...register('title')} />
        </Field>
        <div className="field field-lg">
          <label htmlFor="sectioneditor-article-division-optional">Article / Division (optional)</label>
          <input id="sectioneditor-article-division-optional" placeholder="e.g. Article I — In General" {...register('article')} />
        </div>
        <div className="field min-sm">
          <label htmlFor="sectioneditor-ordinance-ref">Ordinance Ref</label>
          <input id="sectioneditor-ordinance-ref" placeholder="e.g. Ord. 2024-03" {...register('ordinance_ref')} />
        </div>
        <div className="field">
          <label htmlFor="sectioneditor-effective-date">Effective Date</label>
          <input id="sectioneditor-effective-date" type="date" {...register('effective_date')} />
        </div>
      </div>

      <div className="field gap-below">
        <label htmlFor="sectioneditor-official-pdf-url-external-or">Official PDF URL (external or fallback)</label>
        <input id="sectioneditor-official-pdf-url-external-or" placeholder="https://..." {...register('source_pdf_url')} />
      </div>

      <div className="field gap-below">
        <label htmlFor="sectioneditor-in-plain-english-optional-re">In Plain English (optional resident summary)</label>
        <input id="sectioneditor-in-plain-english-optional-re" placeholder="e.g., Sheds under 144 sq ft need a Zoning Permit and must sit back from lot lines." {...register('summary')} />
      </div>
    </>
  );
}
