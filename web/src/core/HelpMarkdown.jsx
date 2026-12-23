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
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { normalizeSafeHref, sameSiteImageSrc } from './MarkdownMessage.jsx';

/** A link from one guide to another is written as `other-guide.md#heading`, which also works on GitHub. */
const GUIDE_LINK = /^(?:\.\/)?([a-z0-9][a-z0-9-]*)\.md(?:#([a-z0-9-]+))?$/;

export const headingId = (text) => String(text).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');

export const guideUrl = (slug, anchor) => `/app/help/${slug}${anchor ? `#${anchor}` : ''}`;

/** Word processors paste a non-breaking space after a marker, which Markdown does not read as one. */
const tidy = (body) => String(body || '').replace(/^(\s*(?:#{1,6}|[-*]|\d+\.))\u00a0/gm, '$1 ');

/** The `##` headings of a guide, for its table of contents. */
export function guideSections(body) {
  return tidy(body)
    .split('\n')
    .map((line) => line.match(/^##\s+(.+?)\s*$/))
    .filter(Boolean)
    .map(([, title]) => ({ title: title.replace(/[*`]/g, ''), id: headingId(title) }));
}

const textOf = (children) => React.Children.toArray(children)
  .map((child) => (React.isValidElement(child)
    ? textOf(/** @type {import('react').ReactElement<{ children?: unknown }>} */ (child).props.children)
    : String(child)))
  .join('');

/** Markdown headings start one level down: the page and the guide title take the first two. */
export default function HelpMarkdown({ body, onOpenGuide }) {
  const heading = (tag) => function Heading({ children }) {
    return React.createElement(tag, { id: headingId(textOf(children)) }, children);
  };
  const components = {
    h1: heading('h3'),
    h2: heading('h3'),
    h3: heading('h4'),
    a: ({ href, children }) => {
      const guide = String(href || '').match(GUIDE_LINK);
      if (guide) {
        const [, slug, anchor] = guide;
        return (
          <a
            href={guideUrl(slug, anchor)}
            onClick={(e) => {
              if (e.metaKey || e.ctrlKey || e.shiftKey) return;
              e.preventDefault();
              onOpenGuide(slug, anchor);
            }}
          >
            {children}
          </a>
        );
      }
      const safe = normalizeSafeHref(href);
      if (!safe) return <>{children}</>;
      if (safe.startsWith('#')) return <a href={safe}>{children}</a>;
      return <a href={safe} target="_blank" rel="noreferrer">{children}<span className="sr-only"> (opens in new tab)</span></a>;
    },
    img: ({ src, alt }) => {
      const safe = sameSiteImageSrc(src);
      return safe ? <img src={safe} alt={alt || ''} /> : <span>{alt || ''}</span>;
    },
    table: ({ children }) => (
      <div className="help-table" role="region" aria-label="Guide data" tabIndex={0}><table aria-label="Guide data">{children}</table></div>
    ),
  };
  return (
    <div className="help-body">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>{tidy(body)}</ReactMarkdown>
    </div>
  );
}
