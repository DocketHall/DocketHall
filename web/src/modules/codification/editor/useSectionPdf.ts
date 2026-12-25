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
import { warnPdf } from '../../../core/warnPdf.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { usePdfUpload } from '../../../core/usePdfUpload.js';
import type { TreeSection } from '../types.js';
import type { SaveStatus } from './useSaveStatus.js';
import type { SectionForm } from './useSectionFields.js';

/** Reading the section's text from its PDF, and attaching a new one. */
interface SectionPdfOptions {
  section: TreeSection;
  form: SectionForm;
  status: SaveStatus;
  uploadFile: ReturnType<typeof usePdfUpload>['uploadFile'];
  refreshAfterSave: () => Promise<void>;
  showToast: ShowToast;
}

export function useSectionPdf({ section, form, status, uploadFile, refreshAfterSave, showToast }: SectionPdfOptions) {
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
      const res = await api(`/api/codification/sections/${section.id}/extract-pdf`, { method: 'POST' });
      setNotices(res.warnings || []);
      if (res.text) {
        setBody(res.text);
        fillBlankMetadata(res);
        if (!changeSummary.trim()) setChangeSummary(`Imported formatted text from PDF (${res.pages} ${res.pages === 1 ? 'page' : 'pages'}${res.used_ocr ? ', OCR' : ''})`);
        showToast(`Extracted ${res.pages} ${res.pages === 1 ? 'page' : 'pages'}${res.used_ocr ? ' via OCR' : ''} — review and click Save Section`, 'ok');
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
    const replaceText = hasText && await confirmAction({
      title: 'Replace the section text?',
      message: `Attach "${file.name}" and replace this section's text with the text in the PDF? Choose "Keep my text" to attach the PDF without changing the text.`,
      confirmLabel: 'Replace text',
      cancelLabel: 'Keep my text',
      danger: true,
    });
    setBusy(true);
    setSaveErr(null);
    setNotices([]);
    try {
      await warnPdf(file, showToast);
      const res = await uploadFile(`/api/codification/sections/${section.id}/pdf`, file, {
        auto_extract: String(!hasText || replaceText),
        replace_text: String(replaceText),
        split_children: 'true',
        enable_ocr: 'true',
        expected_updated_at: saved.updatedAt,
      });
      setNotices(res.warnings || []);
      if (res.extracted) {
        setBody(res.body || '');
        fillBlankMetadata(res);
        noteSaved({ body: res.body || '', ordinance_ref: res.ordinance_ref || '', effective_date: res.effective_date || '' }, res.updated_at);
        showToast(
          `PDF uploaded (${res.pages}p${res.used_ocr ? ', OCR' : ''}${res.children_created ? `, ${res.children_created} child sections created` : ''})`,
          'ok',
        );
      } else {
        noteSaved({}, res.updated_at);
        showToast(res.text_kept || hasText ? 'Official PDF uploaded. The section text was not changed.' : 'Official PDF uploaded', 'ok');
      }
      await refreshAfterSave();
    } catch (err) {
      showFailure(err);
    } finally {
      setBusy(false);
    }
  };

  return { handleExtract, handlePdfUpload };
}
