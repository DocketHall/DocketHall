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
import { CodeTable } from './CodeTable.jsx';
import { HighlightText } from './HighlightText.jsx';
import { LinkedCodeBody } from './LinkedCodeBody.jsx';
import { parseStructuredCodeBody } from './parseCodeBody.js';

function ArticleHeading({ blk, query }) {
  return (
    <h4 className="code-lib-article-heading">
      <HighlightText text={blk.label} query={query} />
    </h4>
  );
}

function Subsection({ blk, sectionMap, currentSectionId, onSelectSection, query, onCopyAnchor }) {
  return (
    <div id={blk.id} className="code-lib-subsection">
      <div className="code-lib-subsection-head">
        <h3 style={{ display: 'inline', margin: 0, fontSize: 'inherit' }}>
          <strong className="code-lib-sub-num">
            <HighlightText text={blk.number} query={query} />
          </strong>{' '}
          <strong className="code-lib-sub-title">
            <HighlightText text={blk.heading} query={query} />
          </strong>
        </h3>
        {onCopyAnchor && (
          <button
            type="button"
            className="code-lib-anchor-btn"
            title={`Copy direct link to ${blk.number}`}
            aria-label={`Copy link to subsection ${blk.number}`}
            onClick={() => onCopyAnchor(blk.id)}
          >
            #
          </button>
        )}
      </div>
      {blk.text && (
        <p className="code-lib-subsection-text">
          <LinkedCodeBody
            text={blk.text}
            sectionMap={sectionMap}
            currentSectionId={currentSectionId}
            onSelectSection={onSelectSection}
            query={query}
          />
        </p>
      )}
    </div>
  );
}

function Figure({ blk }) {
  return (
    <figure className="code-lib-figure" style={{ margin: '0.85rem 0', textAlign: 'center' }}>
      <img
        src={blk.url}
        alt={blk.alt || ''}
        style={{ maxWidth: '100%', maxHeight: '520px', borderRadius: 6, border: '1px solid var(--cd-slate-300)' }}
      />
      {blk.caption && (
        <figcaption style={{ fontSize: '.84rem', color: 'var(--cd-slate-600)', fontStyle: 'italic', marginTop: '.35rem' }}>
          {blk.caption}
        </figcaption>
      )}
    </figure>
  );
}

function Clause({ blk, sectionMap, currentSectionId, onSelectSection, query }) {
  return (
    <div className={`code-lib-clause code-lib-clause-l${blk.level}`}>
      <span className="code-lib-clause-marker">{blk.marker}</span>
      <div className="code-lib-clause-body">
        <LinkedCodeBody
          text={blk.text}
          sectionMap={sectionMap}
          currentSectionId={currentSectionId}
          onSelectSection={onSelectSection}
          query={query}
        />
      </div>
    </div>
  );
}

/** @param {{ blk: any, tableName: (blk: any) => string, onCopyAnchor: any, sectionMap: any, currentSectionId: any, onSelectSection: any, query: string }} props */
function Block({ blk, tableName, onCopyAnchor, ...links }) {
  const { query } = links;
  switch (blk.type) {
    case 'article':
      return <ArticleHeading blk={blk} query={query} />;
    case 'history':
      return (
        <p className="code-lib-history">
          <HighlightText text={blk.text} query={query} />
        </p>
      );
    case 'ordaining':
      return (
        <p className="code-lib-ordaining">
          <HighlightText text={blk.text} query={query} />
        </p>
      );
    case 'subsection':
      return <Subsection blk={blk} onCopyAnchor={onCopyAnchor} {...links} />;
    case 'image':
      return <Figure blk={blk} />;
    case 'table':
      return <CodeTable blk={blk} name={tableName(blk)} {...links} />;
    case 'clause':
      return <Clause blk={blk} {...links} />;
    default:
      return (
        <p className="code-lib-para">
          <LinkedCodeBody text={blk.text} {...links} />
        </p>
      );
  }
}

/**
 * @param {object} props
 * @param {string} props.text
 * @param {Map<string, any>} [props.sectionMap]
 * @param {number} [props.currentSectionId]
 * @param {(section: any, anchorId?: string) => void} [props.onSelectSection]
 * @param {string} [props.query]
 * @param {(anchorId: string) => void} [props.onCopyAnchor]
 * @param {string} [props.tableContext]
 */
export function StructuredCodeBody({
  text,
  sectionMap,
  currentSectionId,
  onSelectSection,
  query = '',
  onCopyAnchor,
  tableContext = '',
}) {
  const blocks = parseStructuredCodeBody(text);
  if (!blocks.length) return null;
  // Each table needs its own name: the line that introduces it, else the section and its position.
  const tables = blocks.filter((b) => b.type === 'table');
  const tableName = (blk) => {
    if (blk.caption) return blk.caption;
    const base = tableContext ? `Table in ${tableContext}` : 'City code table';
    return tables.length > 1 ? `${base}, ${tables.indexOf(blk) + 1} of ${tables.length}` : base;
  };
  return (
    <div className="code-lib-body">
      {blocks.map((blk, idx) => (
        <Block
          key={idx}
          blk={blk}
          tableName={tableName}
          sectionMap={sectionMap}
          currentSectionId={currentSectionId}
          onSelectSection={onSelectSection}
          query={query}
          onCopyAnchor={onCopyAnchor}
        />
      ))}
    </div>
  );
}
