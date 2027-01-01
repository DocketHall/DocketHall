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


import React, { useMemo, useState } from 'react';
import TabList from '../../core/TabList.jsx';
import { useToast } from '../../core/toast.jsx';
import { buildSectionMap, flattenTreeSections } from './codeHelpers.jsx';
import { useOpenRecord, useTab } from '../../core/address.js';

import { SectionEditor } from './SectionEditor.jsx';
import CodificationImportStudio from './CodificationImportStudio.jsx';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { useAddChapterForm } from './admin/AddChapterForm.jsx';
import { useAddSectionForm } from './admin/AddSectionForm.jsx';
import CodeTreeTab from './admin/CodeTreeTab.jsx';
import EditChapterDialog, { chapterToEdit } from './admin/EditChapterDialog.jsx';
import { useBulkActions } from './admin/useBulkActions.js';
import { useCodeData } from './admin/useCodeData.js';
import { useSelection } from './admin/useSelection.js';
import LoadError from '../../core/LoadError.jsx';
import type { UserPayload } from '../../core/types.js';
import type { EditingChapter } from './types.js';

const CODIFICATION_TABS = ['tree', 'import'];
const CODE_URL = '/app/codification-admin';

interface CodificationAdminPageProps {
  me?: UserPayload | null;
}

export default function CodificationAdminPage({ me }: CodificationAdminPageProps) {
  const keepRef = useKeepFocus();
  const [editingId, openSection] = useOpenRecord('codification-admin/sections', { closed: 'codification-admin' });

  // Studio tabs & shared options
  const [tab, setTab] = useTab('codification-admin', CODIFICATION_TABS); // 'tree' | 'import'
  // Multi-select bulk codify bar on chapters table
  const [expandedChapters, setExpandedChapters] = useState<Record<number, boolean>>({});
  const [expandedAdminRows, setExpandedAdminRows] = useState<Record<number, boolean>>({});
  const showToast = useToast();

  const data = useCodeData(showToast);
  const { allChapters, asking, loadErr, search } = data;
  const selection = useSelection(allChapters);
  // The editor is filled in once, so not from what an earlier visit to this page had loaded.
  const [answered, setAnswered] = useState(false);
  if (!asking && !loadErr && !answered) setAnswered(true);

  const sectionMap = useMemo(() => buildSectionMap(allChapters), [allChapters]);
  const editingSec = useMemo(() => (editingId && answered
    ? allChapters.flatMap((ch) => flattenTreeSections(ch.sections || [], ch)).find((s) => s.id === editingId)
    : null), [allChapters, editingId, answered]);

  const runBulkTableAction = useBulkActions({ selection, allChapters, showToast });
  // The forms are held here, so they survive a switch of tab or a visit to the section editor
  const chapterForm = useAddChapterForm({ within: CODE_URL, allChapters, showToast });
  const sectionForm = useAddSectionForm({ within: CODE_URL, allChapters, showToast });
  const [editingChapter, setEditingChapter] = useState<EditingChapter | null>(null);
  useEditAddress('chapter', {
    rows: allChapters, editingId: editingChapter?.id,
    open: (c) => setEditingChapter(chapterToEdit(c)), close: () => setEditingChapter(null),
  });

  // Returns focus to the section's button when the editor closes.
  useViewFocus(editingSec?.id);
  usePageTitle(editingSec ? `Section ${editingSec.section_number}: ${editingSec.title}` : (tab === 'import' ? 'Bulk Import' : 'Code Tree'));

  if (editingSec) {
    return (
      <SectionEditor
        key={editingSec.id}
        section={editingSec}
        allSectionsMap={sectionMap}
        onBack={() => openSection(null)}
      />
    );
  }

  const view = {
    search,
    openSection,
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
        <a href="/codification" target="_blank" rel="noreferrer" className="btn sm">Open Public Code Reader<span className="sr-only"> (opens in new tab)</span></a>
      </div>

      <TabList
        label="City code administration sections"
        tab={tab}
        onTab={setTab}
        tabs={[
          ['tree', `Code Tree & Editor (${allChapters.length})`],
          ['import', 'Bulk Import & Codify Studio'],
        ]}
      />

      {loadErr && (
        <LoadError message={`The City Code could not be loaded. ${loadErr}`} onRetry={data.retry} />
      )}
      {editingId && answered && !loadErr && (
        <div className="error-msg gap-below" role="alert">
          That section no longer exists. It may have been deleted.
        </div>
      )}


      {tab === 'import' && (
        <CodificationImportStudio me={me} chapters={allChapters} />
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
          setEditingChapter={setEditingChapter}
        />
      )}

      {editingChapter && <EditChapterDialog chapter={editingChapter} onClose={() => setEditingChapter(null)} showToast={showToast} />}
    </section>
  );
}
