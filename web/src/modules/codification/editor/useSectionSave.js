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

/** Saving, reloading, splitting and reformatting the section. */
export function useSectionSave({ section, form, status, loadRevisions, onSaved, onReload, showToast }) {
  const {
    saved, secNum, article, title, ordinance, effDate, summary, body, setBody, sourceUrl, published,
    noteSaved, fillBlankMetadata,
  } = form;
  const {
    changeSummary, setChangeSummary, setBusy, setSaveErr, setFieldError, setNotices, setSaveWarnings, showFailure,
  } = status;

  const refreshAfterSave = async () => {
    await loadRevisions();
    await onSaved();
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setSaveErr(null);
    setFieldError(null);
    const current = {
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
    const changes = Object.fromEntries(Object.entries(current).filter(([k, v]) => v !== saved.fields[k]));
    if (changeSummary.trim()) changes.change_summary = changeSummary.trim();
    if (!Object.keys(changes).length) {
      showToast('No changes to save', 'ok');
      return;
    }
    setBusy(true);
    try {
      const res = await api(`/api/codification/sections/${section.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ ...changes, expected_updated_at: saved.updatedAt || undefined }),
      });
      noteSaved(current, res?.updated_at);
      setChangeSummary('');
      setNotices([]);
      setSaveWarnings(res?.warnings || []);
      showToast(`Saved Section ${current.section_number}`, 'ok');
      await refreshAfterSave();
    } catch (err) {
      showFailure(err);
    } finally {
      setBusy(false);
    }
  };

  const reloadSection = async () => {
    if (!(await confirmAction({
      title: 'Reload this section?',
      message: 'This loads the version that is saved now. Anything you typed here since your last save will be lost, so copy it first if you need it.',
      confirmLabel: 'Reload section',
      danger: true,
    }))) return;
    await onReload?.();
  };

  const handleSplit = async () => {
    setBusy(true);
    setSaveErr(null);
    try {
      const res = await api(`/api/codification/sections/${section.id}/split?apply=true`, {
        method: 'POST',
        body: JSON.stringify({ body, expected_updated_at: saved.updatedAt || undefined }),
      });
      if (res.applied) {
        const text = res.preamble || '';
        setBody(text);
        fillBlankMetadata(res);
        noteSaved({ body: text, ordinance_ref: res.ordinance_ref || '', effective_date: res.effective_date || '' }, res.updated_at);
        showToast(`Split into ${res.children_count} child section(s) (${res.scheme})`, 'ok');
        await refreshAfterSave();
      } else {
        showToast('No sub-sections (e.g. 1., 2. or (a), (b)) detected to split', 'ok');
      }
    } catch (err) {
      showFailure(err);
    } finally {
      setBusy(false);
    }
  };

  const handleReformat = async () => {
    setBusy(true);
    try {
      const res = await api(`/api/codification/sections/${section.id}/reformat`, {
        method: 'POST',
        body: JSON.stringify({ body }),
      });
      if (res.body) {
        setBody(res.body);
        fillBlankMetadata(res);
        if (!changeSummary.trim()) setChangeSummary('Cleaned & formatted code structure');
        showToast(`Formatted (${res.subsection_count} subsections detected) — review and Save Section`, 'ok');
      }
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  return { refreshAfterSave, handleSave, reloadSection, handleSplit, handleReformat };
}
