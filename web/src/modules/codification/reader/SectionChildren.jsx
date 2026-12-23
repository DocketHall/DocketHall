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
import { renderContinuousSection } from './continuousSection.jsx';
import { formatNodePrefix } from './format.js';

function ChildItem({ node: chNode, parent: activeSection, openSection }) {
  return (
    <button
      type="button"
      className="code-lib-parent-item"
      onClick={() =>
        openSection({
          ...chNode,
          chapter_id: activeSection.chapter_id,
          chapter_prefix: activeSection.chapter_prefix,
          chapter_title: activeSection.chapter_title,
        })
      }
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 8 }}>
        <strong style={{ color: 'var(--cd-primary)' }}>
          {formatNodePrefix(chNode)} — {chNode.title}
        </strong>
        {(chNode.children || []).length > 0 && (
          <span className="muted" style={{ fontSize: '.78rem' }}>
            {chNode.children.length} items
          </span>
        )}
      </div>
      {(chNode.summary || chNode.body) && (
        <div className="muted" style={{ fontSize: '.84rem', marginTop: 3 }}>
          {(chNode.summary || chNode.body).replace(/\s+/g, ' ').slice(0, 150)}
          {(chNode.summary || chNode.body).length > 150 ? '…' : ''}
        </div>
      )}
    </button>
  );
}

export default function SectionChildren({
  activeSection,
  activeChapter,
  inlineAllChildren,
  setInlineAllChildren,
  allSectionsMap,
  q,
  copiedKey,
  copySectionLink,
  openSection,
  companionIds,
}) {
  return (
    <div style={{ marginTop: activeSection.body ? '1.15rem' : 0 }}>
      <div className="between" style={{ marginBottom: '.65rem' }}>
        <h2 style={{ margin: 0, fontSize: '1.05rem' }}>
          Subsections in {activeSection.section_number} ({activeSection.children.length})
        </h2>
        <button
          type="button"
          className="btn sm code-lib-no-print"
          aria-pressed={inlineAllChildren}
          onClick={() => setInlineAllChildren((v) => !v)}
        >
          {inlineAllChildren ? 'Show Index Only' : `Read All ${activeSection.children.length} Sections Together`}
        </button>
      </div>

      {!inlineAllChildren ? (
        <div className="code-lib-parent-list">
          {activeSection.children.map((chNode) => (
            <ChildItem key={chNode.id} node={chNode} parent={activeSection} openSection={openSection} />
          ))}
        </div>
      ) : (
        <div style={{ display: 'grid', gap: '1.35rem', marginTop: '.75rem' }}>
          {activeSection.children.map((chNode) =>
            renderContinuousSection(
              chNode,
              activeChapter || { id: activeSection.chapter_id, code_prefix: activeSection.chapter_prefix, title: activeSection.chapter_title },
              allSectionsMap,
              q,
              copiedKey,
              copySectionLink,
              openSection,
              companionIds,
              1,
            ),
          )}
        </div>
      )}
    </div>
  );
}
