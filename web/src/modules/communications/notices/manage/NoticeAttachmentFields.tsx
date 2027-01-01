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
import type { ChangeEvent } from 'react';
import { useWatch } from 'react-hook-form';
import { checkPdfFileBeforeUpload } from '../../../../core/a11y.js';
import { isOfficeFile } from '../../../../core/fileProblems.js';
import type { AppForm } from '../../../../core/form.js';
import { officeWarning } from '../../../../core/warnPdf.js';
import { EMPTY_FORM, IMAGE_FILE_RE, noticeToForm } from './constants.js';
import RequiredMark from '../../../../core/RequiredMark.jsx';
import type { Notice, NoticeFormValues } from '../../types.js';
import FileInput from '../../../../core/FileInput.jsx';

/** What is wrong with a file that is not accessible, in the words of the check. '' when it passed. */
async function warningFor(file: File) {
  const check = await checkPdfFileBeforeUpload(file);
  if (!check || check.compliant) return '';
  if (isOfficeFile(file.name)) return officeWarning(file, check);
  const textCheck = (check.checks || []).find((c: { id?: string; status?: string }) => c.id === 'text');
  return textCheck?.status === 'fail'
    ? 'WCAG 2.1 AA Warning: This PDF has no selectable text layer (scanned image). Run OCR before publishing.'
    : `WCAG 2.1 AA Warning: Uploaded PDF scored ${check.score}% (${check.summary}). Check Title, Language, and Tagged PDF settings.`;
}

interface NoticeAttachmentFieldsProps {
  form: AppForm<NoticeFormValues>;
  /** The post as it is saved, or null for a new one. */
  notice: Notice | null;
}

export default function NoticeAttachmentFields({ form, notice }: NoticeAttachmentFieldsProps) {
  const [pdfWarn, setPdfWarn] = useState('');
  const [file, url, alt, published] = useWatch({ control: form.control, name: ['file', 'attachment_url', 'attachment_alt', 'is_published'] });
  const saved = notice ? noticeToForm(notice) : EMPTY_FORM;

  async function handleFileChosen(e: ChangeEvent<HTMLInputElement>) {
    const chosen = e.target.files?.[0] || null;
    form.set('file', chosen);
    setPdfWarn('');
    if (!chosen) return;
    // The saved description is of the old picture.
    if (saved.attachment_alt && form.getValues('attachment_alt') === saved.attachment_alt) form.set('attachment_alt', '');
    const warning = await warningFor(chosen);
    if (form.getValues('file') === chosen) setPdfWarn(warning);
  }

  const hasPicture = file
    ? IMAGE_FILE_RE.test(file.name)
    : IMAGE_FILE_RE.test(notice?.attachment_filename || '') && url === saved.attachment_url;
  // The server refuses to publish, or to add a picture to a live post, without a description.
  const needsDescription = hasPicture && published && (Boolean(file) || !notice || !saved.is_published);
  return (
    <div className="row gap-below">
      <div className="field field-md">
        <label htmlFor="notice-contact">Contact / How to Apply or Submit</label>
        <input
          id="notice-contact"
          placeholder="e.g. clerk@city.gov or City Hall dropbox"
          {...form.register('contact_info')}
        />
      </div>
      <div className="field field-md">
        <label htmlFor="notice-url">Attachment / PDF (URL or Upload)</label>
        <input
          id="notice-url"
          placeholder="https://... or upload below"
          {...form.register('attachment_url')}
        />
        <label htmlFor="notice-file">Upload notice attachment</label>
        <FileInput
          id="notice-file"
          kind="notice_file"
          className="help-text"
          onChange={handleFileChosen}
        />
        {pdfWarn && (
          <div className="muted text-warn subtitle" role="alert">
            {pdfWarn}
          </div>
        )}
      </div>
      {(hasPicture || alt) && (
        <div className="field full-basis">
          <label htmlFor="notice-alt">Image description{needsDescription && <RequiredMark />}</label>
          <input
            id="notice-alt"
            required={needsDescription}
            maxLength={2000}
            placeholder="What the attached picture shows, for people who cannot see it"
            {...form.register('attachment_alt')}
          />
        </div>
      )}
      <div className="field field-sm">
        <label htmlFor="notice-deadline">Deadline Date (Bids/Jobs)</label>
        <input
          id="notice-deadline"
          type="date"
          {...form.register('deadline_at')}
        />
      </div>
      <div className="field field-sm">
        <label htmlFor="notice-expires">Auto-Hide After Date</label>
        <input
          id="notice-expires"
          type="date"
          {...form.register('expires_at')}
        />
      </div>
    </div>
  );
}
