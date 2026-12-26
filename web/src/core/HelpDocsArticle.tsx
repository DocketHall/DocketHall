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

/* One help guide, with its labels, buttons, table of contents and feedback. */

import React, { useMemo } from 'react';
import type { Ref } from 'react';
import type { HelpGuide } from './componentTypes.js';
import HelpFeedback from './HelpFeedback.jsx';
import HelpMarkdown, { guideSections, guideUrl } from './HelpMarkdown.jsx';
import { AUDIENCE_LABELS } from './HelpDocsAudiences.js';

interface HelpDocsArticleProps {
  doc: HelpGuide;
  guides: HelpGuide[];
  canManage: boolean;
  headingRef?: Ref<HTMLHeadingElement>;
  onEdit: (doc: HelpGuide) => void;
  onRemove: (doc: HelpGuide) => void;
  onOpenGuide: (slug: string, anchor?: string) => void;
}

export default function HelpDocsArticle({ doc, guides, canManage, headingRef, onEdit, onRemove, onOpenGuide }: HelpDocsArticleProps) {
  const sections = useMemo(() => guideSections(doc.body), [doc]);
  return (
    <article>
      <div className="between ruled gap-below">
        <div>
          <h2 ref={headingRef} className="feature-title">{doc.title}</h2>
          <div className="actions">
            <span className="badge neutral">
              {doc.category}
            </span>
            <span className="badge tone-neutral">
              {(AUDIENCE_LABELS as Record<string, string>)[doc.audience] || doc.audience}
            </span>
            {!doc.is_published && <span className="badge draft">Draft</span>}
            {canManage && doc.source === 'customized' && <span className="badge neutral">Your city’s version</span>}
          </div>
        </div>
        <div className="actions help-no-print">
          <button type="button" className="btn sm" onClick={() => window.print()}>Print</button>
          {canManage && (
            <>
              <button type="button" className="btn sm" onClick={() => onEdit(doc)}>Edit</button>
              {doc.source === 'customized' && (
                <button type="button" className="btn sm danger" onClick={() => onRemove(doc)}>Revert to built-in</button>
              )}
              {doc.source === 'city' && (
                <button type="button" className="btn sm danger" onClick={() => onRemove(doc)}>Delete</button>
              )}
            </>
          )}
        </div>
      </div>
      {canManage && doc.builtin_changed && (
        <p role="note" className="box-warn box-pad">
          The built-in guide has changed since your city edited it. Revert to read the new text, or edit and save to keep yours.
        </p>
      )}
      {sections.length > 3 && (
        <nav className="surface box-pad gap-below help-no-print" aria-label="In this guide">
          <strong>In this guide</strong>
          <ul className="help-list">
            {sections.map((section) => (
              <li key={section.id}>
                <a
                  href={guideUrl(doc.slug, section.id)}
                  onClick={(e) => { e.preventDefault(); onOpenGuide(doc.slug, section.id); }}
                >
                  {section.title}
                </a>
              </li>
            ))}
          </ul>
        </nav>
      )}
      <HelpMarkdown body={doc.body} guides={guides} onOpenGuide={onOpenGuide} />
      <HelpFeedback key={doc.slug} slug={doc.slug} />
    </article>
  );
}
