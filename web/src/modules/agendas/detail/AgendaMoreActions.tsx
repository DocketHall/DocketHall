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
import { useRentalWarning } from '../rentalWarning.js';
import type { Dispatch, SetStateAction } from 'react';
import type { UserPayload } from '../../../core/types.js';
import type { Agenda, FormMessage } from '../types.js';
import { UPLOAD_TYPES } from '../../../core/uploadTypes.js';

/** Whether something is in a dialog that a menu entry opened. Closing the menu would close that dialog too. */
const inDialog = (node: EventTarget | null) => Boolean(node instanceof Element && node.closest('[role="dialog"]'));

interface AgendaMoreActionsProps {
  me?: UserPayload | null;
  agenda: Agenda;
  activeTab: string;
  loadAll: () => Promise<void>;
  setSaveMsg: Dispatch<SetStateAction<FormMessage>>;
  runOnce: (action: () => Promise<void>) => Promise<void>;
  askConfirm: (options: { title: string; promptLabel: string; promptRequired?: boolean; promptDefault: string; confirmLabel: string }) => Promise<unknown>;
  onNavigate: (hash: string) => void;
  handleStandalonePdfUpload: (kind: string, file: File | undefined) => Promise<void>;
}

export default function AgendaMoreActions({
  me = null, agenda, activeTab, loadAll, setSaveMsg, runOnce, askConfirm, onNavigate, handleStandalonePdfUpload,
}: AgendaMoreActionsProps) {
  const moreBtnRef = useRef<HTMLButtonElement>(null);
  const warnOfRental = useRentalWarning();
  const [moreOpen, setMoreOpen] = useState(false);
  const moreMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!moreOpen) return undefined;
    const onDocClick = (e: MouseEvent) => {
      // A mouse event lands on a node.
      if (moreMenuRef.current && !moreMenuRef.current.contains(e.target as Node) && !inDialog(e.target)) {
        setMoreOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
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
      className="anchor"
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
          className="agd-menu panel stack-sm"
        >
          <div className="kicker">
            PDFs &amp; Accessibility
          </div>
          <a className="btn sm align-start" href={`/api/agendas/${agenda.id}/packet.pdf?summary=1`} target="_blank" rel="noreferrer" onClick={closeMore}>View Summary PDF<span className="sr-only"> (opens in new tab)</span></a>
          <a className="btn sm align-start" href={`/api/agendas/${agenda.id}/packet.pdf?download=1`} target="_blank" rel="noreferrer" onClick={closeMore}>Download Packet PDF<span className="sr-only"> (opens in new tab)</span></a>
          {activeTab !== 'minutes' && (
            <a className="btn sm align-start" href={`/api/agendas/${agenda.id}/minutes.pdf`} target="_blank" rel="noreferrer" onClick={closeMore}>View Minutes PDF<span className="sr-only"> (opens in new tab)</span></a>
          )}
          <a className="btn sm align-start" href={`/api/agendas/${agenda.id}/minutes.pdf?download=1`} target="_blank" rel="noreferrer" onClick={closeMore}>Download Minutes PDF<span className="sr-only"> (opens in new tab)</span></a>
          <PdfComplianceButton me={me} url={`/api/agendas/${agenda.id}/packet.pdf/compliance`} title="Packet PDF" label="Check Packet Accessibility" className="btn sm align-start" />
          <PdfComplianceButton me={me} url={`/api/agendas/${agenda.id}/packet.pdf/compliance?summary=1`} title="Summary PDF" label="Check Summary Accessibility" className="btn sm align-start" />
          <PdfComplianceButton me={me} url={`/api/agendas/${agenda.id}/minutes.pdf/compliance`} title="Minutes PDF" label="Check Minutes Accessibility" className="btn sm align-start" />
          <label className="btn sm clickable align-start">
            {agenda.has_uploaded_packet ? 'Replace Uploaded Agenda PDF' : 'Upload Existing Agenda PDF'}
            <input
              type="file"
              accept={UPLOAD_TYPES.pdf}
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
              className="btn sm danger align-start"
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
          <label className="btn sm clickable align-start">
            {agenda.has_uploaded_minutes ? 'Replace Uploaded Minutes PDF' : 'Upload Existing Minutes PDF'}
            <input
              type="file"
              accept={UPLOAD_TYPES.pdf}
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
              className="btn sm danger align-start"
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
          <div className="ruled" />
          <div className="kicker">
            Reuse &amp; Templates
          </div>
          <button
            type="button"
            className="btn sm align-start"
            onClick={() => runOnce(async () => {
              closeMore();
              const cloned = await api(`/api/agendas/${agenda.id}/clone`, { method: 'POST' });
              warnOfRental(cloned);
              onNavigate(`#agendas/${cloned.id}`);
            })}
          >
            Clone Agenda
          </button>
          <button
            type="button"
            className="btn sm align-start"
            onClick={async () => {
              closeMore();
              // A prompt resolves with the typed text, or null.
              const name = (await askConfirm({
                title: 'Save as Template',
                promptLabel: 'Template name (required)',
                promptRequired: true,
                promptDefault: `${agenda.body || 'Meeting'} Template`,
                confirmLabel: 'Save Template',
              })) as string | null;
              if (!name || !name.trim()) return;
              try {
                await api(`/api/agendas/${agenda.id}/save-template`, {
                  method: 'POST', body: JSON.stringify({ name: name.trim() }),
                });
                setSaveMsg({ text: 'Template saved.', isError: false });
              } catch (err) {
                // What a failed request or upload throws is an Error.
                setSaveMsg({ text: (err as Error).message, isError: true });
              }
            }}
          >
            Save as Template
          </button>
        </div>
      )}
    </div>
  );
}
