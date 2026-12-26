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

import { api } from '../../../../core/api.js';
import { checkPdfFileBeforeUpload } from '../../../../core/a11y.js';
import { isOfficeFile } from '../../../../core/fileProblems.js';
import { officeWarning } from '../../../../core/warnPdf.js';
import { pushAppUrl } from '../../../../core/useUrlTab.js';
import { editedFields } from '../../../../core/recordForm.js';
import { holdFocus } from '../../../../core/holdFocus.js';
import { confirmEmailing } from '../../confirmEmailing.js';
import { EMPTY_FORM, noticeToForm, markDescriptionError } from './constants.js';
import type { ChangeEvent, FormEvent } from 'react';
import type { useNoticesList } from './useNoticesList.js';
import type { useNoticesState } from './useNoticesState.js';

type Listed = ReturnType<typeof useNoticesState> & ReturnType<typeof useNoticesList>;

/** What the parts of the Notices screen read: the form, the list and what can be done with them. */
export type NoticesVm = Listed & ReturnType<typeof useNoticeEditing>;

export function useNoticeEditing(state: Listed) {
  const { attachFileRef, setAttachFile, setPdfWarn, setFileInputKey, baseForm, setForm, setEditingId, setBaseForm, setStoredFile, setSaveErr, saving, form, setSaving, editingId, attachFile, uploadFile, showToast, setTab, loadItems } = state;
  // A chosen file belongs to one post: it must never follow staff to another one.
  function clearAttachment() {
    attachFileRef.current = null;
    setAttachFile(null);
    setPdfWarn('');
    setFileInputKey((k) => k + 1);
  }

  async function handleFileChosen(e: ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0] || null;
    attachFileRef.current = f;
    setAttachFile(f);
    setPdfWarn('');
    // The saved description is of the old picture.
    if (f && baseForm.attachment_alt) {
      setForm((prev) => (prev.attachment_alt === baseForm.attachment_alt ? { ...prev, attachment_alt: '' } : prev));
    }
    const res = await checkPdfFileBeforeUpload(f);
    if (!f || attachFileRef.current !== f || !res || res.compliant) return;
    if (isOfficeFile(f.name)) {
      setPdfWarn(officeWarning(f, res));
      return;
    }
    const textCheck = (res.checks || []).find((c: { id?: string; status?: string }) => c.id === 'text');
    if (textCheck && textCheck.status === 'fail') {
      setPdfWarn('WCAG 2.1 AA Warning: This PDF has no selectable text layer (scanned image). Run OCR before publishing.');
    } else {
      setPdfWarn(`WCAG 2.1 AA Warning: Uploaded PDF scored ${res.score}% (${res.summary}). Check Title, Language, and Tagged PDF settings.`);
    }
  }

  function stopEditing() {
    setEditingId(null);
    setBaseForm(EMPTY_FORM);
    setForm({ ...EMPTY_FORM });
    setStoredFile('');
    setSaveErr(null);
    clearAttachment();
  }

  /** What to send about emailing subscribers, or null when staff go back or the number is not known. */
  async function agreeToEmailing(): Promise<{ confirmed_recipients?: number } | null> {
    if (!form.is_published || !form.notify_subscribers || (editingId && baseForm.is_published)) return {};
    try {
      const people = await confirmEmailing('notices');
      return people === null ? null : { confirmed_recipients: people };
    } catch (err) {
      setSaveErr(err);
      return null;
    }
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (saving || !form.title.trim()) return;
    setSaving(true);
    setSaveErr(null);
    const agreed = await agreeToEmailing();
    if (!agreed) {
      setSaving(false);
      return;
    }
    // The form is left on success, taking the pressed button with it.
    const restore = editingId ? null : holdFocus();
    const payload = Object.fromEntries(
      Object.entries(form).map(([k, v]) => [k, typeof v === 'string' ? v.trim() : v]),
    );
    let id = editingId;
    let base = baseForm;
    try {
      if (!id) {
        // With a file to attach, the post stays a draft until the file is accepted.
        const created = await api('/api/notices', {
          method: 'POST',
          body: JSON.stringify(attachFile ? { ...payload, is_published: false } : { ...payload, ...agreed }),
        });
        if (attachFile) {
          id = created.id;
          base = noticeToForm(created);
          setEditingId(id);
          setBaseForm(base);
          pushAppUrl(`/app/notices-manage/${id}`);
        }
      }
      if (attachFile) {
        const uploaded = await uploadFile(`/api/notices/${id}/attachment`, attachFile, { alt_text: payload.attachment_alt });
        const { attachment_url: url } = uploaded;
        payload.attachment_url = url;
        setStoredFile(uploaded.attachment_filename || attachFile.name);
        base = { ...base, attachment_url: url, attachment_alt: payload.attachment_alt };
        setBaseForm(base);
        setForm((f) => ({ ...f, attachment_url: url }));
        clearAttachment();
      }
      if (id) {
        const changes = editedFields(base, payload);
        if (Object.keys(changes).length) {
          await api(`/api/notices/${id}`, { method: 'PATCH', body: JSON.stringify({ ...changes, ...agreed }) });
        }
      }
      showToast(editingId ? 'Post updated' : 'Post created', 'ok');
      stopEditing();
      setTab('list');
      restore?.();
    } catch (err) {
      const shown = markDescriptionError(err);
      setSaveErr(id && !editingId
        ? Object.assign(new Error(`Saved as a draft, not published. ${shown.message}`), { detail: shown.detail })
        : shown);
    } finally {
      setSaving(false);
    }
    await loadItems();
  };

  return { handleSubmit, clearAttachment, handleFileChosen, stopEditing };
}
