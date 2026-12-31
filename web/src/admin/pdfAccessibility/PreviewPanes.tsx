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
import type { HtmlPreview } from './types.js';

const FRAME: React.CSSProperties = { width: '100%', height: '55vh', border: '1px solid var(--cd-slate-200)', borderRadius: '8px' };

function ConvertedText({ pages }: { pages: HtmlPreview['pages'] }) {
  return (
    <div
      role="region"
      aria-label="Converted text"
      tabIndex={0}
      className="panel box-pad scroll-y keep-size"
    >
      <article className="accessible-pdf-doc">
        {(pages || []).map((pg) => (
          <section key={pg.page} aria-label={`Page ${pg.page}`}>
            <h3>Page {pg.page}</h3>
            {pg.paragraphs && pg.paragraphs.length > 0 ? (
              pg.paragraphs.map((para, idx) => (
                <p key={idx} className="keep-lines">{para}</p>
              ))
            ) : (
              <p><em>No extractable text on this page.</em></p>
            )}
          </section>
        ))}
      </article>
    </div>
  );
}

interface PreviewPanesProps {
  preview: HtmlPreview;
  /** The page as it is now, with what was typed. */
  html?: string;
  /** Where the source PDF is, when it is shown beside the page. */
  beside: string;
}

/** The web version, beside the source PDF when that is asked for. */
export default function PreviewPanes({ preview, html, beside }: PreviewPanesProps) {
  const framed = preview.saved || preview.from_tags || preview.editing;
  return (
    <div style={{ display: 'grid', gridTemplateColumns: beside ? 'repeat(auto-fit, minmax(260px, 1fr))' : 'minmax(0, 1fr)', gap: '.75rem', marginTop: '.6rem' }}>
      {beside && <iframe title="Original source PDF" src={beside} style={FRAME} />}
      {framed ? (
        <iframe
          title={preview.saved ? 'Saved web version' : 'Preview of the unsaved version'}
          sandbox=""
          srcDoc={html}
          style={{ ...FRAME, background: 'var(--cd-white)' }}
        />
      ) : <ConvertedText pages={preview.pages} />}
    </div>
  );
}
