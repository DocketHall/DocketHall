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

/** Number, title, references and summary. */
export default function SectionFields({ form }) {
  const {
    secNum, setSecNum, title, setTitle, article, setArticle, ordinance, setOrdinance,
    effDate, setEffDate, sourceUrl, setSourceUrl, summary, setSummary,
  } = form;
  return (
    <>
      <div className="row" style={{ marginBottom: '.75rem' }}>
        <div className="field" style={{ minWidth: '110px' }}>
          <label htmlFor="sectioneditor-section">Section # (required)</label>
          <input id="sectioneditor-section" required name="section_number" value={secNum} onChange={(e) => setSecNum(e.target.value)} />
        </div>
        <div className="field" style={{ flex: 2, minWidth: '210px' }}>
          <label htmlFor="sectioneditor-section-title">Section Title (required)</label>
          <input id="sectioneditor-section-title" required name="title" value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
        <div className="field" style={{ flex: 1, minWidth: '210px' }}>
          <label htmlFor="sectioneditor-article-division-optional">Article / Division (optional)</label>
          <input id="sectioneditor-article-division-optional" placeholder="e.g. Article I — In General" name="article" value={article} onChange={(e) => setArticle(e.target.value)} />
        </div>
        <div className="field" style={{ minWidth: '130px' }}>
          <label htmlFor="sectioneditor-ordinance-ref">Ordinance Ref</label>
          <input id="sectioneditor-ordinance-ref" placeholder="e.g. Ord. 2024-03" name="ordinance_ref" value={ordinance} onChange={(e) => setOrdinance(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="sectioneditor-effective-date">Effective Date</label>
          <input id="sectioneditor-effective-date" type="date" name="effective_date" value={effDate} onChange={(e) => setEffDate(e.target.value)} />
        </div>
      </div>

      <div className="field" style={{ marginBottom: '.75rem' }}>
        <label htmlFor="sectioneditor-official-pdf-url-external-or">Official PDF URL (external or fallback)</label>
        <input id="sectioneditor-official-pdf-url-external-or" placeholder="https://..." name="source_pdf_url" value={sourceUrl} onChange={(e) => setSourceUrl(e.target.value)} />
      </div>

      <div className="field" style={{ marginBottom: '.75rem' }}>
        <label htmlFor="sectioneditor-in-plain-english-optional-re">In Plain English (optional resident summary)</label>
        <input id="sectioneditor-in-plain-english-optional-re" placeholder="e.g., Sheds under 144 sq ft need a Zoning Permit and must sit back from lot lines." name="summary" value={summary} onChange={(e) => setSummary(e.target.value)} />
      </div>
    </>
  );
}
