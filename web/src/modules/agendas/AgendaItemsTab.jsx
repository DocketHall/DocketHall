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

import React, { useEffect, useMemo, useRef, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { api, formatSize, formatDateOnly } from '../../core/api.js';
import { checkPdfFileBeforeUpload } from '../../core/a11y.js';
import { InlineEditable } from '../../core/InlineEditable.jsx';
import PdfComplianceButton from '../../core/PdfComplianceButton.jsx';
import { useToast } from '../../core/toast.jsx';
import { CreateTodoModal, isAgendaFinalized } from './BacklogPage.jsx';
import { useFeature } from '../../core/features.js';
import { AdoptToCodeForm, ArchiveToRecordsForm, InlineTemplateDocForm, InlineTextDocForm } from './AgendaItemForms.jsx';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { holdFocus } from '../../core/holdFocus.js';

function TransferSelect({ otherAgendas, className, placeholder, ariaLabel, subjectLabel, onTransfer, onNavigate }) {
  const showToast = useToast();
  const [busy, setBusy] = useState(false);
  if (!otherAgendas.length) return null;

  return (
    <select
      className={`btn sm ${className}`}
      style={{ width: 'auto', maxWidth: '100%' }}
      aria-label={ariaLabel}
      aria-disabled={busy || undefined}
      defaultValue=""
      onChange={async (e) => {
        const raw = e.target.value;
        if (busy) { e.target.value = ''; return; }
        if (!raw) return;
        const [mode, idStr] = raw.split(':');
        const targetId = Number(idStr);
        const targetTitle = e.target.options[e.target.selectedIndex].textContent;
        const verb = mode === 'copy' ? 'Copy' : 'Move';
        if (!(await confirmAction(`${verb} ${subjectLabel} to "${targetTitle}"?`))) {
          e.target.value = '';
          return;
        }
        const select = e.target;
        setBusy(true);
        try {
          await onTransfer(targetId, mode === 'copy');
          showToast(
            `${mode === 'copy' ? 'Copied' : 'Moved'} ${subjectLabel} to "${targetTitle}"`,
            'ok',
            { label: 'Open', onClick: () => onNavigate(`#agendas/${targetId}`) },
          );
        } catch (err) {
          showToast(err.message, 'error');
        } finally {
          select.value = '';
          setBusy(false);
        }
      }}
    >
      <option value="">{placeholder}</option>
      {[['move', 'Move to…'], ['copy', 'Copy to…']].map(([mode, grpLbl]) => (
        <optgroup key={mode} label={grpLbl}>
          {otherAgendas.map(oa => (
            <option key={`${mode}-${oa.id}`} value={`${mode}:${oa.id}`}>
              {oa.meeting_date ? `${oa.title} (${formatDateOnly(oa.meeting_date)})` : oa.title}
            </option>
          ))}
        </optgroup>
      ))}
    </select>
  );
}

const IMAGE_DOC_RE = /\.(png|jpe?g)$/i;

/** The description a picture attachment needs before the agenda can be finalized or scheduled. */
function ImageDescription({ doc, url, onSaved }) {
  const [draft, setDraft] = useState(doc.alt_text || '');
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);
  useEffect(() => { setDraft(doc.alt_text || ''); }, [doc.alt_text]);
  const id = `doc-alt-${doc.id}`;

  return (
    <form
      className="row"
      style={{ flexBasis: '100%', alignItems: 'flex-end', gap: '.4rem' }}
      onSubmit={async (e) => {
        e.preventDefault();
        setError(null);
        setSaving(true);
        try {
          onSaved(await api(url, { method: 'PATCH', body: JSON.stringify({ alt_text: draft.trim() }) }));
          announce(`Image description saved for ${doc.title}`);
        } catch (err) {
          setError(err);
        } finally {
          setSaving(false);
        }
      }}
    >
      <FormError error={error} fields={{ alt_text: id }} />
      <div className="field" style={{ flex: 1, minWidth: '180px' }}>
        <label htmlFor={id}>Image description<span className="sr-only"> for {doc.title}</span></label>
        <input id={id} value={draft} maxLength={2000} onChange={(e) => setDraft(e.target.value)} />
        {!doc.alt_text && <span className="muted" style={{ fontSize: '.8rem' }}>Needed before this agenda can be published.</span>}
      </div>
      <BusyButton type="submit" className="btn sm" aria-label={`Save description: ${doc.title}`} busy={saving}>
        Save description
      </BusyButton>
    </form>
  );
}

