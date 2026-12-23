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

const FRAME = { width: '100%', height: '55vh', border: '1px solid var(--border, #e2e8f0)', borderRadius: '8px' };

function ConvertedText({ pages }) {
  return (
    <div
      role="region"
      aria-label="Converted text"
      tabIndex={0}
      className="u-max-height-55vh u-overflow-y-auto u-padding-0p85rem u-border-1px-solid-var-border-e2e8f0 u-border-radius-8px u-background-white u-line-height-1p55"
    >
      <article className="accessible-pdf-doc">
        {(pages || []).map((pg) => (
          <section key={pg.page} aria-label={`Page ${pg.page}`}>
            <h3>Page {pg.page}</h3>
            {pg.paragraphs && pg.paragraphs.length > 0 ? (
              pg.paragraphs.map((para, idx) => (
                <p key={idx} className="u-white-space-pre-line">{para}</p>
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

/** The accessible version, beside the source PDF when that is asked for. */
export default function PreviewPanes({ htmlPreview, splitView, sourceUrl, uploadBlobUrl }) {
  const beside = splitView && (sourceUrl || uploadBlobUrl);
  const framed = htmlPreview.saved || htmlPreview.from_tags || htmlPreview.editing;
  return (
    <div className="u-display-grid u-gap-0p75rem u-margin-top-0p6rem" style={{ gridTemplateColumns: beside ? 'repeat(auto-fit, minmax(260px, 1fr))' : 'minmax(0, 1fr)' }}>
      {beside && <iframe title="Original source PDF" src={sourceUrl || uploadBlobUrl} style={FRAME} />}
      {framed ? (
        <iframe
          title={htmlPreview.saved ? 'Saved accessible version' : 'Preview of the unsaved version'}
          sandbox=""
          srcDoc={htmlPreview.html}
          style={{ ...FRAME, background: 'var(--c-white)' }}
        />
      ) : <ConvertedText pages={htmlPreview.pages} />}
    </div>
  );
}
