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
import RequiredMark from '../../../core/RequiredMark.jsx';
import type { AppForm } from '../../../core/form.js';
import type { ProgramDraft } from './programForm.js';

/** What the program is, where it meets and who runs it. */
export default function ProgramBasicFields({ form, categories }: {
  form: AppForm<ProgramDraft>;
  categories: string[];
}) {
  return (
    <>
      <div>
        <label htmlFor="programsmanagetab-program-title" className="muted hint-label">Program Title<RequiredMark /></label>
        <input id="programsmanagetab-program-title" required placeholder="e.g. Youth Soccer Clinic" {...form.register('title')} />
      </div>
      <div>
        <label htmlFor="programsmanagetab-category" className="muted hint-label">Category</label>
        <select id="programsmanagetab-category" {...form.register('category')}>
          {categories.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </div>
      <div>
        <label htmlFor="programsmanagetab-age-group" className="muted hint-label">Age Group</label>
        <input id="programsmanagetab-age-group" placeholder="e.g. Ages 6-12" {...form.register('age_group')} />
      </div>
      <div>
        <label htmlFor="programsmanagetab-location" className="muted hint-label">Location</label>
        <input id="programsmanagetab-location" placeholder="e.g. North Park Field A" {...form.register('location')} />
      </div>
      <div>
        <label htmlFor="programsmanagetab-instructor" className="muted hint-label">Instructor</label>
        <input id="programsmanagetab-instructor" placeholder="Instructor name" {...form.register('instructor')} />
      </div>
      <div>
        <label htmlFor="programsmanagetab-schedule-summary" className="muted hint-label">Schedule Summary</label>
        <input id="programsmanagetab-schedule-summary" placeholder="e.g. Sat 9:00 AM to 11:00 AM" {...form.register('schedule_summary')} />
      </div>
    </>
  );
}
