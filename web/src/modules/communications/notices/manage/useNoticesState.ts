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

import { useRef, useState } from 'react';
import { useFeature } from '../../../../core/features.js';
import { useToast } from '../../../../core/toast.jsx';
import { useUrlTab } from '../../../../core/useUrlTab.js';
import { usePdfUpload } from '../../../../core/usePdfUpload.js';
import { usePageTitle } from '../../../../core/pageTitle.js';
import { useViewFocus } from '../../../../core/useViewFocus.js';
import { NOTICE_TABS, NOTICE_CATEGORIES, EMPTY_FORM } from './constants.js';
import type { UserPayload } from '../../../../core/types.js';
import type { NoticeDraft } from '../../types.js';
import type { ResponsePanel } from './NoticeResponses.jsx';

export function useNoticesState({ me, initialTab }: { me: UserPayload | null; initialTab: string }) {
  const [catFilter, setCatFilter] = useState('');
  const bidsOn = useFeature('communications', 'bids');
  const jobsOn = useFeature('communications', 'jobs');
  const categories = NOTICE_CATEGORIES.filter((c) => (c.value !== 'bid' || bidsOn) && (c.value !== 'job' || jobsOn));
  const [q, setQ] = useState('');
  const [form, setForm] = useState<NoticeDraft>({ ...EMPTY_FORM });
  // Values the open post was loaded with, so a save sends only edits.
  const [baseForm, setBaseForm] = useState(EMPTY_FORM);
  const [editingId, setEditingId] = useState<number | null>(null);
  // Name of the file already uploaded to the open post.
  const [storedFile, setStoredFile] = useState('');
  const [tab, setTab] = useUrlTab('notices-manage', NOTICE_TABS, 'list', initialTab);
  const [attachFile, setAttachFile] = useState<File | null>(null);
  const [fileInputKey, setFileInputKey] = useState(0);
  const attachFileRef = useRef<File | null>(null);
  const [pdfWarn, setPdfWarn] = useState('');
  const [saving, setSaving] = useState(false);
  const [respPanel, setRespPanel] = useState<ResponsePanel | null>(null);
  const showToast = useToast();
  const { uploadFile, overrideDialog } = usePdfUpload(me);
  const [saveErr, setSaveErr] = useState<unknown>(null);
  const editHeadingRef = useViewFocus(tab === 'create' ? editingId || 'new' : null);
  const responsesHeadingRef = useViewFocus(respPanel?.notice.id);
  usePageTitle(tab === 'create' ? (editingId ? `Edit: ${baseForm.title}` : 'Create Post')
    : tab === 'notifications' ? 'Email Notifications'
      : respPanel ? `Responses: ${respPanel.notice.title}` : '');

  return { bidsOn, jobsOn, categories, attachFileRef, showToast, editHeadingRef, responsesHeadingRef, catFilter, setCatFilter, q, setQ, form, setForm, baseForm, setBaseForm, editingId, setEditingId, storedFile, setStoredFile, tab, setTab, attachFile, setAttachFile, fileInputKey, setFileInputKey, pdfWarn, setPdfWarn, saving, setSaving, respPanel, setRespPanel, uploadFile, overrideDialog, saveErr, setSaveErr };
}
