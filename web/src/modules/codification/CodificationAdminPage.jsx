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

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import ModalHeader from '../../core/ModalHeader.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import { handleTabListKeyDown } from '../../core/a11y.js';
import ModalDialog from '../../core/ModalDialog.jsx';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { buildSectionMap, flattenTreeSections } from './codeHelpers.jsx';
import { pushAppUrl, useUrlTab } from '../../core/useUrlTab.js';

import { SectionEditor } from './SectionEditor.jsx';
import CodificationImportStudio from './CodificationImportStudio.jsx';
import ImportProblems from './ImportProblems.jsx';
import { syncLinkedPdfs } from './linkedPdfSync.js';
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from '../records/shared/useKeepFocus.js';
import FormError from '../../core/FormError.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { onLocationChange } from '../../core/router.js';
import RowActions from '../../core/RowActions.jsx';

const CODIFICATION_TABS = ['tree', 'import'];
const CODE_URL = '/app/codification-admin';
// The server's own limit is higher for most actions; reading PDFs is slow, so those go a few at a time
const BULK_BATCH = 500;
const REEXTRACT_BATCH = 10;

function sectionIdFromUrl() {
  if (typeof location === 'undefined') return null;
  const m = location.pathname.match(/^\/app\/codification-admin\/sections\/(\d+)$/);
  return m ? Number(m[1]) : null;
}

/** The section ids to send for a bulk action, in batches the server accepts. */
function bulkBatches(action, selected, chapters) {
  const all = chapters.flatMap((ch) => flattenTreeSections(ch.sections || [], ch));
  const covered = (s) => (s.ancestors || []).some((a) => selected.has(a.id));
  const reextract = action === 'reextract';
  // Every action includes the sub-sections of a selected section, so those need no id of their own.
  // Re-extracting is the exception: list each section that has a PDF, to keep requests short.
  const ids = all
    .filter((s) => (reextract
      ? (selected.has(s.id) || covered(s)) && (s.has_uploaded_pdf || s.source_pdf_url)
      : selected.has(s.id) && !covered(s)))
    .map((s) => s.id);
  const size = reextract ? REEXTRACT_BATCH : BULK_BATCH;
  const batches = [];
  for (let i = 0; i < ids.length; i += size) batches.push(ids.slice(i, i + size));
  return batches;
}

function collectChapterSectionIds(chapter) {
  return flattenTreeSections(chapter?.sections || [], chapter || {}, []).map((s) => s.id);
}


