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
import type { Dispatch, SetStateAction } from 'react';
import type { ProgramDraft } from './programForm.js';

/** What the program is, where it meets and who runs it. */
export default function ProgramBasicFields({ form, setForm, categories }: {
  form: ProgramDraft;
  setForm: Dispatch<SetStateAction<ProgramDraft>>;
  categories: string[];
}) {
  return (
    <>
      <div>
        <label htmlFor="programsmanagetab-program-title" className="muted hint-label">Program Title<RequiredMark /></label>
        <input id="programsmanagetab-program-title" required value={form.title} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, title: value })); }} placeholder="e.g. Youth Soccer Clinic" />
      </div>
      <div>
        <label htmlFor="programsmanagetab-category" className="muted hint-label">Category</label>
        <select id="programsmanagetab-category" value={form.category} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, category: value })); }}>
          {categories.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </div>
      <div>
        <label htmlFor="programsmanagetab-age-group" className="muted hint-label">Age Group</label>
        <input id="programsmanagetab-age-group" value={form.age_group} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, age_group: value })); }} placeholder="e.g. Ages 6-12" />
      </div>
      <div>
        <label htmlFor="programsmanagetab-location" className="muted hint-label">Location</label>
        <input id="programsmanagetab-location" value={form.location} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, location: value })); }} placeholder="e.g. North Park Field A" />
      </div>
      <div>
        <label htmlFor="programsmanagetab-instructor" className="muted hint-label">Instructor</label>
        <input id="programsmanagetab-instructor" value={form.instructor} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, instructor: value })); }} placeholder="Instructor name" />
      </div>
      <div>
        <label htmlFor="programsmanagetab-schedule-summary" className="muted hint-label">Schedule Summary</label>
        <input id="programsmanagetab-schedule-summary" value={form.schedule_summary} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, schedule_summary: value })); }} placeholder="e.g. Sat 9:00 AM to 11:00 AM" />
      </div>
    </>
  );
}
