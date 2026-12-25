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

interface AnswerListProps {
  sections: { id: string; title: string; fixed?: boolean; answers: [string, string | undefined][] }[];
  onChange: (sectionId: string) => void;
}

/**
 * What somebody typed in a form, shown back to them before it is sent. Each section has a Change button
 * that returns to that part of the form. The page around it has the heading and the send button.
 * `fixed` sections cannot be changed.
 */
export default function AnswerList({ sections, onChange }: AnswerListProps) {
  return sections.map(({ id, title, fixed, answers }) => (
    <section key={id} className="answer-section" aria-label={title}>
      <div className="between">
        <h2>{title}</h2>
        {!fixed && (
          <button type="button" className="link-btn" aria-label={`Change ${title}`} onClick={() => onChange(id)}>
            Change
          </button>
        )}
      </div>
      <dl>
        {answers.map(([label, text], index) => (
          <div key={`${label}-${index}`}>
            <dt>{label}</dt>
            <dd>{(text || '').trim() || <span className="muted">Not provided</span>}</dd>
          </div>
        ))}
      </dl>
    </section>
  ));
}
