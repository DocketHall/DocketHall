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
import { sameSiteImageSrc } from '../../../core/safeUrl.js';
import { HighlightText } from './HighlightText.jsx';
import { slugifyAnchor } from './slug.js';
import type { ReactNode } from 'react';
import type { CrossRefProps } from '../types.js';

const CROSS_REF_RE = /((?:§+|Sections?|Secs?\.?|Chapters?|Ch\.?)\s*([0-9]+[A-Za-z]?(?:[-.][0-9A-Za-z]+)*))/gi;

function renderCrossRefSegment(
  str: string,
  sectionMap: CrossRefProps['sectionMap'],
  currentSectionId: CrossRefProps['currentSectionId'],
  onSelectSection: CrossRefProps['onSelectSection'],
  query: string | undefined,
  keyPrefix: string,
) {
  const nodes: ReactNode[] = [];
  let lastIdx = 0;
  let match;
  CROSS_REF_RE.lastIndex = 0;
  while ((match = CROSS_REF_RE.exec(str)) !== null) {
    const fullMatch = match[1];
    const refNum = match[2].toLowerCase();
    let target = sectionMap?.get(refNum);
    let anchorId = null;
    if (!target && refNum.includes('.')) {
      const baseNum = refNum.split('.')[0];
      target = sectionMap?.get(baseNum);
      if (target) anchorId = slugifyAnchor(refNum);
    }
    if (!target || (target.id === currentSectionId && !anchorId)) continue;
    if (match.index > lastIdx) {
      nodes.push(
        <HighlightText key={`${keyPrefix}-t-${lastIdx}`} text={str.slice(lastIdx, match.index)} query={query} />,
      );
    }
    nodes.push(
      <button
        key={`${keyPrefix}-r-${match.index}`}
        type="button"
        className="link-btn"
        title={`Jump to Section ${target.section_number}: ${target.title}`}
        onClick={() => onSelectSection?.(target, anchorId)}
      >
        <HighlightText text={fullMatch} query={query} />
      </button>,
    );
    lastIdx = match.index + fullMatch.length;
  }
  if (lastIdx < str.length) {
    nodes.push(<HighlightText key={`${keyPrefix}-t-${lastIdx}`} text={str.slice(lastIdx)} query={query} />);
  }
  return nodes;
}

export function LinkedCodeBody({ text, sectionMap, currentSectionId, onSelectSection, query }: CrossRefProps & { text?: string }) {
  const str = String(text || '');
  if (!str) return null;
  // It stops at the next "[" or "](", so a long run of them cannot freeze the page.
  const imgSplitRe = /(!\[[^[\]]*\]\((?:(?!\]\()[^)\s])+\))/g;
  const parts = str.split(imgSplitRe);
  if (parts.length === 1) {
    return <>{renderCrossRefSegment(str, sectionMap, currentSectionId, onSelectSection, query, 'x')}</>;
  }
  return (
    <>
      {parts.map((part, idx) => {
        const m = part.match(/^!\[([^\]]*)\]\(([^)\s]+)\)$/);
        const src = m && sameSiteImageSrc(m[2]);
        if (src) {
          return (
            <img
              key={`img-${idx}`}
              src={src}
              alt={m[1].trim()}
            />
          );
        }
        return (
          <React.Fragment key={`seg-${idx}`}>
            {renderCrossRefSegment(part, sectionMap, currentSectionId, onSelectSection, query, `p${idx}`)}
          </React.Fragment>
        );
      })}
    </>
  );
}
