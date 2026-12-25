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
import type {
  ArticleBlock, ClauseBlock, CodeBlock, CrossRefProps, ImageBlock, SubsectionBlock, TableBlock,
} from '../types.js';

function ArticleHeading({ blk, query }: { blk: ArticleBlock; query: string }) {
  return (
    <h4 className="kicker ruled">
      <HighlightText text={blk.label} query={query} />
    </h4>
  );
}

function Subsection({ blk, sectionMap, currentSectionId, onSelectSection, query, onCopyAnchor }: LinkProps & { blk: SubsectionBlock; onCopyAnchor?: (anchorId: string) => void }) {
  return (
    <div id={blk.id} className="code-lib-subsection">
      <div className="cluster-center">
        <h3>
          <strong className="text-accent">
            <HighlightText text={blk.number} query={query} />
          </strong>{' '}
          <strong>
            <HighlightText text={blk.heading} query={query} />
          </strong>
        </h3>
        {onCopyAnchor && (
          <button
            type="button"
            className="icon-button text-link code-lib-no-print"
            title={`Copy direct link to ${blk.number}`}
            aria-label={`Copy link to subsection ${blk.number}`}
            onClick={() => onCopyAnchor(blk.id)}
          >
            #
          </button>
        )}
      </div>
      {blk.text && (
        <p>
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

function Figure({ blk }: { blk: ImageBlock }) {
  return (
    <figure className="flush gap-below">
      <img
        src={blk.url}
        alt={blk.alt || ''}
      />
      {blk.caption && (
        <figcaption className="muted small-text">
          {blk.caption}
        </figcaption>
      )}
    </figure>
  );
}

function Clause({ blk, sectionMap, currentSectionId, onSelectSection, query }: LinkProps & { blk: ClauseBlock }) {
  return (
    <div className={`icon-row align-top code-lib-clause-l${blk.level}`}>
      <span className="strong nowrap">{blk.marker}</span>
      <div className="grow">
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

type LinkProps = CrossRefProps & { query: string };

interface BlockProps extends LinkProps {
  blk: CodeBlock;
  tableName: (blk: TableBlock) => string;
  onCopyAnchor?: (anchorId: string) => void;
}

function Block({ blk, tableName, onCopyAnchor, ...links }: BlockProps) {
  const { query } = links;
  switch (blk.type) {
    case 'article':
      return <ArticleHeading blk={blk} query={query} />;
    case 'history':
      return (
        <p className="muted small-text indent-rule">
          <HighlightText text={blk.text} query={query} />
        </p>
      );
    case 'ordaining':
      return (
        <p className="strong">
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
        <p>
          <LinkedCodeBody text={blk.text} {...links} />
        </p>
      );
  }
}

interface StructuredCodeBodyProps extends CrossRefProps {
  text: string;
  onCopyAnchor?: (anchorId: string) => void;
  tableContext?: string;
}

export function StructuredCodeBody({
  text,
  sectionMap,
  currentSectionId,
  onSelectSection,
  query = '',
  onCopyAnchor,
  tableContext = '',
}: StructuredCodeBodyProps) {
  const blocks = parseStructuredCodeBody(text);
  if (!blocks.length) return null;
  // Each table needs its own name: the line that introduces it, else the section and its position.
  const tables = blocks.filter((b): b is TableBlock => b.type === 'table');
  const tableName = (blk: TableBlock) => {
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
