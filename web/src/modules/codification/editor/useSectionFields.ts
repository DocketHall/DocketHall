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


import { useState } from 'react';
import type { SectionValues, TreeSection } from '../types.js';

function savedFields(section: TreeSection): SectionValues {
  return {
    section_number: section.section_number || '',
    article: section.article || '',
    title: section.title || '',
    ordinance_ref: section.ordinance_ref || '',
    effective_date: section.effective_date || '',
    summary: section.summary || '',
    body: section.body || '',
    source_pdf_url: section.source_pdf_url || '',
    is_published: !!section.is_published,
  };
}

/** The form's fields, and the copy the server holds. */
export type SectionForm = ReturnType<typeof useSectionFields>;

export function useSectionFields(section: TreeSection) {
  // The copy on the server as this editor last saw it: saves send only what differs from it
  const [saved, setSaved] = useState(() => ({ fields: savedFields(section), updatedAt: section.updated_at || '' }));
  const [secNum, setSecNum] = useState(section.section_number);
  const [article, setArticle] = useState(section.article || '');
  const [title, setTitle] = useState(section.title);
  const [ordinance, setOrdinance] = useState(section.ordinance_ref || '');
  const [effDate, setEffDate] = useState(section.effective_date || '');
  const [summary, setSummary] = useState(section.summary || '');
  const [body, setBody] = useState(section.body || '');
  const [sourceUrl, setSourceUrl] = useState(section.source_pdf_url || '');
  const [published, setPublished] = useState(!!section.is_published);

  /** Record what the server now holds, so later saves compare against it. */
  const noteSaved = (fields: Partial<SectionValues>, updatedAt?: string) => {
    setSaved((prev) => ({ fields: { ...prev.fields, ...fields }, updatedAt: updatedAt || prev.updatedAt }));
  };

  /** The form as it would be saved. */
  const current: SectionValues = {
    section_number: secNum.trim(),
    article: article.trim(),
    title: title.trim(),
    ordinance_ref: ordinance.trim(),
    effective_date: effDate.trim(),
    summary: summary.trim(),
    body,
    source_pdf_url: sourceUrl.trim(),
    is_published: published,
  };
  // Stray spaces in the stored copy are not something the user changed.
  const stored = (key: keyof SectionValues) => (key === 'body' || typeof saved.fields[key] !== 'string' ? saved.fields[key] : saved.fields[key].trim());
  // Object.keys widens to string; these are the keys of `current`.
  const dirty = (Object.keys(current) as (keyof SectionValues)[]).some((key) => current[key] !== stored(key));

  const fillBlankMetadata = (res: { ordinance_ref?: string; effective_date?: string }) => {
    if (!ordinance.trim() && res.ordinance_ref) setOrdinance(res.ordinance_ref);
    if (!effDate.trim() && res.effective_date) setEffDate(res.effective_date);
  };

  return {
    saved, secNum, setSecNum, article, setArticle, title, setTitle, ordinance, setOrdinance,
    effDate, setEffDate, summary, setSummary, body, setBody, sourceUrl, setSourceUrl,
    published, setPublished, current, dirty, noteSaved, fillBlankMetadata,
  };
}
