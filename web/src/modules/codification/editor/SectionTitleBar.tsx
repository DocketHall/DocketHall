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
import type { Ref } from 'react';
import type { TreeSection } from '../types.js';
import type { SectionForm } from './useSectionFields.js';

interface SectionTitleBarProps {
  section: TreeSection;
  saved: SectionForm['saved'];
  headingRef: Ref<HTMLHeadingElement>;
  onBack?: () => void;
}

export default function SectionTitleBar({ section, saved, headingRef, onBack }: SectionTitleBarProps) {
  return (
    <div className="between gap-below">
      <div className="cluster-tight">
        <button type="button" className="btn sm" onClick={onBack}><span aria-hidden="true">←</span> Back to Code Chapters</button>
        <h1 ref={headingRef} tabIndex={-1} className="flush">Section {saved.fields.section_number} — {saved.fields.title}</h1>
      </div>
      <div className="actions">
        <a className="btn sm" href={`/api/codification/sections/${section.id}/pdf`} target="_blank" rel="noreferrer">View Section PDF<span className="sr-only"> (opens in new tab)</span></a>
        <a className="btn sm" href={`/code?sec=${encodeURIComponent(saved.fields.section_number)}`} target="_blank" rel="noreferrer">Public Reader<span className="sr-only"> (opens in new tab)</span></a>
      </div>
    </div>
  );
}