function ItemCard({
  agenda,
  item,
  otherAgendas,
  collapsed,
  onToggleCollapse,
  onAgendaUpdated,
  onNavigate,
  onOpenTodoModal,
  dragItemRef,
  dragDocRef,
  dragSectionRef,
}) {
  const [dragPos, setDragPos] = useState(null); // 'top' | 'bottom' | null
  const [fileDragOver, setFileDragOver] = useState(false);
  const [docOverId, setDocOverId] = useState(null); // { id, pos }
  const [docTitle, setDocTitle] = useState('');
  const [docErr, setDocErr] = useState('');
  const [docAlt, setDocAlt] = useState('');
  const [pickedImage, setPickedImage] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef(null);
  const cardRef = useRef(null);
  const backlogOn = useFeature('agendas', 'backlog');
  const showToast = useToast();

  const handleUploadFiles = async (files, explicitTitle = '', altText = '') => {
    if (uploading) return;
    setDocErr('');
    setUploading(true);
    let latest = null;
    const uploaded = [];
    const failed = [];
    for (const f of files) {
      const fd = new FormData();
      fd.append('file', f);
      if (files.length === 1 && explicitTitle) fd.append('title', explicitTitle);
      if (altText && IMAGE_DOC_RE.test(f.name)) fd.append('alt_text', altText);
      try {
        latest = await api(`/api/agendas/${agenda.id}/items/${item.id}/documents`, { method: 'POST', body: fd });
        uploaded.push(f);
      } catch (err) {
        failed.push(`"${f.name}": ${err.message}`);
      }
    }
    if (latest) onAgendaUpdated(latest);
    if (failed.length) {
      setDocErr(`${uploaded.length ? `Uploaded ${uploaded.length} of ${files.length} files. ` : ''}Not uploaded: ${failed.join('; ')}`);
    } else {
      setDocTitle('');
      setDocAlt('');
      setPickedImage(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
    setUploading(false);
    for (const f of uploaded) {
      const res = await checkPdfFileBeforeUpload(f).catch(() => null);
      if (res && !res.compliant) {
        const textFail = (res.checks || []).some((c) => c.id === 'text' && c.status === 'fail');
        showToast(
          textFail
            ? `Accessibility warning: "${f.name}" has no selectable text layer (scanned PDF).`
            : `Accessibility warning: "${f.name}" scored ${res.score}% (${res.summary}). Use Check PDF for details.`,
          'error',
        );
      }
    }
  };

  const docs = item.documents || [];
  const itemMeta = [
    item.presenter && `Presenter: ${item.presenter}`,
    item.recommended_motion && `Motion: ${item.recommended_motion}`,
    item.fiscal_impact && `Fiscal: ${item.fiscal_impact}`,
  ].filter(Boolean);

  return (
    <div
      ref={cardRef}
      className={`item-card${dragPos === 'top' ? ' drag-over-top' : ''}${dragPos === 'bottom' ? ' drag-over-bottom' : ''}${fileDragOver ? ' file-drag-over' : ''}`}
      onDragStart={(e) => {
        if (dragDocRef.current !== null || dragSectionRef.current !== null) return;
        dragItemRef.current = item.id;
        e.dataTransfer.effectAllowed = 'move';
        e.dataTransfer.setData('text/plain', String(item.id));
        cardRef.current?.classList.add('dragging');
      }}
      onDragEnd={() => {
        if (cardRef.current) cardRef.current.draggable = false;
        cardRef.current?.classList.remove('dragging');
        dragItemRef.current = null;
        setDragPos(null);
      }}
      onDragOver={(e) => {
        if (e.dataTransfer?.types && Array.from(e.dataTransfer.types).includes('Files')) {
          if (dragItemRef.current === null && dragDocRef.current === null) {
            e.preventDefault();
            e.dataTransfer.dropEffect = 'copy';
            setFileDragOver(true);
            return;
          }
        }
        if (dragDocRef.current && dragDocRef.current.itemId !== item.id) {
          e.preventDefault();
          e.dataTransfer.dropEffect = 'move';
          return;
        }
        if (dragItemRef.current === null || dragItemRef.current === item.id) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = 'move';
        const rect = cardRef.current.getBoundingClientRect();
        setDragPos(e.clientY - rect.top < rect.height / 2 ? 'top' : 'bottom');
      }}
      onDragLeave={(e) => {
        if (!cardRef.current?.contains(e.relatedTarget)) {
          setDragPos(null);
          setFileDragOver(false);
        }
      }}
      onDrop={async (e) => {
        if (e.dataTransfer?.files?.length && dragItemRef.current === null && dragDocRef.current === null) {
          e.preventDefault();
          e.stopPropagation();
          setFileDragOver(false);
          await handleUploadFiles(Array.from(e.dataTransfer.files));
          return;
        }
        if (dragSectionRef.current !== null) return;
        if (dragDocRef.current && dragDocRef.current.itemId !== item.id) {
          e.preventDefault();
          e.stopPropagation();
          const { itemId: srcItemId, docId } = dragDocRef.current;
          dragDocRef.current = null;
          onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${srcItemId}/documents/${docId}`, {
            method: 'PATCH',
            body: JSON.stringify({ target_item_id: item.id, position: docs.length + 1 }),
          }));
          return;
        }
        if (dragItemRef.current === null || dragItemRef.current === item.id) return;
        e.preventDefault();
        e.stopPropagation();
        const draggedId = dragItemRef.current;
        const fromIdx = agenda.items.findIndex(x => x.id === draggedId);
        const targetIdx = agenda.items.findIndex(x => x.id === item.id);
        const before = dragPos === 'top';
        setDragPos(null);
        dragItemRef.current = null;
        if (fromIdx < 0 || targetIdx < 0) return;
        let newPos = before ? targetIdx + 1 : targetIdx + 2;
        if (fromIdx < targetIdx) newPos -= 1;
        onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${draggedId}`, {
          method: 'PATCH',
          body: JSON.stringify({ position: newPos, section: item.section || '' }),
        }));
      }}
    >
      <div className="item-header" style={collapsed ? { marginBottom: 0 } : undefined}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '.35rem' }}>
          <span
            className="drag-handle"
            aria-hidden="true"
            title="Drag to reorder item"
            onMouseDown={() => { if (cardRef.current) cardRef.current.draggable = true; }}
            onMouseUp={() => { if (cardRef.current) cardRef.current.draggable = false; }}
            onMouseLeave={() => { if (cardRef.current && dragItemRef.current !== item.id) cardRef.current.draggable = false; }}
          >
            &#8942;&#8942;
          </span>
          <BusyButton
            type="button"
            className="btn sm"
            style={{ minWidth: 24, minHeight: 24, padding: '.2rem .45rem', lineHeight: 1.1 }}
            title="Move item up"
            aria-label={`Move item "${item.title}" up`}
            data-focus-key={`item-up-${item.id}`}
            unavailable={item.position <= 1}
            onClick={async (e) => {
              const restore = holdFocus(e.currentTarget);
              const next = Math.max(1, item.position - 1);
              onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
                method: 'PATCH', body: JSON.stringify({ position: next }),
              }));
              announce(`${item.title} moved to position ${next} of ${(agenda.items || []).length}`);
              restore();
            }}
          >
            &uarr;
          </BusyButton>
          <BusyButton
            type="button"
            className="btn sm"
            style={{ minWidth: 24, minHeight: 24, padding: '.2rem .45rem', lineHeight: 1.1 }}
            title="Move item down"
            aria-label={`Move item "${item.title}" down`}
            data-focus-key={`item-down-${item.id}`}
            unavailable={item.position >= (agenda.items || []).length}
            onClick={async (e) => {
              const restore = holdFocus(e.currentTarget);
              const next = item.position + 1;
              onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
                method: 'PATCH', body: JSON.stringify({ position: next }),
              }));
              announce(`${item.title} moved to position ${next} of ${(agenda.items || []).length}`);
              restore();
            }}
          >
            &darr;
          </BusyButton>
          <button
            type="button"
            className="btn sm"
            style={{ minWidth: 24, minHeight: 24, padding: '.2rem .45rem', lineHeight: 1.1 }}
            title={collapsed ? 'Expand item' : 'Collapse item'}
            aria-label={collapsed ? `Expand item "${item.title}"` : `Collapse item "${item.title}"`}
            aria-expanded={!collapsed}
            onClick={onToggleCollapse}
          >
            <span aria-hidden="true">{collapsed ? '▸' : '▾'}</span>
          </button>
          <div>
            <div>
              {item.section && (
                <>
                  <InlineEditable
                    value={item.section}
                    listId="agenda-sections-datalist"
                    className="badge neutral"
                    title={`Click to edit section of ${item.title}`}
                    onSave={async (next) => onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
                      method: 'PATCH', body: JSON.stringify({ section: next }),
                    }))}
                  />{' '}
                </>
              )}
              <span style={{ fontWeight: 700 }}>{item.position}. </span>
              <InlineEditable
                value={item.title}
                required
                title={`Click to edit item title ${item.position}`}
                style={{ fontWeight: 700 }}
                onSave={async (next) => onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
                  method: 'PATCH', body: JSON.stringify({ title: next }),
                }))}
              />
              {item.revision_status && (
                <>{' '}<span className="badge draft">{item.revision_status}</span></>
              )}
              {collapsed && (
                <span className="muted" style={{ fontSize: '.82rem', marginLeft: '.45rem' }}>
                  ({docs.length} {docs.length === 1 ? 'doc' : 'docs'})
                </span>
              )}
            </div>

            {!collapsed && (
              <>
                <InlineEditable
                  as="div"
                  multiline
                  value={item.description || ''}
                  placeholder="Add summary or notes…"
                  className="muted"
                  style={{ marginTop: '.25rem' }}
                  title={`Click to edit summary or notes for ${item.title}`}
                  onSave={async (next) => onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
                    method: 'PATCH', body: JSON.stringify({ description: next }),
                  }))}
                />
                {itemMeta.length > 0 && (
                  <div className="muted" style={{ fontSize: '.82rem', marginTop: '.25rem' }}>
                    {itemMeta.join(' · ')}
                  </div>
                )}
                <div className="muted" style={{ fontSize: '.8rem', marginTop: '.25rem', display: 'flex', alignItems: 'center', gap: '.35rem' }}>
                  <span>Video timestamp:</span>
                  <InlineEditable
                    value={item.video_timestamp || ''}
                    title={`Click to edit video timestamp for ${item.title}`}
                    placeholder="e.g. 12:30"
                    onSave={async (next) => onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
                      method: 'PATCH', body: JSON.stringify({ video_timestamp: next }),
                    }))}
                  />
                </div>
                {!item.section && (
                  <InlineEditable
                    as="div"
                    value=""
                    listId="agenda-sections-datalist"
                    placeholder="+ Add section"
                    title={`Add section for ${item.title}`}
                    className="muted"
                    style={{ fontSize: '.8rem', marginTop: '.25rem' }}
                    onSave={async (next) => onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
                      method: 'PATCH', body: JSON.stringify({ section: next }),
                    }))}
                  />
                )}
              </>
            )}
          </div>
        </div>

        {!collapsed && (
          <div className="actions">
            <select
              className="btn sm"
              style={{ width: 'auto' }}
              aria-label={`Revision status: ${item.title}`}
              title="Saves when changed"
              value={item.revision_status || ''}
              onChange={async (e) => onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
                method: 'PATCH', body: JSON.stringify({ revision_status: e.target.value }),
              }))}
            >
              <option value="">Ready / Normal</option>
              <option value="revised">Revised</option>
              <option value="addendum">Addendum</option>
            </select>

            <TransferSelect
              otherAgendas={otherAgendas}
              className="item-move-select"
              placeholder="Move/Copy…"
              ariaLabel={`Move or copy item to another agenda: ${item.title}`}
              subjectLabel={`"${item.title}"`}
              onNavigate={onNavigate}
              onTransfer={async (targetId, copy) => {
                onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}/move`, {
                  method: 'POST',
                  body: JSON.stringify({ target_agenda_id: targetId, copy }),
                }));
              }}
            />

            {backlogOn && (
              <>
            <button
              type="button"
              className="btn sm"
              aria-label={`Create Todo: ${item.title}`}
              onClick={() => onOpenTodoModal({ agendaId: agenda.id, itemId: item.id, title: item.title, body: agenda.body })}
            >
              Create Todo
            </button>

            <button
              type="button"
              className="btn sm"
              aria-label={`To Backlog: ${item.title}`}
              data-focus-key={`item-backlog-${item.id}`}
              data-focus-group="item-backlog"
              onClick={async (e) => {
                const restore = holdFocus(e.currentTarget);
                if (!(await confirmAction(`Move "${item.title}" out of this agenda and into Todos & Backlog?`))) return;
                onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}/move-to-backlog`, { method: 'POST' }));
                showToast(`Moved "${item.title}" to Todos & Backlog`, 'ok');
                restore();
              }}
            >
              To Backlog
            </button>
              </>
            )}

            <button
              type="button"
              className="btn sm danger"
              aria-label={`Remove Item: ${item.title}`}
              data-focus-key={`item-remove-${item.id}`}
              data-focus-group="item-remove"
              onClick={async (e) => {
                const restore = holdFocus(e.currentTarget);
                if (!(await confirmAction(`Remove item "${item.title}" and its documents?`))) return;
                onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, { method: 'DELETE' }));
                announce(`Removed item ${item.title}`);
                restore();
              }}
            >
              Remove Item
            </button>
          </div>
        )}
      </div>

      {!collapsed && (
        <>
          <ul className="doc-list">
            {docs.map(d => {
              const liId = `doc-li-${d.id}`;
              return (
                <li
                  key={d.id}
                  id={liId}
                  className={docOverId?.id === d.id ? (docOverId.pos === 'top' ? 'drag-over-top' : 'drag-over-bottom') : ''}
                  onDragStart={(e) => {
                    e.stopPropagation();
                    dragDocRef.current = { itemId: item.id, docId: d.id };
                    e.dataTransfer.effectAllowed = 'move';
                    e.dataTransfer.setData('text/plain', `doc:${d.id}`);
                    document.getElementById(liId)?.classList.add('dragging');
                  }}
                  onDragEnd={() => {
                    const el = document.getElementById(liId);
                    if (el) { el.draggable = false; el.classList.remove('dragging'); }
                    dragDocRef.current = null;
                    setDocOverId(null);
                  }}
                  onDragOver={(e) => {
                    if (!dragDocRef.current || dragDocRef.current.docId === d.id) return;
                    e.preventDefault();
                    e.stopPropagation();
                    const rect = e.currentTarget.getBoundingClientRect();
                    setDocOverId({ id: d.id, pos: e.clientY - rect.top < rect.height / 2 ? 'top' : 'bottom' });
                  }}
                  onDragLeave={() => {
                    if (docOverId?.id === d.id) setDocOverId(null);
                  }}
                  onDrop={async (e) => {
                    if (!dragDocRef.current || dragDocRef.current.docId === d.id) return;
                    e.preventDefault();
                    e.stopPropagation();
                    const { itemId: srcItemId, docId } = dragDocRef.current;
                    const before = docOverId?.pos === 'top';
                    setDocOverId(null);
                    dragDocRef.current = null;
                    const targetIdx = docs.findIndex(x => x.id === d.id);
                    if (srcItemId === item.id) {
                      const fromIdx = docs.findIndex(x => x.id === docId);
                      let newPos = before ? targetIdx + 1 : targetIdx + 2;
                      if (fromIdx < targetIdx) newPos -= 1;
                      onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}/documents/${docId}`, {
                        method: 'PATCH', body: JSON.stringify({ position: newPos }),
                      }));
                    } else {
                      const newPos = before ? targetIdx + 1 : targetIdx + 2;
                      onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${srcItemId}/documents/${docId}`, {
                        method: 'PATCH', body: JSON.stringify({ target_item_id: item.id, position: newPos }),
                      }));
                    }
                  }}
                >
                  <div>
                    <span
                      className="drag-handle"
                      aria-hidden="true"
                      title="Drag to reorder document"
                      style={{ fontSize: '.95rem', marginRight: '.3rem' }}
                      onMouseDown={() => { const el = document.getElementById(liId); if (el) el.draggable = true; }}
                      onMouseUp={() => { const el = document.getElementById(liId); if (el) el.draggable = false; }}
                      onMouseLeave={() => {
                        const el = document.getElementById(liId);
                        if (el && (!dragDocRef.current || dragDocRef.current.docId !== d.id)) el.draggable = false;
                      }}
                    >
                      &#8942;&#8942;
                    </span>
                    <span className={`badge ${String(d.doc_type || '').toLowerCase()}`}>{d.doc_type}</span>{' '}
                    <InlineEditable
                      value={d.title}
                      required
                      title={`Click to edit document title ${d.title}`}
                      style={{ fontWeight: 600 }}
                      onSave={async (next) => onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}/documents/${d.id}`, {
                        method: 'PATCH', body: JSON.stringify({ title: next }),
                      }))}
                    />{' '}
                    <span className="muted">({d.filename}, {formatSize(d.size_bytes)})</span>
                  </div>
                  <div className="actions">
                    <BusyButton
                      type="button"
                      className="btn sm"
                      aria-label={`Move document "${d.title}" up`}
                      data-focus-key={`doc-up-${d.id}`}
                      unavailable={docs.findIndex(x => x.id === d.id) <= 0}
                      onClick={async (e) => {
                        const restore = holdFocus(e.currentTarget);
                        const idx = docs.findIndex(x => x.id === d.id);
                        onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}/documents/${d.id}`, {
                          method: 'PATCH', body: JSON.stringify({ position: idx }),
                        }));
                        announce(`Document ${d.title} moved to position ${idx} of ${docs.length}`);
                        restore();
                      }}
                    >
                      &uarr;
                    </BusyButton>
                    <BusyButton
                      type="button"
                      className="btn sm"
                      aria-label={`Move document "${d.title}" down`}
                      data-focus-key={`doc-down-${d.id}`}
                      unavailable={docs.findIndex(x => x.id === d.id) >= docs.length - 1}
                      onClick={async (e) => {
                        const restore = holdFocus(e.currentTarget);
                        const idx = docs.findIndex(x => x.id === d.id);
                        onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}/documents/${d.id}`, {
                          method: 'PATCH', body: JSON.stringify({ position: idx + 2 }),
                        }));
                        announce(`Document ${d.title} moved to position ${idx + 2} of ${docs.length}`);
                        restore();
                      }}
                    >
                      &darr;
                    </BusyButton>
                    {(agenda.items || []).length > 1 && (
                      <select
                        className="btn sm"
                        style={{ width: 'auto', maxWidth: 'min(165px, 100%)' }}
                        aria-label={`Move document "${d.title}" to another agenda item`}
                        defaultValue=""
                        onChange={async (e) => {
                          const targetItemId = Number(e.target.value);
                          if (!targetItemId) return;
                          const targetItem = (agenda.items || []).find((x) => x.id === targetItemId);
                          const nextPos = (targetItem?.documents?.length || 0) + 1;
                          const select = e.target;
                          const restore = holdFocus(select);
                          if (!(await confirmAction({
                            message: `Move document "${d.title}" to item ${targetItem?.position}. ${targetItem?.title}?`,
                            confirmLabel: 'Move Document',
                          }))) { select.value = ''; return; }
                          onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}/documents/${d.id}`, {
                            method: 'PATCH',
                            body: JSON.stringify({ target_item_id: targetItemId, position: nextPos }),
                          }));
                          select.value = '';
                          announce(`Moved document ${d.title} to ${targetItem?.title}`);
                          restore();
                        }}
                      >
                        <option value="">Move to item…</option>
                        {(agenda.items || []).filter((x) => x.id !== item.id).map((other) => (
                          <option key={other.id} value={other.id}>
                            {other.position}. {other.title}
                          </option>
                        ))}
                      </select>
                    )}
                    <a className="btn sm" aria-label={`View PDF: ${d.title} (opens in new tab)`} href={`/api/agendas/${agenda.id}/documents/${d.id}/pdf`} target="_blank" rel="noreferrer">View PDF<span className="sr-only"> (opens in new tab)</span></a>
                    <PdfComplianceButton url={`/api/agendas/${agenda.id}/documents/${d.id}/compliance`} title={d.title || d.filename} label="Check PDF" />
                    {d.doc_type !== 'PDF' && (
                      <a className="btn sm" aria-label={`Original: ${d.title} (opens in new tab)`} href={`/api/agendas/${agenda.id}/documents/${d.id}/download`} target="_blank" rel="noreferrer">Original<span className="sr-only"> (opens in new tab)</span></a>
                    )}
                    <button
                      type="button"
                      className="btn sm danger"
                      aria-label={`Remove document ${d.title}`}
                      data-focus-group={`doc-remove-${item.id}`}
                      onClick={async (e) => {
                        const restore = holdFocus(e.currentTarget);
                        if (!(await confirmAction(`Remove document "${d.title}"?`))) return;
                        onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}/documents/${d.id}`, { method: 'DELETE' }));
                        announce(`Removed document ${d.title}`);
                        restore();
                      }}
                    >
                      Remove
                    </button>
                  </div>
                  {IMAGE_DOC_RE.test(d.filename || '') && (
                    <ImageDescription
                      doc={d}
                      url={`/api/agendas/${agenda.id}/items/${item.id}/documents/${d.id}`}
                      onSaved={onAgendaUpdated}
                    />
                  )}
                </li>
              );
            })}
          </ul>

          <form
            className="row"
            style={{ marginTop: '.5rem' }}
            onSubmit={async (e) => {
              e.preventDefault();
              const f = fileInputRef.current?.files?.[0];
              if (!f) return;
              await handleUploadFiles([f], docTitle.trim(), pickedImage ? docAlt.trim() : '');
            }}
          >
            <div className="field" style={{ flex: 1, minWidth: '180px' }}>
              <label className="labelled-field">
                <span>Document title (optional)</span>
                <input aria-label={`Document title (optional) for ${item.title}`} placeholder="Document title (optional — defaults to filename)" value={docTitle} onChange={(e) => setDocTitle(e.target.value)} />
              </label>
            </div>
            <div className="field">
              <label htmlFor={`item-file-${item.id}`} style={{ fontSize: '.82rem' }}>Attachment file (required)</label>
              <input id={`item-file-${item.id}`} ref={fileInputRef} type="file" aria-label={`Attachment file (required) for ${item.title}`} required onChange={(e) => setPickedImage(IMAGE_DOC_RE.test(e.target.files?.[0]?.name || ''))} />
            </div>
            {pickedImage && (
              <div className="field" style={{ flexBasis: '100%' }}>
                <label htmlFor={`item-alt-${item.id}`}>Image description</label>
                <input id={`item-alt-${item.id}`} value={docAlt} maxLength={2000} placeholder="What the picture shows; needed before publishing" onChange={(e) => setDocAlt(e.target.value)} />
              </div>
            )}
            <BusyButton type="submit" className="btn sm" aria-label={`${uploading ? 'Uploading…' : 'Upload Document'}: ${item.title}`} busy={uploading}>
              {uploading ? 'Uploading…' : 'Upload Document'}
            </BusyButton>
          </form>

          <div className="drop-zone">
            Drag &amp; drop PDF, Word, Excel, PowerPoint, image, or text files onto this item to attach
          </div>
          {docErr && <div className="error-msg" role="alert" style={{ marginTop: '.4rem' }}>{docErr}</div>}

          <details style={{ marginTop: '.55rem' }}>
            <summary style={{ cursor: 'pointer', fontSize: '.85rem', color: 'var(--cd-steel-light)' }}>
              Or add inline text / notes as a PDF document
              <span className="sr-only">: {item.title}</span>
            </summary>
            <InlineTextDocForm agendaId={agenda.id} itemId={item.id} onUploaded={onAgendaUpdated} />
          </details>

          <details style={{ marginTop: '.4rem' }}>
            <summary style={{ cursor: 'pointer', fontSize: '.85rem', color: 'var(--cd-navy-light)', fontWeight: 600 }}>
              Draft Resolution / Ordinance from Template (PDF)
              <span className="sr-only">: {item.title}</span>
            </summary>
            <InlineTemplateDocForm agenda={agenda} item={item} onGenerated={onAgendaUpdated} />
          </details>

          <details style={{ marginTop: '.4rem' }}>
            <summary style={{ cursor: 'pointer', fontSize: '.85rem', color: 'var(--cd-green-800)', fontWeight: 600 }}>
              Adopt Ordinance &amp; Tag in City Code
              <span className="sr-only">: {item.title}</span>
            </summary>
            <AdoptToCodeForm agenda={agenda} item={item} onCodified={onAgendaUpdated} />
          </details>

          <details style={{ marginTop: '.4rem' }}>
            <summary style={{ cursor: 'pointer', fontSize: '.85rem', color: 'var(--cd-blue-800)', fontWeight: 600 }}>
              Archive to Public Records &amp; Contracts
              <span className="sr-only">: {item.title}</span>
            </summary>
            <ArchiveToRecordsForm agenda={agenda} item={item} onArchived={onAgendaUpdated} />
          </details>
        </>
      )}
    </div>
  );
}


export default function AgendaItemsTab({
  agenda,
  agendasList,
  configuredBodies,
  configuredSections,
  onAgendaUpdated,
  onNavigate,
  onOpenImportDialog,
  onRefreshAgenda,
}) {
  const [title, setTitle] = useState('');
  const [desc, setDesc] = useState('');
  const [section, setSection] = useState('');
  const [presenter, setPresenter] = useState('');
  const [motion, setMotion] = useState('');
  const [fiscal, setFiscal] = useState('');
  const [revision, setRevision] = useState('');
  const [formErr, setFormErr] = useState(null);
  const [adding, setAdding] = useState(false);

  const [collapsedItems, setCollapsedItems] = useState(() => new Set());
  const [collapsedSections, setCollapsedSections] = useState(() => new Set());
  const [todoModalCtx, setTodoModalCtx] = useState(null);
  const [secOverIdx, setSecOverIdx] = useState(null); // { idx, pos }
  const [secHeaderDropIdx, setSecHeaderDropIdx] = useState(null);

  const dragItemRef = useRef(null);
  const dragDocRef = useRef(null);
  const dragSectionRef = useRef(null);

  const otherAgendas = useMemo(
    () => (agendasList || []).filter(a => a.id !== agenda.id && !isAgendaFinalized(a)),
    [agendasList, agenda.id],
  );

  const groups = useMemo(() => {
    const res = [];
    for (const item of agenda.items || []) {
      const secName = (item.section || '').trim();
      if (secName && res.length && res[res.length - 1].section === secName) {
        res[res.length - 1].items.push(item);
      } else {
        res.push({ section: secName, items: [item] });
      }
    }
    return res;
  }, [agenda.items]);

  const handleAddItem = async (e) => {
    e.preventDefault();
    if (adding) return;
    setFormErr(null);
    setAdding(true);
    try {
      const updated = await api(`/api/agendas/${agenda.id}/items`, {
        method: 'POST',
        body: JSON.stringify({
          title: title.trim(),
          description: desc.trim(),
          section: section.trim(),
          presenter: presenter.trim(),
          recommended_motion: motion.trim(),
          fiscal_impact: fiscal.trim(),
          revision_status: revision,
        }),
      });
      setTitle(''); setDesc(''); setSection(''); setPresenter(''); setMotion(''); setFiscal(''); setRevision('');
      onAgendaUpdated(updated);
    } catch (err) {
      setFormErr(err);
    } finally {
      setAdding(false);
    }
  };

  return (
    <div id="agenda-edit-pane">
      <datalist id="agenda-sections-datalist">
        {(configuredSections || []).map(s => <option key={s} value={s} />)}
      </datalist>

      <div className="card">
        <div className="between" style={{ marginBottom: '.6rem' }}>
          <h2 style={{ margin: 0 }}>Add Agenda Item</h2>
          <button type="button" className="btn sm" onClick={onOpenImportDialog}>
            Import from Another Agenda…
          </button>
        </div>
        <form onSubmit={handleAddItem}>
          <div className="row">
            <div className="field" style={{ flex: 1, minWidth: '150px' }}>
              <label htmlFor="item-section">Section</label>
              <input id="item-section" list="agenda-sections-datalist" placeholder="e.g. Consent" value={section} onChange={(e) => setSection(e.target.value)} />
            </div>
            <div className="field" style={{ flex: 2, minWidth: '200px' }}>
              <label htmlFor="item-title">Item Title (required)</label>
              <input id="item-title" required placeholder="e.g. Approval of Minutes" value={title} onChange={(e) => setTitle(e.target.value)} />
            </div>
            <div className="field" style={{ flex: 2, minWidth: '220px' }}>
              <label htmlFor="item-desc">Summary / Notes (optional)</label>
              <input id="item-desc" placeholder="Brief summary or notes" value={desc} onChange={(e) => setDesc(e.target.value)} />
            </div>
            <BusyButton type="submit" className="btn primary" busy={adding}>Add Item</BusyButton>
          </div>
          <div className="row" style={{ marginTop: '.55rem' }}>
            <div className="field" style={{ flex: 1, minWidth: '160px' }}>
              <label htmlFor="item-presenter">Presenter (optional)</label>
              <input id="item-presenter" placeholder="e.g. City Engineer" value={presenter} onChange={(e) => setPresenter(e.target.value)} />
            </div>
            <div className="field" style={{ flex: 2, minWidth: '220px' }}>
              <label htmlFor="item-motion">Recommended Motion (optional)</label>
              <input id="item-motion" placeholder="e.g. Move to approve Resolution 2026-14" value={motion} onChange={(e) => setMotion(e.target.value)} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: '140px' }}>
              <label htmlFor="item-fiscal">Fiscal Impact (optional)</label>
              <input id="item-fiscal" placeholder="e.g. $25,000 General Fund" value={fiscal} onChange={(e) => setFiscal(e.target.value)} />
            </div>
            <div className="field" style={{ minWidth: '150px' }}>
              <label htmlFor="item-revision">Revision Status</label>
              <select id="item-revision" value={revision} onChange={(e) => setRevision(e.target.value)}>
                <option value="">Ready / Normal</option>
                <option value="revised">Revised</option>
                <option value="addendum">Addendum</option>
              </select>
            </div>
          </div>
          <FormError error={formErr} fields={{ title: 'item-title', description: 'item-desc', section: 'item-section', presenter: 'item-presenter', recommended_motion: 'item-motion', fiscal_impact: 'item-fiscal', revision_status: 'item-revision' }} />
        </form>
      </div>

      <div className="between" style={{ marginBottom: '.6rem' }}>
        <span className="muted" style={{ fontSize: '.85rem' }}>
          Collapse sections or items to focus while organizing. Revision status saves as soon as you choose it.
        </span>
        <div className="actions">
          <button
            type="button"
            className="btn sm"
            onClick={() => {
              const nextItems = new Set(collapsedItems);
              const nextSecs = new Set(collapsedSections);
              for (const it of agenda.items || []) {
                nextItems.add(it.id);
                const s = (it.section || '').trim();
                if (s) nextSecs.add(`${agenda.id}:${s}`);
              }
              setCollapsedItems(nextItems);
              setCollapsedSections(nextSecs);
            }}
          >
            Collapse All
          </button>
          <button
            type="button"
            className="btn sm"
            onClick={() => {
              const nextItems = new Set(collapsedItems);
              const nextSecs = new Set(collapsedSections);
              for (const it of agenda.items || []) {
                nextItems.delete(it.id);
                const s = (it.section || '').trim();
                if (s) nextSecs.delete(`${agenda.id}:${s}`);
              }
              setCollapsedItems(nextItems);
              setCollapsedSections(nextSecs);
            }}
          >
            Expand All
          </button>
        </div>
      </div>

      {!agenda.items?.length ? (
        <div className="card muted">No agenda items yet. Add the first item above.</div>
      ) : groups.map((group, gIdx) => {
        const secKey = group.section ? `${agenda.id}:${group.section}` : '';
        const isSecCollapsed = !!(secKey && collapsedSections.has(secKey));
        const grpId = `sec-group-${gIdx}`;
        return (
          <div
            key={`${group.section || '__ungrouped__'}-${gIdx}`}
            id={grpId}
            className={`section-group${secOverIdx?.idx === gIdx ? (secOverIdx.pos === 'top' ? ' drag-over-top' : ' drag-over-bottom') : ''}`}
            onDragStart={(e) => {
              if (dragItemRef.current !== null || dragDocRef.current !== null) return;
              dragSectionRef.current = gIdx;
              e.dataTransfer.effectAllowed = 'move';
              e.dataTransfer.setData('text/plain', `section:${gIdx}`);
              document.getElementById(grpId)?.classList.add('dragging');
            }}
            onDragEnd={() => {
              const el = document.getElementById(grpId);
              if (el) { el.draggable = false; el.classList.remove('dragging'); }
              dragSectionRef.current = null;
              setSecOverIdx(null);
            }}
            onDragOver={(e) => {
              if (dragSectionRef.current === null || dragSectionRef.current === gIdx) return;
              e.preventDefault();
              e.dataTransfer.dropEffect = 'move';
              const rect = e.currentTarget.getBoundingClientRect();
              setSecOverIdx({ idx: gIdx, pos: e.clientY - rect.top < rect.height / 2 ? 'top' : 'bottom' });
            }}
            onDragLeave={(e) => {
              if (!e.currentTarget.contains(e.relatedTarget) && secOverIdx?.idx === gIdx) setSecOverIdx(null);
            }}
            onDrop={async (e) => {
              if (dragSectionRef.current === null || dragSectionRef.current === gIdx) return;
              e.preventDefault();
              e.stopPropagation();
              const fromIdx = dragSectionRef.current;
              const before = secOverIdx?.pos === 'top';
              dragSectionRef.current = null;
              setSecOverIdx(null);
              const reordered = [...groups];
              const [moved] = reordered.splice(fromIdx, 1);
              let insertAt = before ? gIdx : gIdx + 1;
              if (fromIdx < gIdx) insertAt -= 1;
              reordered.splice(insertAt, 0, moved);
              const orderedIds = reordered.flatMap(g => g.items.map(it => it.id));
              onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/reorder`, {
                method: 'POST', body: JSON.stringify({ item_ids: orderedIds }),
              }));
            }}
          >
            {group.section && (
              <div
                className="between"
                style={{
                  margin: '1.1rem 0 .5rem',
                  padding: '.35rem .5rem',
                  background: secHeaderDropIdx === gIdx ? 'var(--cd-blue-100)' : 'var(--cd-indigo-50)',
                  borderLeft: '4px solid var(--cd-blue-700)',
                  borderRadius: '4px',
                }}
                onDragOver={(e) => {
                  if (dragItemRef.current === null) return;
                  e.preventDefault();
                  e.dataTransfer.dropEffect = 'move';
                  setSecHeaderDropIdx(gIdx);
                }}
                onDragLeave={() => { if (secHeaderDropIdx === gIdx) setSecHeaderDropIdx(null); }}
                onDrop={async (e) => {
                  if (dragItemRef.current === null) return;
                  e.preventDefault();
                  e.stopPropagation();
                  setSecHeaderDropIdx(null);
                  const draggedId = dragItemRef.current;
                  const fromIdx = agenda.items.findIndex(x => x.id === draggedId);
                  const firstId = group.items[0].id;
                  const targetIdx = agenda.items.findIndex(x => x.id === firstId);
                  let newPos = targetIdx + 1;
                  if (fromIdx < targetIdx) newPos -= 1;
                  dragItemRef.current = null;
                  onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${draggedId}`, {
                    method: 'PATCH',
                    body: JSON.stringify({ position: newPos, section: group.section }),
                  }));
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '.45rem' }}>
                  <span
                    className="drag-handle"
                    aria-hidden="true"
                    title="Drag to reorder section"
                    onMouseDown={() => { const el = document.getElementById(grpId); if (el) el.draggable = true; }}
                    onMouseUp={() => { const el = document.getElementById(grpId); if (el) el.draggable = false; }}
                    onMouseLeave={() => {
                      const el = document.getElementById(grpId);
                      if (el && dragSectionRef.current !== gIdx) el.draggable = false;
                    }}
                  >
                    &#8942;&#8942;
                  </span>
                  <BusyButton
                    type="button"
                    className="btn sm"
                    style={{ minWidth: 24, minHeight: 24, padding: '.2rem .45rem', lineHeight: 1.1 }}
                    title="Move section up"
                    aria-label={`Move section "${group.section}" up`}
                    data-focus-key={`section-up-${group.section}`}
                    unavailable={gIdx <= 0}
                    onClick={async (e) => {
                      const restore = holdFocus(e.currentTarget);
                      const reordered = [...groups];
                      const [moved] = reordered.splice(gIdx, 1);
                      reordered.splice(gIdx - 1, 0, moved);
                      const orderedIds = reordered.flatMap(g => g.items.map(it => it.id));
                      onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/reorder`, {
                        method: 'POST', body: JSON.stringify({ item_ids: orderedIds }),
                      }));
                      announce(`Section ${group.section} moved to position ${gIdx + 1 - 1} of ${groups.length}`);
                      restore();
                    }}
                  >
                    &uarr;
                  </BusyButton>
                  <BusyButton
                    type="button"
                    className="btn sm"
                    style={{ minWidth: 24, minHeight: 24, padding: '.2rem .45rem', lineHeight: 1.1 }}
                    title="Move section down"
                    aria-label={`Move section "${group.section}" down`}
                    data-focus-key={`section-down-${group.section}`}
                    unavailable={gIdx >= groups.length - 1}
                    onClick={async (e) => {
                      const restore = holdFocus(e.currentTarget);
                      const reordered = [...groups];
                      const [moved] = reordered.splice(gIdx, 1);
                      reordered.splice(gIdx + 1, 0, moved);
                      const orderedIds = reordered.flatMap(g => g.items.map(it => it.id));
                      onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/reorder`, {
                        method: 'POST', body: JSON.stringify({ item_ids: orderedIds }),
                      }));
                      announce(`Section ${group.section} moved to position ${gIdx + 1 + 1} of ${groups.length}`);
                      restore();
                    }}
                  >
                    &darr;
                  </BusyButton>
                  <button
                    type="button"
                    className="btn sm"
                    style={{ minWidth: 24, minHeight: 24, padding: '.2rem .45rem', lineHeight: 1.1 }}
                    title={isSecCollapsed ? 'Expand section' : 'Collapse section'}
                    aria-label={isSecCollapsed ? `Expand section "${group.section}"` : `Collapse section "${group.section}"`}
                    aria-expanded={!isSecCollapsed}
                    onClick={() => {
                      setCollapsedSections(prev => {
                        const next = new Set(prev);
                        if (next.has(secKey)) next.delete(secKey);
                        else next.add(secKey);
                        return next;
                      });
                    }}
                  >
                    <span aria-hidden="true">{isSecCollapsed ? '▸' : '▾'}</span>
                  </button>
                  <span style={{ fontWeight: 700, fontSize: '.92rem', textTransform: 'uppercase', letterSpacing: '.04em', color: 'var(--cd-blue-900)' }}>
                    {group.section}
                  </span>
                  <span className="muted" style={{ fontSize: '.82rem' }}>
                    ({group.items.length} {group.items.length === 1 ? 'item' : 'items'})
                  </span>
                </div>

                <TransferSelect
                  otherAgendas={otherAgendas}
                  className="section-move-select"
                  placeholder="Move/Copy Section…"
                  ariaLabel={`Move or copy section to another agenda: ${group.section}`}
                  subjectLabel={`section "${group.section}" (${groups.reduce((n, g) => (g.section === group.section ? n + g.items.length : n), 0)} item(s))`}
                  onNavigate={onNavigate}
                  onTransfer={async (targetId, copy) => {
                    onAgendaUpdated(await api(`/api/agendas/${agenda.id}/sections/move`, {
                      method: 'POST',
                      body: JSON.stringify({ section: group.section, target_agenda_id: targetId, copy }),
                    }));
                  }}
                />
              </div>
            )}

            {!isSecCollapsed && group.items.map(item => (
              <ItemCard
                key={item.id}
                agenda={agenda}
                item={item}
                otherAgendas={otherAgendas}
                collapsed={collapsedItems.has(item.id)}
                onToggleCollapse={() => {
                  setCollapsedItems(prev => {
                    const next = new Set(prev);
                    if (next.has(item.id)) next.delete(item.id);
                    else next.add(item.id);
                    return next;
                  });
                }}
                onAgendaUpdated={onAgendaUpdated}
                onNavigate={onNavigate}
                onOpenTodoModal={setTodoModalCtx}
                dragItemRef={dragItemRef}
                dragDocRef={dragDocRef}
                dragSectionRef={dragSectionRef}
              />
            ))}
          </div>
        );
      })}

      <CreateTodoModal
        context={todoModalCtx}
        bodies={configuredBodies}
        onClose={() => setTodoModalCtx(null)}
        onCreated={onRefreshAgenda}
      />
    </div>
  );
}
