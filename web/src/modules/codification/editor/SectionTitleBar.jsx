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

export default function SectionTitleBar({ section, saved, headingRef, onBack }) {
  return (
    <div className="between" style={{ marginBottom: '.85rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '.65rem', flexWrap: 'wrap' }}>
        <button type="button" className="btn sm" onClick={onBack}><span aria-hidden="true">←</span> Back to Code Chapters</button>
        <h1 ref={headingRef} tabIndex={-1} style={{ margin: 0 }}>Section {saved.fields.section_number} — {saved.fields.title}</h1>
      </div>
      <div className="actions">
        <a className="btn sm" href={`/api/codification/sections/${section.id}/pdf`} target="_blank" rel="noreferrer">View Section PDF<span className="sr-only"> (opens in new tab)</span></a>
        <a className="btn sm" href={`/code?sec=${encodeURIComponent(saved.fields.section_number)}`} target="_blank" rel="noreferrer">Public Reader<span className="sr-only"> (opens in new tab)</span></a>
      </div>
    </div>
  );
}
