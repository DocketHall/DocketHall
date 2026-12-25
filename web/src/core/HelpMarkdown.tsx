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
import type { ReactNode } from 'react';
import type { Components } from 'react-markdown';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { normalizeSafeHref, outsideHost, textOf } from './MarkdownMessage.jsx';
import { sameSiteImageSrc } from './safeUrl.js';

/** A link from one guide to another is written as `other-guide.md#heading`, which also works on GitHub. */
const GUIDE_LINK = /^(?:\.\/)?([a-z0-9][a-z0-9-]*)\.md(?:#([a-z0-9-]+))?$/;

const headingId = (text: unknown) => String(text).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');

export const guideUrl = (slug: string, anchor?: string) => `/app/help/${slug}${anchor ? `#${anchor}` : ''}`;

/** Word processors paste a non-breaking space after a marker, which Markdown does not read as one. */
const tidy = (body: unknown) => String(body || '').replace(/^([^\S\n]*(?:#{1,6}|[-*]|\d+\.))\u00a0/gm, '$1 ');

/** The `##` headings of a guide, for its table of contents. */
export function guideSections(body?: string | null) {
  return tidy(body)
    .split('\n')
    .map((line) => line.trimEnd().match(/^##\s+(\S.*)$/))
    .filter((match) => match !== null)
    .map(([, title]) => ({ title: title.replace(/[*`]/g, ''), id: headingId(title) }));
}

/**
 * Markdown headings start one level down: the page and the guide title take the first two.
 * A link to a guide that is not among `guides`, those this reader can open, is shown as its words only.
 */
interface HelpMarkdownProps {
  body?: string | null;
  guides: { slug: string }[];
  onOpenGuide: (slug: string, anchor?: string) => void;
}

export default function HelpMarkdown({ body, guides, onOpenGuide }: HelpMarkdownProps) {
  const heading = (tag: string) => function Heading({ children }: { children?: ReactNode }) {
    return React.createElement(tag, { id: headingId(textOf(children)) }, children);
  };
  const components: Components = {
    h1: heading('h3'),
    h2: heading('h3'),
    h3: heading('h4'),
    a: ({ href, children }) => {
      const guide = String(href || '').match(GUIDE_LINK);
      if (guide) {
        const [, slug, anchor] = guide;
        if (!guides.some((g) => g.slug === slug)) return <>{children}</>;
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
      // Staff may link to any site, so the reader is told which one it is.
      const host = outsideHost(safe, textOf(children));
      return <a href={safe} target="_blank" rel="noreferrer">{children}{host && ` (${host})`}<span className="sr-only"> (opens in new tab)</span></a>;
    },
    img: ({ src, alt }) => {
      const safe = sameSiteImageSrc(src);
      return safe ? <img src={safe} alt={alt || ''} /> : <span>{alt || ''}</span>;
    },
    table: ({ children }) => (
      <div className="scroll-x" role="region" aria-label="Guide data" tabIndex={0}><table aria-label="Guide data">{children}</table></div>
    ),
  };
  return (
    <div className="rich-content column-narrow">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>{tidy(body)}</ReactMarkdown>
    </div>
  );
}
