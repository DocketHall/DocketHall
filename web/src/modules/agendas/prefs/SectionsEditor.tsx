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
import { useWatch } from 'react-hook-form';
import Tag from '../../../core/Tag.jsx';
import { holdFocus } from '../../../core/holdFocus.js';
import AddName from './AddName.jsx';
import type { ListEditorProps } from './prefsFields.js';

/** Suggested section headings. */
export default function SectionsEditor({ form, adding, onAdding }: ListEditorProps) {
  const sections = useWatch({ control: form.control, name: 'sections' });
  return (
    <>
      <h2 className="panel-title">Agenda Sections</h2>
      <p className="muted flush-top gap-below-sm">
        Suggested section headings when adding or editing agenda items (e.g. Consent, Old Business, New Business).
      </p>
      <div className="cluster gap-below">
        {sections.map((s, idx) => (
          <Tag key={s} className="icon-label">
            {s}
            <button
              type="button"
              aria-label={`Remove ${s}`}
              className="icon-button"
              data-focus-group="pref-section"
                onClick={(e) => { const restore = holdFocus(e.currentTarget); form.set('sections', sections.filter((_, i) => i !== idx)); restore(); }}
            >
              &times;
            </button>
          </Tag>
        ))}
      </div>
      <AddName
        kind="section"
        label="Add section"
        hint="Add section (e.g. Executive Session)"
        buttonLabel="Add Section"
        value={adding.section}
        onChange={(section) => onAdding({ section })}
        names={sections}
        onAdd={(name) => form.set('sections', [...sections, name])}
      />
    </>
  );
}
