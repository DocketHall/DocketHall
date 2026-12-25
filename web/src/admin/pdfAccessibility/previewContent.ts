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

import type { Companion, HtmlPreview } from './types.js';


const TOKEN_RE = /(\$\d[\d,]*(?:\.\d{2})?|\b\d{1,2}\/\d{1,2}\/\d{2,4}\b|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}\b)/gi;

function extractRiskTokens(text: string | null) {
  const matches = String(text || '').match(TOKEN_RE) || [];
  return Array.from(new Set(matches.map((m) => m.trim()))).slice(0, 18);
}

function htmlToText(html: string | undefined) {
  const doc = new DOMParser().parseFromString(String(html || ''), 'text/html');
  return Array.from(doc.body.querySelectorAll('h1,h2,h3,h4,h5,h6,p,li,th,td,caption')).map((el) => el.textContent).join(' ')
    || doc.body.textContent;
}

/** A saved companion in the shape the preview dialog shows. */
export function savedPreview(companion: Companion): HtmlPreview {
  return {
    saved: true,
    title: companion.title,
    page_count: companion.source_page_count,
    used_ocr: companion.used_ocr,
    html: companion.html_content,
    warnings: companion.conversion_warnings,
  };
}

/** Whether the HTML in the editor differs from what was loaded into it. */
export function isEdited(htmlPreview: HtmlPreview | null) {
  return Boolean(htmlPreview && !htmlPreview.saved && 'loaded_html' in htmlPreview && htmlPreview.html !== htmlPreview.loaded_html);
}

/** Amounts and dates in the previewed text, which conversion can get wrong. */
export function riskTokensOf(htmlPreview: HtmlPreview | null) {
  if (!htmlPreview) return [];
  if (htmlPreview.saved) return extractRiskTokens(htmlToText(htmlPreview.html));
  return extractRiskTokens((htmlPreview.pages || []).map((p) => (p.paragraphs || []).join(' ')).join(' '));
}
