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
import type usePrefsForm from './usePrefsForm.js';

interface SectionsEditorProps {
  prefs: ReturnType<typeof usePrefsForm>;
}

/** Suggested section headings. */
export default function SectionsEditor({ prefs }: SectionsEditorProps) {
  const { sections, setSections, newSection, setNewSection } = prefs;
  return (
    <>
      <h2 className="panel-title">Agenda Sections</h2>
      <p className="muted flush-top gap-below-sm">
        Suggested section headings when adding or editing agenda items (e.g. Consent, Old Business, New Business).
      </p>
      <div className="cluster gap-below">
        {sections.map((s, idx) => (
          <span key={s} className="badge neutral icon-label">
            {s}
            <button
              type="button"
              aria-label={`Remove ${s}`}
              className="icon-button"
              data-focus-group="pref-section"
                onClick={(e) => { const restore = holdFocus(e.currentTarget); setSections(prev => prev.filter((_, i) => i !== idx)); restore(); }}
            >
              &times;
            </button>
          </span>
        ))}
      </div>
      <div className="row gap-below">
        <div className="field field-lg">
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
