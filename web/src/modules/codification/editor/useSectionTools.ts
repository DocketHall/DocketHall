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
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { uploadFile } from '../../../core/uploadFile.js';
import { warnPdf } from '../../../core/warnPdf.js';
import { counted } from '../../../core/words.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { SectionPdfOut, SectionPdfTextOut, SectionReformattedOut, SectionSplitOut } from '../../../core/apiTypes/index.js';
import type { SectionValues, TreeSection } from '../types.js';
import type { SectionForm } from './sectionValues.js';

interface SectionToolsOptions {
  section: TreeSection;
  form: SectionForm;
  /** What the server holds. */
  saved: SectionValues;
  /** The server has stored these fields without a press on Save. */
  onStored: (fields: Partial<SectionValues>) => void;
  /** Words for the revision log, unless somebody has written their own. */
  suggestSummary: (text: string) => void;
  /** What to check after a PDF was read. */
  setNotices: (notices: string[]) => void;
  showToast: ShowToast;
}

/** What changes the section's text without typing: splitting it, tidying it, and reading it from a PDF. */
export function useSectionTools({ section, form, saved, onStored, suggestSummary, setNotices, showToast }: SectionToolsOptions) {
  const [working, setWorking] = useState(false);
  const { getValues, set, setError } = form;

  const run = async (work: () => Promise<unknown>) => {
    setWorking(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      setError(err);
    } finally {
      setWorking(false);
    }
  };

  /** Put new text in the editor, and an ordinance and date that came with it where there is none yet. */
  const takeText = (body: string, found: { ordinance_ref?: string | null; effective_date?: string | null }) => {
    set('body', body);
    if (!getValues('ordinance_ref').trim() && found.ordinance_ref) set('ordinance_ref', found.ordinance_ref);
    if (!getValues('effective_date').trim() && found.effective_date) set('effective_date', found.effective_date);
  };

  const split = () => run(async () => {
    const res = await api<SectionSplitOut>(`/api/codification/sections/${section.id}/split?apply=true`, {
      method: 'POST',
      body: JSON.stringify({ body: getValues('body') }),
      opened: { body: saved.body },
    });
    if (!res.applied) {
      showToast('No sub-sections (e.g. 1., 2. or (a), (b)) detected to split', 'ok');
      return;
    }
    const body = res.preamble || '';
    takeText(body, res);
    onStored({ body, ordinance_ref: res.ordinance_ref || '', effective_date: res.effective_date || '' });
    showToast(`Split into ${counted(res.children_count, 'child section')} (${res.scheme})`, 'ok');
    await refresh('/api/codification');
  });

  const reformat = () => run(async () => {
    const res = await api<SectionReformattedOut>(`/api/codification/sections/${section.id}/reformat`, {
      method: 'POST',
      body: JSON.stringify({ body: getValues('body') }),
    });
    if (!res.body) return;
    takeText(res.body, res);
    suggestSummary('Cleaned & formatted code structure');
    showToast(`Formatted (${res.subsection_count} subsections detected) — review and Save Section`, 'ok');
  });

  const readPdf = async () => {
    if (getValues('body').trim() && !(await confirmAction({
      title: 'Replace the text in the editor?',
      message: 'The text read from the PDF will replace the text in the editor. Nothing is saved until you choose Save Section.',
      confirmLabel: 'Replace text',
      danger: true,
    }))) return;
    await run(async () => {
      setNotices([]);
      const res = await api<SectionPdfTextOut>(`/api/codification/sections/${section.id}/extract-pdf`, { method: 'POST' });
      setNotices(res.warnings || []);
      if (!res.text) {
        showToast('No extractable text found in PDF', 'error');
        return;
      }
      takeText(res.text, res);
      suggestSummary(`Imported formatted text from PDF (${counted(res.pages, 'page')}${res.used_ocr ? ', OCR' : ''})`);
      showToast(`Extracted ${counted(res.pages, 'page')}${res.used_ocr ? ' via OCR' : ''} — review and click Save Section`, 'ok');
    });
  };

  const attachPdf = async (file: File) => {
    const hasText = Boolean(getValues('body').trim());
    const oldPdf = section.has_uploaded_pdf ? ' The PDF that is attached now is deleted, which cannot be undone.' : '';
    let choice: boolean | 'extra' = true;
    if (hasText) {
      choice = await confirmAction({
        title: `Attach "${file.name}" to section ${section.section_number}?`,
        message: `You can keep this section's text, or replace it with the text in the PDF.${oldPdf}`,
        confirmLabel: 'Keep My Text',
        extraLabel: 'Replace Text',
      });
    } else if (oldPdf) {
      choice = await confirmAction({
        title: `Replace the PDF of section ${section.section_number}?`, message: oldPdf.trim(), confirmLabel: 'Replace PDF', danger: true,
      });
    }
    if (!choice) return;
    const replaceText = choice === 'extra';
    await run(async () => {
      setNotices([]);
      await warnPdf(file, showToast);
      const res = await uploadFile<SectionPdfOut>(`/api/codification/sections/${section.id}/pdf`, file, {
        auto_extract: String(!hasText || replaceText),
        replace_text: String(replaceText),
        split_children: 'true',
        enable_ocr: 'true',
      }, { body: saved.body });
      setNotices(res.warnings || []);
      if (res.extracted) {
        const body = res.body || '';
        takeText(body, res);
        onStored({ body, ordinance_ref: res.ordinance_ref || '', effective_date: res.effective_date || '' });
        showToast(
          `PDF uploaded (${res.pages}p${res.used_ocr ? ', OCR' : ''}${res.children_created ? `, ${res.children_created} child sections created` : ''})`,
          'ok',
        );
      } else {
        showToast(res.text_kept || hasText ? 'Official PDF uploaded. The section text was not changed.' : 'Official PDF uploaded', 'ok');
      }
      await refresh('/api/codification');
    });
  };

  return { working, split, reformat, readPdf, attachPdf };
}
