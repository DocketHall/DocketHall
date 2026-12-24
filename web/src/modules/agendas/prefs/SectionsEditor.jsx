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
import { holdFocus } from '../../../core/holdFocus.js';

/** Suggested section headings. */
export default function SectionsEditor({ prefs }) {
  const { sections, setSections, newSection, setNewSection } = prefs;
  return (
    <>
      <h2 className="u-m-1rem-0-p4rem u-fs-100">Agenda Sections</h2>
      <p className="muted u-m-0-0-p6rem">
        Suggested section headings when adding or editing agenda items (e.g. Consent, Old Business, New Business).
      </p>
      <div className="u-display-flex u-wrap-wrap u-gap-45 u-mb-65">
        {sections.map((s, idx) => (
          <span key={s} className="badge neutral u-display-inline-flex u-items-center u-gap-35 u-p-p25rem-p55rem u-fs-85">
            {s}
            <button
              type="button"
              aria-label={`Remove ${s}`}
              className="u-border-0 u-bg-transparent u-cursor-pointer u-fw-700 u-minw-24px u-minh-24px u-display-inline-flex u-items-center u-justify-center u-p-0 u-leading-1"
              data-focus-group="pref-section"
                onClick={(e) => { const restore = holdFocus(e.currentTarget); setSections(prev => prev.filter((_, i) => i !== idx)); restore(); }}
            >
              &times;
            </button>
          </span>
        ))}
      </div>
      <div className="row u-mb-110">
        <div className="field u-minw-220px">
          <label className="labelled-field">
            <span>Add section</span>
            <input aria-label="Add section (e.g. Executive Session)"
              placeholder="Add section (e.g. Executive Session)"
              value={newSection}
              onChange={(e) => setNewSection(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  const v = newSection.trim();
                  if (v && !sections.includes(v)) setSections(prev => [...prev, v]);
                  setNewSection('');
                }
              }}
            />
          </label>
        </div>
        <button
          type="button"
          className="btn sm"
          onClick={() => {
            const v = newSection.trim();
            if (v && !sections.includes(v)) setSections(prev => [...prev, v]);
            setNewSection('');
          }}
        >
          Add Section
        </button>
      </div>
    </>
  );
}
