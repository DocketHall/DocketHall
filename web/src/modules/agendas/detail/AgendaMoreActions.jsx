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

import React, { useEffect, useRef, useState } from 'react';
import { api } from '../../../core/api.js';
import PdfComplianceButton from '../../../core/PdfComplianceButton.jsx';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';

/** Whether something is in a dialog that a menu entry opened. Closing the menu would close that dialog too. */
const inDialog = (node) => Boolean(node instanceof Element && node.closest('[role="dialog"]'));

export default function AgendaMoreActions({
  me = null, agenda, activeTab, loadAll, setSaveMsg, runOnce, askConfirm, onNavigate, handleStandalonePdfUpload,
}) {
  const moreBtnRef = useRef(null);
  const [moreOpen, setMoreOpen] = useState(false);
  const moreMenuRef = useRef(null);

  useEffect(() => {
    if (!moreOpen) return undefined;
    const onDocClick = (e) => {
      if (moreMenuRef.current && !moreMenuRef.current.contains(e.target) && !inDialog(e.target)) {
        setMoreOpen(false);
      }
    };
    const onKey = (e) => {
      if (e.key === 'Escape' && !inDialog(e.target)) {
        if (moreMenuRef.current?.contains(document.activeElement)) moreBtnRef.current?.focus();
        setMoreOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKey);
    };
  }, [moreOpen]);

  const closeMore = () => {
    moreBtnRef.current?.focus();
    setMoreOpen(false);
  };

  return (
    <div
      ref={moreMenuRef}
      className="u-position-relative"
      onBlur={(e) => { if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget) && !inDialog(e.relatedTarget)) setMoreOpen(false); }}
    >
      <button
        ref={moreBtnRef}
        type="button"
        className="btn"
        aria-expanded={moreOpen}
        aria-controls="agenda-more-actions-menu"
        onClick={() => setMoreOpen(v => !v)}
      >
        More Actions <span aria-hidden="true">▾</span>
      </button>
      {moreOpen && (
        <div
          id="agenda-more-actions-menu"
          role="region"
          aria-label="More agenda actions"
          className="u-position-absolute u-right-0 u-top-calc-100pct-4px u-minw-230px u-bg-white u-border-1px-solid-slate-300 u-radius-8px u-box-shadow-0-10px-25px-shade u-p-35 u-z-index-40 u-display-grid u-gap-20"
        >
          <div className="u-fs-70 u-fw-700 u-text-transform-uppercase u-tracking-p05em u-text-slate-600 u-p-p25rem-p45rem-p1rem">
            PDFs &amp; Accessibility
          </div>
          <a className="btn sm u-justify-flex-start u-text-align-left" href={`/api/agendas/${agenda.id}/packet.pdf?summary=1`} target="_blank" rel="noreferrer" onClick={closeMore}>View Summary PDF<span className="sr-only"> (opens in new tab)</span></a>
          <a className="btn sm u-justify-flex-start u-text-align-left" href={`/api/agendas/${agenda.id}/packet.pdf?download=1`} target="_blank" rel="noreferrer" onClick={closeMore}>Download Packet PDF<span className="sr-only"> (opens in new tab)</span></a>
          {activeTab !== 'minutes' && (
            <a className="btn sm u-justify-flex-start u-text-align-left" href={`/api/agendas/${agenda.id}/minutes.pdf`} target="_blank" rel="noreferrer" onClick={closeMore}>View Minutes PDF<span className="sr-only"> (opens in new tab)</span></a>
          )}
          <a className="btn sm u-justify-flex-start u-text-align-left" href={`/api/agendas/${agenda.id}/minutes.pdf?download=1`} target="_blank" rel="noreferrer" onClick={closeMore}>Download Minutes PDF<span className="sr-only"> (opens in new tab)</span></a>
          <PdfComplianceButton me={me} url={`/api/agendas/${agenda.id}/packet.pdf/compliance`} title="Packet PDF" label="Check Packet Accessibility" className="btn sm u-justify-flex-start u-text-align-left" />
          <PdfComplianceButton me={me} url={`/api/agendas/${agenda.id}/packet.pdf/compliance?summary=1`} title="Summary PDF" label="Check Summary Accessibility" className="btn sm u-justify-flex-start u-text-align-left" />
          <PdfComplianceButton me={me} url={`/api/agendas/${agenda.id}/minutes.pdf/compliance`} title="Minutes PDF" label="Check Minutes Accessibility" className="btn sm u-justify-flex-start u-text-align-left" />
          <label className="btn sm u-cursor-pointer u-m-0 u-justify-flex-start u-text-align-left">
            {agenda.has_uploaded_packet ? 'Replace Uploaded Agenda PDF' : 'Upload Existing Agenda PDF'}
            <input
              type="file"
              accept=".pdf,application/pdf"
              className="sr-only"
              onChange={async (e) => {
                const file = e.target.files?.[0];
                e.target.value = '';
                closeMore();
                await handleStandalonePdfUpload('packet', file);
              }}
            />
          </label>
          {agenda.has_uploaded_packet && (
            <button
              type="button"
              className="btn sm danger u-justify-flex-start u-text-align-left"
              onClick={async () => {
                closeMore();
                if (!(await confirmAction('Remove the uploaded agenda PDF and revert to assembled packet generation?'))) return;
                await api(`/api/agendas/${agenda.id}/packet-pdf`, { method: 'DELETE' });
                setSaveMsg({ text: 'Reverted to assembled agenda packet.', isError: false });
                await loadAll();
              }}
            >
              Revert to Assembled Agenda ({agenda.uploaded_packet_name || 'PDF'})
            </button>
          )}
          <label className="btn sm u-cursor-pointer u-m-0 u-justify-flex-start u-text-align-left">
            {agenda.has_uploaded_minutes ? 'Replace Uploaded Minutes PDF' : 'Upload Existing Minutes PDF'}
            <input
              type="file"
              accept=".pdf,application/pdf"
              className="sr-only"
              onChange={async (e) => {
                const file = e.target.files?.[0];
                e.target.value = '';
                closeMore();
                await handleStandalonePdfUpload('minutes', file);
              }}
            />
          </label>
          {agenda.has_uploaded_minutes && (
            <button
              type="button"
              className="btn sm danger u-justify-flex-start u-text-align-left"
              onClick={async () => {
                closeMore();
                if (!(await confirmAction('Remove the uploaded minutes PDF and revert to generated minutes?'))) return;
                await api(`/api/agendas/${agenda.id}/minutes-pdf`, { method: 'DELETE' });
                setSaveMsg({ text: 'Reverted to generated minutes PDF.', isError: false });
                await loadAll();
              }}
            >
              Revert to Generated Minutes ({agenda.uploaded_minutes_name || 'PDF'})
            </button>
          )}
          <div className="u-border-top-1px-solid-slate-200 u-m-p2rem-0" />
          <div className="u-fs-70 u-fw-700 u-text-transform-uppercase u-tracking-p05em u-text-slate-600 u-p-p15rem-p45rem-p1rem">
            Reuse &amp; Templates
          </div>
          <button
            type="button"
            className="btn sm u-justify-flex-start u-text-align-left"
            onClick={() => runOnce(async () => {
              closeMore();
              const cloned = await api(`/api/agendas/${agenda.id}/clone`, { method: 'POST' });
              onNavigate(`#agendas/${cloned.id}`);
            })}
          >
            Clone Agenda
          </button>
          <button
            type="button"
            className="btn sm u-justify-flex-start u-text-align-left"
            onClick={async () => {
              closeMore();
              const name = await askConfirm({
                title: 'Save as Template',
                promptLabel: 'Template name',
                promptDefault: `${agenda.body || 'Meeting'} Template`,
                confirmLabel: 'Save Template',
              });
              if (!name || !name.trim()) return;
              await api(`/api/agendas/${agenda.id}/save-template`, {
                method: 'POST', body: JSON.stringify({ name: name.trim() }),
              });
              setSaveMsg({ text: 'Template saved.', isError: false });
            }}
          >
            Save as Template
          </button>
        </div>
      )}
    </div>
  );
}
