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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { handleTabListKeyDown } from '../../core/a11y.js';
import ModalDialog from '../../core/ModalDialog.jsx';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { buildSectionMap, flattenTreeSections } from './codeHelpers.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';

import { SectionEditor } from './SectionEditor.jsx';
import CodificationImportStudio from './CodificationImportStudio.jsx';

const CODIFICATION_TABS = ['tree', 'import'];

function collectChapterSectionIds(chapter) {
  return flattenTreeSections(chapter?.sections || [], chapter || {}, []).map((s) => s.id);
}


export default function CodificationAdminPage({ initialTab = '', initialSectionId = null }) {
  const [chapters, setChapters] = useState([]);
  const [search, setSearch] = useState('');
  const [editingSec, setEditingSec] = useState(null);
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

  const loadSeqRef = useRef(0);

  const loadCode = useCallback(async (q = '') => {
    const seq = ++loadSeqRef.current;
    const data = await api(`/api/codification/admin?q=${encodeURIComponent(q)}`);
    if (seq !== loadSeqRef.current) return;
    const chaps = Array.isArray(data.chapters) ? data.chapters : [];
    setChapters(chaps);
    setNewSecChapId(prev => (prev && chaps.some(c => String(c.id) === prev) ? prev : (chaps[0] ? String(chaps[0].id) : '')));
    setBulkMoveChapId(prev => (prev && chaps.some(c => String(c.id) === prev) ? prev : (chaps[0] ? String(chaps[0].id) : '')));
  }, []);

  useEffect(() => {
    const t = setTimeout(() => {
      loadCode(search).catch(e => showToast(e.message, 'error'));
    }, search ? 150 : 0);
    return () => clearTimeout(t);
  }, [loadCode, search, showToast]);

  useEffect(() => {
    const onAiAction = () => loadCode(search).catch(() => {});
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadCode, search]);

  const runBulkTableAction = async (action) => {
    const ids = Array.from(selectedIds);
    if (!ids.length) return;
    if (action === 'delete' && !(await confirmAction(`Delete ${ids.length} selected section(s) and their nested sub-sections?`))) {
      return;
    }
    if (action === 'move_chapter' && !bulkMoveChapId) {
      showToast('Select a destination chapter', 'error');
      return;
    }
    setBulkActionBusy(true);
    try {
      const res = await api('/api/codification/sections/bulk-action', {
        method: 'POST',
        body: JSON.stringify({
          section_ids: ids,
          action,
          include_descendants: true,
          target_chapter_id: action === 'move_chapter' ? Number(bulkMoveChapId) : null,
          enable_ocr: true,
          split_children: true,
        }),
      });
      const extra = res.children_created ? `, ${res.children_created} sub-sections created` : '';
      const ocrNote = res.ocr_used_count ? `, OCR on ${res.ocr_used_count}` : '';
      const failNote = (res.failed || []).length ? ` (${res.failed.length} failed)` : '';
      showToast(`Bulk ${action}: ${res.affected} affected${extra}${ocrNote}${failNote}`, (res.failed || []).length ? 'error' : 'ok');
      if (action === 'delete' || action === 'move_chapter') {
        setSelectedIds(new Set());
      }
      await loadCode(search);
    } catch (err) {
      showToast(err.message || `Bulk ${action} failed`, 'error');
    } finally {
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

  useEffect(() => {
    if (typeof location === 'undefined' || chapters.length === 0) return;
    const m = location.pathname.match(/^\/app\/codification-admin\/sections\/(\d+)$/);
    const targetId = m ? Number(m[1]) : initialSectionId;
    if (!targetId || editingSec?.id === targetId) return;
    const found = chapters
      .flatMap((ch) => flattenTreeSections(ch.sections || [], ch))
      .find((s) => s.id === targetId);
    if (found) setEditingSec(found);
  }, [chapters, editingSec?.id, initialSectionId]);

  if (editingSec) {
    return (
      <SectionEditor
        section={editingSec}
        allSectionsMap={buildSectionMap(chapters)}
        onBack={() => {
          setEditingSec(null);
          if (typeof history !== 'undefined' && typeof location !== 'undefined' && location.pathname !== '/app/codification-admin') {
            history.pushState(null, '', '/app/codification-admin');
          }
        }}
        onSaved={() => loadCode(search)}
      />
    );
  }

  const selectedAddChapter = chapters.find((c) => String(c.id) === String(newSecChapId));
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
            <div className="actions">
              <button
                type="button"
                className="btn sm primary"
                aria-label={`Edit section ${s.section_number}`}
                onClick={() => {
                  setEditingSec(s);
                  if (typeof history !== 'undefined' && typeof location !== 'undefined') {
                    const target = `/app/codification-admin/sections/${s.id}`;
                    if (location.pathname !== target) history.pushState(null, '', target);
                  }
                }}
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
                  await loadCode(search);
                }}
              >
                Delete
              </button>
            </div>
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
    <section id="section-codification-admin">
      <div className="between" style={{ marginBottom: '1rem' }}>
        <h1 style={{ margin: 0 }}>City Code &amp; Rules</h1>
        <a href="/code" target="_blank" rel="noreferrer" className="btn sm">Open Public Code Reader<span className="sr-only"> (opens in new tab)</span></a>
      </div>

      <div className="tabs" role="tablist" aria-label="City code administration sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'tree'} tabIndex={tab === 'tree' ? 0 : -1} type="button" className={`btn sm${tab === 'tree' ? ' active' : ''}`} onClick={() => setTab('tree')}>
          Code Tree &amp; Editor ({chapters.length})
        </button>
        <button role="tab" aria-selected={tab === 'import'} tabIndex={tab === 'import' ? 0 : -1} type="button" className={`btn sm${tab === 'import' ? ' active' : ''}`} onClick={() => setTab('import')}>
          Bulk Import &amp; Codify Studio
        </button>
      </div>

      {tab === 'import' && (
        <CodificationImportStudio chapters={chapters} onRefresh={() => loadCode(search)} />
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
            await api('/api/codification/chapters', {
              method: 'POST',
              body: JSON.stringify({ code_prefix: newPrefix.trim(), title: newChapTitle.trim(), sort_order: chapters.length + 1 }),
            });
            setNewPrefix(''); setNewChapTitle('');
            showToast('Chapter added', 'ok');
            await loadCode(search);
          }}
        >
          <div className="field" style={{ minWidth: '110px' }}>
            <label htmlFor="codificationadminpage-chapter-prefix">Chapter Prefix</label>
            <input id="codificationadminpage-chapter-prefix" required placeholder="e.g. 10XX" value={newPrefix} onChange={(e) => setNewPrefix(e.target.value)} />
          </div>
          <div className="field" style={{ flex: 2, minWidth: '200px' }}>
            <label htmlFor="codificationadminpage-new-chapter-title">New Chapter Title</label>
            <input id="codificationadminpage-new-chapter-title" required placeholder="e.g. Environmental Regulations" value={newChapTitle} onChange={(e) => setNewChapTitle(e.target.value)} />
          </div>
          <button type="submit" className="btn sm primary">Add Chapter</button>
        </form>

        <form
          className="row"
          style={{ alignItems: 'flex-end' }}
          onSubmit={async (e) => {
            e.preventDefault();
            await api('/api/codification/sections', {
              method: 'POST',
              body: JSON.stringify({
                chapter_id: Number(newSecChapId),
                parent_id: newSecParentId ? Number(newSecParentId) : null,
                section_number: newSecNum.trim(),
                title: newSecTitle.trim(),
              }),
            });
            setNewSecNum(''); setNewSecTitle('');
            showToast('Section added', 'ok');
            await loadCode(search);
          }}
        >
          <div className="field" style={{ minWidth: '175px' }}>
            <label htmlFor="codificationadminpage-chapter">Chapter</label>
            <select id="codificationadminpage-chapter" value={newSecChapId} onChange={(e) => { setNewSecChapId(e.target.value); setNewSecParentId(''); }}>
              {chapters.map(c => <option key={c.id} value={c.id}>{c.code_prefix} — {c.title}</option>)}
            </select>
          </div>
          <div className="field" style={{ minWidth: '165px' }}>
            <label htmlFor="codificationadminpage-parent-section-optional">Parent Section (optional)</label>
            <select id="codificationadminpage-parent-section-optional" value={newSecParentId} onChange={(e) => setNewSecParentId(e.target.value)}>
              <option value="">Top-level section</option>
              {parentCandidates.map((p) => (
                <option key={p.id} value={p.id}>
                  {`${'— '.repeat(p.ancestors?.length || 0)}${p.section_number} ${p.title}`}
                </option>
              ))}
            </select>
          </div>
          <div className="field" style={{ minWidth: '100px' }}>
            <label htmlFor="codificationadminpage-section">Section #</label>
            <input id="codificationadminpage-section" required placeholder="e.g. 101.010" value={newSecNum} onChange={(e) => setNewSecNum(e.target.value)} />
          </div>
          <div className="field" style={{ flex: 2, minWidth: '180px' }}>
            <label htmlFor="codificationadminpage-new-section-title">New Section Title</label>
            <input id="codificationadminpage-new-section-title" required placeholder="e.g. Stormwater Runoff" value={newSecTitle} onChange={(e) => setNewSecTitle(e.target.value)} />
          </div>
          <button type="submit" className="btn sm primary">Add Section</button>
        </form>
      </div>

      {/* BULK ACTION BAR WHEN ROWS ARE SELECTED */}
      {selectedIds.size > 0 && (
        <div className="code-lib-bulk-bar" role="region" aria-label="Bulk City Code actions">
          <strong>{selectedIds.size} selected</strong>
          <div className="actions" style={{ alignItems: 'center' }}>
            <button type="button" className="btn sm primary" disabled={bulkActionBusy} onClick={() => runBulkTableAction('publish')}>
              Publish
            </button>
            <button type="button" className="btn sm" disabled={bulkActionBusy} onClick={() => runBulkTableAction('unpublish')}>
              Set Draft
            </button>
            <button type="button" className="btn sm" disabled={bulkActionBusy} onClick={() => runBulkTableAction('split')}>
              Auto-Split
            </button>
            <button type="button" className="btn sm" disabled={bulkActionBusy} onClick={() => runBulkTableAction('reformat')}>
              Clean &amp; Format
            </button>
            <button type="button" className="btn sm" disabled={bulkActionBusy} onClick={() => runBulkTableAction('reextract')}>
              Re-Extract / OCR
            </button>
            <select
              aria-label="Move selected sections to chapter"
              style={{ width: 'auto', padding: '.25rem .45rem', fontSize: '.82rem' }}
              value={bulkMoveChapId}
              onChange={(e) => setBulkMoveChapId(e.target.value)}
            >
              {chapters.map((c) => <option key={c.id} value={c.id}>{c.code_prefix} — {c.title}</option>)}
            </select>
            <button type="button" className="btn sm" disabled={bulkActionBusy || !bulkMoveChapId} onClick={() => runBulkTableAction('move_chapter')}>
              Move
            </button>
            <button type="button" className="btn sm danger" disabled={bulkActionBusy} onClick={() => runBulkTableAction('delete')}>
              Delete
            </button>
            <button type="button" className="btn sm" disabled={bulkActionBusy} onClick={() => setSelectedIds(new Set())}>
              Clear
            </button>
          </div>
        </div>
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
                  <span className="badge active">{c.code_prefix}</span>
                  <span>{c.title}</span>
                  <span className="badge draft">{c.is_published !== false ? 'Published' : 'Hidden'}</span>
                  <span className="muted" style={{ fontWeight: 400 }}>({(c.sections || []).length} top-level)</span>
                </button>
              </div>
              <div className="actions">
                <button
                  type="button"
                  className="btn sm"
                  aria-label={`Sync PDFs for chapter ${c.code_prefix}`}
                  disabled={bulkActionBusy}
                  onClick={async () => {
                    setBulkActionBusy(true);
                    try {
                      const res = await api('/api/codification/import-linked-pdfs', {
                        method: 'POST',
                        body: JSON.stringify({
                          chapter_id: c.id,
                          only_empty: true,
                          reformat_existing: true,
                          split_children: true,
                          enable_ocr: true,
                          split_existing_monoliths: true,
                        }),
                      });
                      showToast(`Synced ${c.code_prefix}: ${res.imported || 0} imported, ${res.children_created || 0} sub-sections`, 'ok');
                      await loadCode(search);
                    } catch (err) {
                      showToast(err.message || 'Linked PDF sync failed', 'error');
                    } finally {
                      setBulkActionBusy(false);
                    }
                  }}
                >
                  Sync PDFs
                </button>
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
                    await loadCode(search);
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
                    await loadCode(search);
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
                <table aria-label={`Sections in ${c.code_prefix} ${c.title}`}>
                  <thead>
                    <tr><th scope="col" style={{ width: 32 }}><span className="sr-only">Select</span></th><th scope="col">Section</th><th scope="col">Title</th><th scope="col">Status</th><th scope="col">PDF / Text</th><th scope="col">Actions</th></tr>
                  </thead>
                  <tbody>
                    {renderAdminSectionRows(c.sections || [], 0)}
                  </tbody>
                </table>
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
          style={{
            position: 'fixed', inset: 0, background: 'rgba(15, 23, 42, 0.45)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem', zIndex: 1000,
          }}
        >
          <div className="card" style={{ width: '100%', maxWidth: '440px', margin: 0 }}>
            <h2 id="edit-chapter-title" style={{ marginTop: 0 }}>Edit Code Chapter</h2>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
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
                  await loadCode(search);
                } catch (err) {
                  showToast(err.message || 'Failed to update chapter', 'error');
                } finally {
                  setSavingChapter(false);
                }
              }}
              style={{ display: 'grid', gap: '.75rem' }}
            >
              <div className="field">
                <label htmlFor="chap-edit-prefix">Chapter Prefix *</label>
                <input id="chap-edit-prefix" required value={editingChapter.code_prefix} onChange={(e) => setEditingChapter((f) => ({ ...f, code_prefix: e.target.value }))} />
              </div>
              <div className="field">
                <label htmlFor="chap-edit-title">Chapter Title *</label>
                <input id="chap-edit-title" required value={editingChapter.title} onChange={(e) => setEditingChapter((f) => ({ ...f, title: e.target.value }))} />
              </div>
              <div className="actions" style={{ justifyContent: 'flex-end' }}>
                <button type="button" className="btn" disabled={savingChapter} onClick={() => setEditingChapter(null)}>Cancel</button>
                <button type="submit" className="btn primary" disabled={savingChapter}>{savingChapter ? 'Saving…' : 'Save Chapter'}</button>
              </div>
            </form>
          </div>
        </ModalDialog>
      )}
    </section>
  );
}
