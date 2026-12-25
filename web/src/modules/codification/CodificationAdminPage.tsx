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


import React, { useEffect, useMemo, useState } from 'react';
import { handleTabListKeyDown } from '../../core/a11y.js';
import { useToast } from '../../core/toast.jsx';
import { buildSectionMap, flattenTreeSections } from './codeHelpers.jsx';
import { pushAppUrl, useUrlTab } from '../../core/useUrlTab.js';

import { SectionEditor } from './SectionEditor.jsx';
import CodificationImportStudio from './CodificationImportStudio.jsx';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { onLocationChange } from '../../core/router.js';
import { guardNavigation } from '../../core/unsavedChanges.js';
import { useAddChapterForm } from './admin/AddChapterForm.jsx';
import { useAddSectionForm } from './admin/AddSectionForm.jsx';
import CodeTreeTab from './admin/CodeTreeTab.jsx';
import EditChapterDialog, { useEditChapter } from './admin/EditChapterDialog.jsx';
import { useBulkActions } from './admin/useBulkActions.js';
import { useCodeData } from './admin/useCodeData.js';
import { useSelection } from './admin/useSelection.js';
import LoadError from '../../core/LoadError.jsx';
import type { UserPayload } from '../../core/types.js';

const CODIFICATION_TABS = ['tree', 'import'];
const CODE_URL = '/app/codification-admin';

interface CodificationAdminPageProps {
  me?: UserPayload | null;
  initialTab?: string;
  initialSectionId?: number | null;
}

function sectionIdFromUrl() {
  if (typeof location === 'undefined') return null;
  const m = location.pathname.match(/^\/app\/codification-admin\/sections\/(\d+)$/);
  return m ? Number(m[1]) : null;
}

export default function CodificationAdminPage({ me, initialTab = '', initialSectionId = null }: CodificationAdminPageProps) {
  // useKeepFocus is JavaScript: its useState(null) hides that the setter is a ref callback.
  const keepRef = useKeepFocus() as (node: HTMLElement | null) => void;
  const [editingId, setEditingId] = useState(() => initialSectionId || sectionIdFromUrl());
  const [editorKey, setEditorKey] = useState(0);
  const [newSecChapId, setNewSecChapId] = useState('');

  // Studio tabs & shared options
  const [tab, setTab] = useUrlTab('codification-admin', CODIFICATION_TABS, 'tree', initialTab); // 'tree' | 'import'
  // Multi-select bulk codify bar on chapters table
  const [expandedChapters, setExpandedChapters] = useState<Record<number, boolean>>({});
  const [expandedAdminRows, setExpandedAdminRows] = useState<Record<number, boolean>>({});
  const selection = useSelection();
  const showToast = useToast();

  const data = useCodeData({
    showToast,
    setNewSecChapId,
    setBulkMoveChapId: selection.setBulkMoveChapId,
    setSelectedIds: selection.setSelectedIds,
  });
  const { allChapters, loading, loadErr, search, loadCode } = data;

  // Follow the address bar: Back and Forward, and links to a section from elsewhere
  useEffect(() => {
    return onLocationChange(() => setEditingId(sectionIdFromUrl()));
  }, []);
  useEffect(() => {
    setEditingId(initialSectionId || sectionIdFromUrl());
  }, [initialSectionId]);

  const openSection = (id: number | null) => {
    setEditingId(id);
    const target = id ? `${CODE_URL}/sections/${id}` : CODE_URL;
    if (location.pathname !== target) pushAppUrl(target);
  };
  const askThenOpen = (id: number | null) => guardNavigation(() => openSection(id), { to: id ? `${CODE_URL}/sections/${id}` : CODE_URL });

  const sectionMap = useMemo(() => buildSectionMap(allChapters), [allChapters]);
  const editingSec = useMemo(() => (editingId
    ? allChapters.flatMap((ch) => flattenTreeSections(ch.sections || [], ch)).find((s) => s.id === editingId)
    : null), [allChapters, editingId]);

  const runBulkTableAction = useBulkActions({ selection, allChapters, loadCode, showToast });
  // The forms are held here, so they survive a switch of tab or a visit to the section editor
  const chapterForm = useAddChapterForm({ within: CODE_URL, allChapters, loadCode, showToast });
  const sectionForm = useAddSectionForm({ within: CODE_URL, newSecChapId, setNewSecChapId, loadCode, showToast });
  const edit = useEditChapter({ loadCode, showToast });

  // Returns focus to the section's button when the editor closes.
  useViewFocus(editingSec?.id);
  usePageTitle(editingSec ? `Section ${editingSec.section_number}: ${editingSec.title}` : (tab === 'import' ? 'Bulk Import' : 'Code Tree'));

  if (editingSec) {
    return (
      <SectionEditor
        key={`${editingSec.id}:${editorKey}`}
        section={editingSec}
        me={me}
        allSectionsMap={sectionMap}
        onBack={() => askThenOpen(null)}
        onSaved={loadCode}
        onReload={async () => {
          await loadCode();
          setEditorKey((k) => k + 1);
        }}
      />
    );
  }

  const view = {
    search,
    loadCode,
    openSection: askThenOpen,
    expandedChapters,
    setExpandedChapters,
    expandedAdminRows,
    setExpandedAdminRows,
    selectedIds: selection.selectedIds,
    toggleSelectId: selection.toggleSelectId,
  };

  return (
    <section ref={keepRef} id="section-codification-admin">
      <div className="between gap-below">
        <h1 className="flush">City Code Editor</h1>
        <a href="/code" target="_blank" rel="noreferrer" className="btn sm">Open Public Code Reader<span className="sr-only"> (opens in new tab)</span></a>
      </div>

      <div className="tabs" role="tablist" aria-label="City code administration sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'tree'} tabIndex={tab === 'tree' ? 0 : -1} type="button" className={`btn sm${tab === 'tree' ? ' active' : ''}`} onClick={() => setTab('tree')}>
          Code Tree &amp; Editor ({allChapters.length})
        </button>
        <button role="tab" aria-selected={tab === 'import'} tabIndex={tab === 'import' ? 0 : -1} type="button" className={`btn sm${tab === 'import' ? ' active' : ''}`} onClick={() => setTab('import')}>
          Bulk Import &amp; Codify Studio
        </button>
      </div>

      {loadErr && (
        <LoadError message={`The City Code could not be loaded. ${loadErr}`} onRetry={loadCode} />
      )}
      {editingId && !loading && !loadErr && (
        <div className="error-msg gap-below" role="alert">
          That section no longer exists. It may have been deleted.
        </div>
      )}


      {tab === 'import' && (
        <CodificationImportStudio me={me} chapters={allChapters} onRefresh={loadCode} />
      )}

      {tab === 'tree' && (
        <CodeTreeTab
          data={data}
          view={view}
          selection={selection}
          chapterForm={chapterForm}
          sectionForm={sectionForm}
          onBulkAction={runBulkTableAction}
          showToast={showToast}
          setEditingChapter={edit.openChapter}
        />
      )}

      <EditChapterDialog edit={edit} />
    </section>
  );
}