export default function CodificationAdminPage({ me, initialTab = '', initialSectionId = null }) {
  const keepRef = useKeepFocus();
  const [chapterError, setChapterError] = useState(null);
  const [allChapters, setAllChapters] = useState([]);
  const [searchChapters, setSearchChapters] = useState(null); // null when there is no search
  const [loading, setLoading] = useState(true);
  const [loadErr, setLoadErr] = useState('');
  const [search, setSearch] = useState('');
  const [editingId, setEditingId] = useState(() => initialSectionId || sectionIdFromUrl());
  const [editorKey, setEditorKey] = useState(0);
  const [bulkProblems, setBulkProblems] = useState(null); // { failed, warnings }
  const [addChapterError, setAddChapterError] = useState(null);
  const [addSectionError, setAddSectionError] = useState(null);
  const [addWarnings, setAddWarnings] = useState([]);
  const [newPrefix, setNewPrefix] = useState('');
  const [newChapTitle, setNewChapTitle] = useState('');
  const [newSecChapId, setNewSecChapId] = useState('');
  const [newSecParentId, setNewSecParentId] = useState('');
  const [newSecNum, setNewSecNum] = useState('');
  const [newSecTitle, setNewSecTitle] = useState('');
  const [editingChapter, setEditingChapter] = useState(null);
  const [savingChapter, setSavingChapter] = useState(false);

  // Studio tabs & shared options
  const [tab, setTab] = useUrlTab('codification-admin', CODIFICATION_TABS, 'tree', initialTab); // 'tree' | 'import'
  // Multi-select bulk codify bar on chapters table
  const [expandedChapters, setExpandedChapters] = useState({});
  const [expandedAdminRows, setExpandedAdminRows] = useState({});
  const [selectedIds, setSelectedIds] = useState(() => new Set());
  const [bulkMoveChapId, setBulkMoveChapId] = useState('');
  const [bulkActionBusy, setBulkActionBusy] = useState(false);
  const showToast = useToast();

  // The search narrows only the table; every other list on the page uses the whole code
  const chapters = searchChapters ?? allChapters;
  const loadSeqRef = useRef(0);
  const searchSeqRef = useRef(0);

  const loadAll = useCallback(async () => {
    const seq = ++loadSeqRef.current;
    try {
      const data = await api('/api/codification/admin?q=');
      if (seq !== loadSeqRef.current) return;
      const chaps = Array.isArray(data.chapters) ? data.chapters : [];
      setAllChapters(chaps);
      setLoadErr('');
      setNewSecChapId(prev => (prev && chaps.some(c => String(c.id) === prev) ? prev : (chaps[0] ? String(chaps[0].id) : '')));
      setBulkMoveChapId(prev => (prev && chaps.some(c => String(c.id) === prev) ? prev : (chaps[0] ? String(chaps[0].id) : '')));
      const ids = new Set(chaps.flatMap(collectChapterSectionIds));
      setSelectedIds((prev) => (Array.from(prev).every((id) => ids.has(id)) ? prev : new Set(Array.from(prev).filter((id) => ids.has(id)))));
    } catch (err) {
      if (seq === loadSeqRef.current) setLoadErr(err.message || 'The City Code could not be loaded.');
    } finally {
      if (seq === loadSeqRef.current) setLoading(false);
    }
  }, []);

  const runSearch = useCallback(async () => {
    const seq = ++searchSeqRef.current;
    if (!search.trim()) {
      setSearchChapters(null);
      return;
    }
    try {
      const data = await api(`/api/codification/admin?q=${encodeURIComponent(search)}`);
      if (seq === searchSeqRef.current) setSearchChapters(Array.isArray(data.chapters) ? data.chapters : []);
    } catch (err) {
      if (seq === searchSeqRef.current) showToast(err.message, 'error');
    }
  }, [search, showToast]);

  const loadCode = useCallback(() => Promise.all([loadAll(), runSearch()]), [loadAll, runSearch]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    const t = setTimeout(runSearch, search ? 150 : 0);
    return () => clearTimeout(t);
  }, [runSearch, search]);

  useEffect(() => {
    window.addEventListener('dockethall:ai-action', loadCode);
    return () => window.removeEventListener('dockethall:ai-action', loadCode);
  }, [loadCode]);

  // Follow the address bar: Back and Forward, and links to a section from elsewhere
  useEffect(() => {
    return onLocationChange(() => setEditingId(sectionIdFromUrl()));
  }, []);
  useEffect(() => {
    setEditingId(initialSectionId || sectionIdFromUrl());
  }, [initialSectionId]);

  const openSection = (id) => {
    setEditingId(id);
    const target = id ? `${CODE_URL}/sections/${id}` : CODE_URL;
    if (location.pathname !== target) pushAppUrl(target);
  };

  const sectionMap = useMemo(() => buildSectionMap(allChapters), [allChapters]);
  const editingSec = useMemo(() => (editingId
    ? allChapters.flatMap((ch) => flattenTreeSections(ch.sections || [], ch)).find((s) => s.id === editingId)
    : null), [allChapters, editingId]);

  const runBulkTableAction = async (action) => {
    const batches = bulkBatches(action, selectedIds, allChapters);
    if (!selectedIds.size) return;
    if (!batches.length) {
      showToast('None of the selected sections has a PDF to read', 'error');
      return;
    }
    if (action === 'delete' && !(await confirmAction(`Delete ${selectedIds.size} selected section(s) and their nested sub-sections?`))) {
      return;
    }
    if (action === 'move_chapter' && !bulkMoveChapId) {
      showToast('Select a destination chapter', 'error');
      return;
    }
    setBulkActionBusy(true);
    setBulkProblems(null);
    const total = { affected: 0, children_created: 0, ocr_used_count: 0, failed: [], warnings: [] };
    try {
      for (const ids of batches) {
        const res = await api('/api/codification/sections/bulk-action', {
          method: 'POST',
          body: JSON.stringify({
            section_ids: ids,
            action,
            include_descendants: action !== 'reextract',
            target_chapter_id: action === 'move_chapter' ? Number(bulkMoveChapId) : null,
            enable_ocr: true,
            split_children: true,
          }),
        });
        total.affected += res.affected || 0;
        total.children_created += res.children_created || 0;
        total.ocr_used_count += res.ocr_used_count || 0;
        total.failed.push(...(res.failed || []));
        total.warnings.push(...(res.warnings || []));
      }
      const extra = total.children_created ? `, ${total.children_created} sub-sections created` : '';
      const ocrNote = total.ocr_used_count ? `, OCR on ${total.ocr_used_count}` : '';
      const failNote = total.failed.length ? ` (${total.failed.length} failed)` : '';
      showToast(`Bulk ${action}: ${total.affected} affected${extra}${ocrNote}${failNote}`, total.failed.length ? 'error' : 'ok');
      if (action === 'delete' || action === 'move_chapter') {
        setSelectedIds(new Set());
      }
    } catch (err) {
      showToast(err.message || `Bulk ${action} failed`, 'error');
    } finally {
      // Earlier batches may have gone through even when a later one failed
      setBulkProblems(total);
      await loadCode();
      setBulkActionBusy(false);
    }
  };

  const toggleSelectId = (id) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleSelectChapter = (chap) => {
    const chapIds = collectChapterSectionIds(chap);
    if (!chapIds.length) return;
    setSelectedIds((prev) => {
      const next = new Set(prev);
      const allSelected = chapIds.every((id) => next.has(id));
      for (const id of chapIds) {
        if (allSelected) next.delete(id);
        else next.add(id);
      }
      return next;
    });
  };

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
        onBack={() => openSection(null)}
        onSaved={loadCode}
        onReload={async () => {
          await loadCode();
          setEditorKey((k) => k + 1);
        }}
      />
    );
  }

  const selectedAddChapter = allChapters.find((c) => String(c.id) === String(newSecChapId));
  const parentCandidates = selectedAddChapter ? flattenTreeSections(selectedAddChapter.sections || [], selectedAddChapter, []) : [];

  const renderAdminSectionRows = (sections, depth = 0) => {
    const rows = [];
    for (const s of sections || []) {
      const children = s.children || [];
      const hasChildren = children.length > 0;
      const isOpen = hasChildren && (Boolean(search.trim()) || !!expandedAdminRows[s.id]);
      rows.push(
        <tr key={s.id}>
          <td style={{ width: 32 }}>
            <input
              type="checkbox"
              style={{ width: 'auto' }}
              aria-label={`Select section ${s.section_number}`}
              checked={selectedIds.has(s.id)}
              onChange={() => toggleSelectId(s.id)}
            />
          </td>
          <td style={{ paddingLeft: `${0.5 + depth * 1.25}rem` }}>
            {hasChildren ? (
              <button
                type="button"
                className="link-btn"
                style={{ marginRight: 6, textDecoration: 'none' }}
                aria-expanded={isOpen}
                aria-label={isOpen ? `Collapse ${s.section_number}` : `Expand ${s.section_number}`}
                onClick={() => setExpandedAdminRows((prev) => ({ ...prev, [s.id]: !isOpen }))}
              >
                <span aria-hidden="true">{isOpen ? '▾' : '▸'}</span>
              </button>
            ) : depth > 0 ? (
              <span className="muted" aria-hidden="true" style={{ marginRight: 6 }}>↳</span>
            ) : null}
            <strong>{s.section_number}</strong>
            {hasChildren && <span className="muted" style={{ fontSize: '.78rem', marginLeft: 5 }}>({children.length})</span>}
          </td>
          <td>{s.title}</td>
          <td><span className={`badge ${s.is_published ? 'active' : 'draft'}`}>{s.is_published ? 'Published' : 'Draft'}</span></td>
          <td className="muted" style={{ fontSize: '.84rem' }}>
            {s.has_uploaded_pdf ? 'Uploaded PDF' : (s.source_pdf_url ? 'External PDF' : (depth > 0 ? 'Sub-Section' : 'No PDF'))}
            {s.body ? ' · Has Text' : ''}
          </td>
          <td>
            <RowActions label={`More actions for section ${s.section_number}`}>
              <button
                type="button"
                className="btn sm primary"
                aria-label={`Edit / Codify section ${s.section_number}`}
                data-focus-key={`section-${s.id}`}
                onClick={() => openSection(s.id)}
              >
                Edit / Codify
              </button>
              <a className="btn sm" aria-label={`Open PDF for section ${s.section_number} (opens in new tab)`} href={`/api/codification/sections/${s.id}/pdf`} target="_blank" rel="noreferrer">PDF<span className="sr-only"> (opens in new tab)</span></a>
              <button
                type="button"
                className="btn sm danger"
                aria-label={`Delete section ${s.section_number}`}
                onClick={async () => {
                  if (!(await confirmAction(`Delete Section ${s.section_number}${hasChildren ? ' and its child sub-sections' : ''}?`))) return;
                  await api(`/api/codification/sections/${s.id}`, { method: 'DELETE' });
                  await loadCode();
                }}
              >
                Delete
              </button>
            </RowActions>
          </td>
        </tr>,
      );
      if (isOpen) {
        rows.push(...renderAdminSectionRows(children, depth + 1));
      }
    }
    return rows;
  };

  return (
    <section ref={keepRef} id="section-codification-admin">
      <div className="between" style={{ marginBottom: '1rem' }}>
        <h1 style={{ margin: 0 }}>City Code Editor</h1>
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
        <div className="error-msg" role="alert" style={{ marginBottom: '1rem' }}>
          The City Code could not be loaded. {loadErr}{' '}
          <button type="button" className="btn sm" onClick={loadCode}>Try again</button>
        </div>
      )}
      {editingId && !loading && !loadErr && (
        <div className="error-msg" role="alert" style={{ marginBottom: '1rem' }}>
          That section no longer exists. It may have been deleted.
        </div>
      )}

      {tab === 'import' && (
        <CodificationImportStudio me={me} chapters={allChapters} onRefresh={loadCode} />
      )}

      {tab === 'tree' && (
      <>
      {/* SEARCH + MANUAL ADD */}
      <div className="card">
        <div className="row" style={{ marginBottom: '.85rem', alignItems: 'flex-end' }}>
          <div className="field" style={{ flex: 2, minWidth: '220px' }}>
            <label htmlFor="code-admin-search">Search City Code</label>
            <input id="code-admin-search" type="search" placeholder="Search by section #, title, ordinance, or text..." value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
        </div>

        <form
          className="row"
          style={{ marginBottom: '.75rem', alignItems: 'flex-end' }}
          onSubmit={async (e) => {
            e.preventDefault();
            setAddChapterError(null);
            try {
              await api('/api/codification/chapters', {
                method: 'POST',
                body: JSON.stringify({ code_prefix: newPrefix.trim(), title: newChapTitle.trim(), sort_order: allChapters.length + 1 }),
              });
              setNewPrefix(''); setNewChapTitle('');
              showToast('Chapter added', 'ok');
              await loadCode();
            } catch (err) {
              setAddChapterError(err);
            }
          }}
        >
          <FormError error={addChapterError} />
          <div className="field" style={{ minWidth: '110px' }}>
            <label htmlFor="codificationadminpage-chapter-prefix">Chapter Prefix (required)</label>
            <input id="codificationadminpage-chapter-prefix" required placeholder="e.g. 10XX" name="code_prefix" value={newPrefix} onChange={(e) => setNewPrefix(e.target.value)} />
          </div>
          <div className="field" style={{ flex: 2, minWidth: '200px' }}>
            <label htmlFor="codificationadminpage-new-chapter-title">New Chapter Title (required)</label>
            <input id="codificationadminpage-new-chapter-title" required placeholder="e.g. Environmental Regulations" name="title" value={newChapTitle} onChange={(e) => setNewChapTitle(e.target.value)} />
          </div>
          <button type="submit" className="btn sm primary">Add Chapter</button>
        </form>

        <form
          className="row"
          style={{ alignItems: 'flex-end' }}
          onSubmit={async (e) => {
            e.preventDefault();
            setAddSectionError(null);
            setAddWarnings([]);
            try {
              const created = await api('/api/codification/sections', {
                method: 'POST',
                body: JSON.stringify({
                  chapter_id: Number(newSecChapId),
                  parent_id: newSecParentId ? Number(newSecParentId) : null,
                  section_number: newSecNum.trim(),
                  title: newSecTitle.trim(),
                }),
              });
              setAddWarnings(created?.warnings || []);
              setNewSecNum(''); setNewSecTitle('');
              showToast('Section added as a draft. Open it to add the text and publish it.', 'ok');
              await loadCode();
            } catch (err) {
              setAddSectionError(err);
            }
          }}
        >
          <FormError error={addSectionError} />
          {addWarnings.length > 0 && (
            <div role="status" className="code-lib-notice" style={{ flexBasis: '100%' }}>
              <strong>Saved, but check these:</strong> {addWarnings.join(' ')}
            </div>
          )}
          <div className="field" style={{ minWidth: '175px' }}>
            <label htmlFor="codificationadminpage-chapter">Chapter</label>
            <select id="codificationadminpage-chapter" name="chapter_id" value={newSecChapId} onChange={(e) => { setNewSecChapId(e.target.value); setNewSecParentId(''); }}>
              {allChapters.map(c => <option key={c.id} value={c.id}>{c.code_prefix} — {c.title}</option>)}
            </select>
          </div>
          <div className="field" style={{ minWidth: '165px' }}>
            <label htmlFor="codificationadminpage-parent-section-optional">Parent Section (optional)</label>
            <select id="codificationadminpage-parent-section-optional" name="parent_id" value={newSecParentId} onChange={(e) => setNewSecParentId(e.target.value)}>
              <option value="">Top-level section</option>
              {parentCandidates.map((p) => (
                <option key={p.id} value={p.id}>
                  {`${'— '.repeat(p.ancestors?.length || 0)}${p.section_number} ${p.title}`}
                </option>
              ))}
            </select>
          </div>
          <div className="field" style={{ minWidth: '100px' }}>
            <label htmlFor="codificationadminpage-section">Section # (required)</label>
            <input id="codificationadminpage-section" required placeholder="e.g. 101.010" name="section_number" value={newSecNum} onChange={(e) => setNewSecNum(e.target.value)} />
          </div>
          <div className="field" style={{ flex: 2, minWidth: '180px' }}>
            <label htmlFor="codificationadminpage-new-section-title">New Section Title (required)</label>
            <input id="codificationadminpage-new-section-title" required placeholder="e.g. Stormwater Runoff" name="title" value={newSecTitle} onChange={(e) => setNewSecTitle(e.target.value)} />
          </div>
          <button type="submit" className="btn sm primary">Add Section</button>
        </form>
        <p className="muted" style={{ margin: '.4rem 0 0', fontSize: '.84rem' }}>New sections start as drafts. Residents see them after you publish.</p>
      </div>

      {/* BULK ACTION BAR WHEN ROWS ARE SELECTED */}
      {selectedIds.size > 0 && (
        <div className="code-lib-bulk-bar" role="region" aria-label="Bulk City Code actions">
          <strong>{selectedIds.size} selected</strong>
          <div className="actions" style={{ alignItems: 'center' }}>
            <BusyButton aria-label="Publish selected sections" type="button" className="btn sm primary" busy={bulkActionBusy} onClick={() => runBulkTableAction('publish')}>
              Publish
            </BusyButton>
            <BusyButton type="button" className="btn sm" busy={bulkActionBusy} onClick={() => runBulkTableAction('unpublish')}>
              Set Draft
            </BusyButton>
            <BusyButton type="button" className="btn sm" busy={bulkActionBusy} onClick={() => runBulkTableAction('split')}>
              Auto-Split
            </BusyButton>
            <BusyButton type="button" className="btn sm" busy={bulkActionBusy} onClick={() => runBulkTableAction('reformat')}>
              Clean &amp; Format
            </BusyButton>
            <BusyButton type="button" className="btn sm" busy={bulkActionBusy} onClick={() => runBulkTableAction('reextract')}>
              Re-Extract / OCR
            </BusyButton>
            <select
              aria-label="Move selected sections to chapter"
              style={{ width: 'auto', padding: '.25rem .45rem', fontSize: '.82rem' }}
              value={bulkMoveChapId}
              onChange={(e) => setBulkMoveChapId(e.target.value)}
            >
              {allChapters.map((c) => <option key={c.id} value={c.id}>{c.code_prefix} — {c.title}</option>)}
            </select>
            <BusyButton aria-label="Move selected sections" type="button" className="btn sm" busy={bulkActionBusy || !bulkMoveChapId} onClick={() => runBulkTableAction('move_chapter')}>
              Move
            </BusyButton>
            <BusyButton aria-label="Delete selected sections" type="button" className="btn sm danger" busy={bulkActionBusy} onClick={() => runBulkTableAction('delete')}>
              Delete
            </BusyButton>
            <BusyButton type="button" className="btn sm" busy={bulkActionBusy} onClick={() => setSelectedIds(new Set())}>
              Clear
            </BusyButton>
          </div>
        </div>
      )}

      {bulkProblems && <ImportProblems failed={bulkProblems.failed} warnings={bulkProblems.warnings} />}

      {loading && <LoadingSkeleton variant="table" label="Loading City Code…" />}
      {!loading && !loadErr && !chapters.length && (
        <p className="muted">{search.trim() ? 'No sections match your search.' : 'No chapters yet. Add one above or use the import studio.'}</p>
      )}

      {chapters.map(c => {
        const chapAllIds = collectChapterSectionIds(c);
        const chapAllSelected = chapAllIds.length > 0 && chapAllIds.every((id) => selectedIds.has(id));
        const isChapOpen = Boolean(search.trim()) || !!expandedChapters[c.id];
        const panelId = `chapter-panel-${c.id}`;
        return (
          <div key={c.id} className="card">
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '.6rem', flexWrap: 'wrap' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '.6rem', flexWrap: 'wrap' }}>
                <input
                  type="checkbox"
                  style={{ width: 'auto' }}
                  aria-label={`Select all sections in ${c.code_prefix}`}
                  checked={chapAllSelected}
                  onChange={() => toggleSelectChapter(c)}
                />
                <button
                  type="button"
                  aria-expanded={isChapOpen}
                  aria-controls={panelId}
                  onClick={() => setExpandedChapters((prev) => ({ ...prev, [c.id]: !isChapOpen }))}
                  style={{
                    background: 'none',
                    border: 'none',
                    padding: '.15rem 0',
                    margin: 0,
                    cursor: 'pointer',
                    font: 'inherit',
                    fontWeight: 700,
                    fontSize: '1rem',
                    color: 'inherit',
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '.55rem',
                    flexWrap: 'wrap',
                    textAlign: 'left',
                  }}
                >
                  <span aria-hidden="true" style={{ width: '1rem', display: 'inline-block' }}>{isChapOpen ? '▾' : '▸'}</span>
                  <span className="badge neutral">{c.code_prefix}</span>
                  <span>{c.title}</span>
                  <StatusBadge status={c.is_published !== false ? 'published' : 'hidden'} />
                  <span className="muted" style={{ fontWeight: 400 }}>({(c.sections || []).length} top-level)</span>
                </button>
              </div>
              <div className="actions">
                <BusyButton
                  type="button"
                  className="btn sm"
                  aria-label={`Sync PDFs for chapter ${c.code_prefix}`}
                  busy={bulkActionBusy}
                  onClick={async () => {
                    setBulkActionBusy(true);
                    setBulkProblems(null);
                    try {
                      const res = await syncLinkedPdfs({
                        chapter_id: c.id,
                        only_empty: true,
                        reformat_existing: true,
                        split_children: true,
                        enable_ocr: true,
                        split_existing_monoliths: true,
                      });
                      setBulkProblems(res);
                      const failNote = res.failed.length ? `, ${res.failed.length} failed` : '';
                      showToast(`Synced ${c.code_prefix}: ${res.imported} imported, ${res.children_created} sub-sections${failNote}`, res.failed.length ? 'error' : 'ok');
                      await loadCode();
                    } catch (err) {
                      showToast(err.message || 'Linked PDF sync failed', 'error');
                    } finally {
                      setBulkActionBusy(false);
                    }
                  }}
                >
                  Sync PDFs
                </BusyButton>
                <button
                  type="button"
                  className="btn sm"
                  aria-label={`Edit chapter ${c.code_prefix}`}
                  onClick={() => {
                    setEditingChapter({
                      id: c.id,
                      code_prefix: c.code_prefix || '',
                      title: c.title || '',
                    });
                  }}
                >
                  Edit Chapter
                </button>
                <button
                  type="button"
                  className="btn sm"
                  aria-label={`${c.is_published !== false ? 'Hide' : 'Publish'} chapter ${c.code_prefix}`}
                  onClick={async () => {
                    await api(`/api/codification/chapters/${c.id}`, {
                      method: 'PATCH',
                      body: JSON.stringify({ is_published: c.is_published === false }),
                    });
                    await loadCode();
                  }}
                >
                  {c.is_published !== false ? 'Hide' : 'Publish'}
                </button>
                <button
                  type="button"
                  className="btn sm danger"
                  aria-label={`Delete chapter ${c.code_prefix}`}
                  onClick={async () => {
                    if (!(await confirmAction(`Delete chapter "${c.code_prefix} — ${c.title}" and all its sections?`))) return;
                    await api(`/api/codification/chapters/${c.id}`, { method: 'DELETE' });
                    showToast('Chapter deleted', 'ok');
                    await loadCode();
                  }}
                >
                  Delete
                </button>
              </div>
            </div>
            {isChapOpen && (
              <div
                id={panelId}
                role="region"
                aria-label={`Sections in ${c.code_prefix} ${c.title}`}
                tabIndex={0}
                style={{ marginTop: '.85rem', overflowX: 'auto' }}
              >
                <DataTable aria-label={`Sections in ${c.code_prefix} ${c.title}`}>
                  <thead>
                    <tr><th scope="col" style={{ width: 32 }}><span className="sr-only">Select</span></th><th scope="col">Section</th><th scope="col">Title</th><th scope="col">Status</th><th scope="col">PDF / Text</th><th scope="col">Actions</th></tr>
                  </thead>
                  <tbody>
                    {renderAdminSectionRows(c.sections || [], 0)}
                  </tbody>
                </DataTable>
              </div>
            )}
          </div>
        );
      })}
      </>
      )}

      {editingChapter && (
        <ModalDialog
          ariaLabelledBy="edit-chapter-title"
          onClose={() => { if (!savingChapter) setEditingChapter(null); }}
          className="modal-backdrop"
        >
          <div className="modal-card sm">
            <ModalHeader id="edit-chapter-title" onClose={() => { if (!savingChapter) setEditingChapter(null); }}>Edit Code Chapter</ModalHeader>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                setChapterError(null);
                setSavingChapter(true);
                try {
                  await api(`/api/codification/chapters/${editingChapter.id}`, {
                    method: 'PATCH',
                    body: JSON.stringify({
                      code_prefix: editingChapter.code_prefix.trim(),
                      title: editingChapter.title.trim(),
                    }),
                  });
                  showToast('Chapter updated', 'ok');
                  setEditingChapter(null);
                  await loadCode();
                } catch (err) {
                  setChapterError(err);
                } finally {
                  setSavingChapter(false);
                }
              }}
              style={{ display: 'grid', gap: '.75rem' }}
            >
              <FormError error={chapterError} fields={{ code_prefix: 'chap-edit-prefix', title: 'chap-edit-title' }} />
              <div className="field">
                <label htmlFor="chap-edit-prefix">Chapter Prefix (required)</label>
                <input id="chap-edit-prefix" required value={editingChapter.code_prefix} onChange={(e) => { const { value } = e.target; setEditingChapter((f) => ({ ...f, code_prefix: value })); }} />
              </div>
              <div className="field">
                <label htmlFor="chap-edit-title">Chapter Title (required)</label>
                <input id="chap-edit-title" required value={editingChapter.title} onChange={(e) => { const { value } = e.target; setEditingChapter((f) => ({ ...f, title: value })); }} />
              </div>
              <div className="actions" style={{ justifyContent: 'flex-end' }}>
                <BusyButton type="button" className="btn" busy={savingChapter} onClick={() => setEditingChapter(null)}>Cancel</BusyButton>
                <BusyButton type="submit" className="btn primary" busy={savingChapter}>{savingChapter ? 'Saving…' : 'Save Chapter'}</BusyButton>
              </div>
            </form>
          </div>
        </ModalDialog>
      )}
    </section>
  );
}
