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


import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { warnPdf } from '../../../core/warnPdf.js';
import type { ShowToast } from '../../../core/toast.jsx';
import { uploadFile } from '../../../core/uploadFile.js';
import type { TreeSection } from '../types.js';
import type { SaveStatus } from './useSaveStatus.js';
import type { SectionForm } from './useSectionFields.js';
import { counted } from '../../../core/words.js';
import type { SectionPdfOut, SectionPdfTextOut } from '../../../core/apiTypes/index.js';

/** Reading the section's text from its PDF, and attaching a new one. */
interface SectionPdfOptions {
  section: TreeSection;
  form: SectionForm;
  status: SaveStatus;
  showToast: ShowToast;
}

export function useSectionPdf({ section, form, status, showToast }: SectionPdfOptions) {
  const { saved, body, setBody, noteSaved, fillBlankMetadata } = form;
  const { changeSummary, setChangeSummary, setBusy, setSaveErr, setFieldError, setNotices, showFailure } = status;

  const handleExtract = async () => {
    if (body.trim() && !(await confirmAction({
      title: 'Replace the text in the editor?',
      message: 'The text read from the PDF will replace the text in the editor. Nothing is saved until you choose Save Section.',
      confirmLabel: 'Replace text',
      danger: true,
    }))) return;
    setBusy(true);
    setFieldError(null);
    setNotices([]);
    try {
      const res = await api<SectionPdfTextOut>(`/api/codification/sections/${section.id}/extract-pdf`, { method: 'POST' });
      setNotices(res.warnings || []);
      if (res.text) {
        setBody(res.text);
        fillBlankMetadata(res);
        if (!changeSummary.trim()) setChangeSummary(`Imported formatted text from PDF (${counted(res.pages, 'page')}${res.used_ocr ? ', OCR' : ''})`);
        showToast(`Extracted ${counted(res.pages, 'page')}${res.used_ocr ? ' via OCR' : ''} — review and click Save Section`, 'ok');
      } else {
        showToast('No extractable text found in PDF', 'error');
      }
    } catch (err) {
      showFailure(err);
    } finally {
      setBusy(false);
    }
  };

  const handlePdfUpload = async (file: File) => {
    const hasText = Boolean(body.trim());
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
    setBusy(true);
    setSaveErr('');
    setNotices([]);
    try {
      await warnPdf(file, showToast);
      const res = await uploadFile<SectionPdfOut>(`/api/codification/sections/${section.id}/pdf`, file, {
        auto_extract: String(!hasText || replaceText),
        replace_text: String(replaceText),
        split_children: 'true',
        enable_ocr: 'true',
      }, { body: saved.fields.body });
      setNotices(res.warnings || []);
      if (res.extracted) {
        setBody(res.body || '');
        fillBlankMetadata(res);
        noteSaved({ body: res.body || '', ordinance_ref: res.ordinance_ref || '', effective_date: res.effective_date || '' });
        showToast(
          `PDF uploaded (${res.pages}p${res.used_ocr ? ', OCR' : ''}${res.children_created ? `, ${res.children_created} child sections created` : ''})`,
          'ok',
        );
      } else {
        showToast(res.text_kept || hasText ? 'Official PDF uploaded. The section text was not changed.' : 'Official PDF uploaded', 'ok');
      }
      await refresh('/api/codification');
    } catch (err) {
      showFailure(err);
    } finally {
      setBusy(false);
    }
  };

  return { handleExtract, handlePdfUpload };
}
