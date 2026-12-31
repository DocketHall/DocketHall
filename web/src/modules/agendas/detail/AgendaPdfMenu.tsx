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

import React from 'react';
import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import PdfComplianceButton from '../../../core/PdfComplianceButton.jsx';
import { FileButton } from '../../../core/FileInput.jsx';
import HeaderMenu from './HeaderMenu.jsx';
import type { Dispatch, SetStateAction } from 'react';
import type { UserPayload } from '../../../core/types.js';
import type { Agenda, FormMessage } from '../types.js';

interface AgendaPdfMenuProps {
  me?: UserPayload | null;
  agenda: Agenda;
  setSaveMsg: Dispatch<SetStateAction<FormMessage>>;
  handleStandalonePdfUpload: (kind: string, file: File | undefined) => Promise<void>;
}

/** The agenda and the minutes as PDFs: read, check, or put a file of one's own in their place. */
export default function AgendaPdfMenu({ me = null, agenda, setSaveMsg, handleStandalonePdfUpload }: AgendaPdfMenuProps) {
  return (
    <HeaderMenu label="PDFs" name="Agenda PDFs">
      {(close) => (
        <>
          <a className="btn sm align-start" href={`/api/agendas/${agenda.id}/packet.pdf`} target="_blank" rel="noreferrer" onClick={close}>View Packet PDF<span className="sr-only"> (opens in new tab)</span></a>
            <a className="btn sm align-start" href={`/api/agendas/${agenda.id}/minutes.pdf`} target="_blank" rel="noreferrer" onClick={close}>View Minutes PDF<span className="sr-only"> (opens in new tab)</span></a>
          <a className="btn sm align-start" href={`/api/agendas/${agenda.id}/minutes.pdf?download=1`} target="_blank" rel="noreferrer" onClick={close}>Download Minutes PDF<span className="sr-only"> (opens in new tab)</span></a>
          <PdfComplianceButton me={me} url={`/api/agendas/${agenda.id}/packet.pdf/compliance`} title="Packet PDF" label="Check Packet Accessibility" className="btn sm align-start" />
          <PdfComplianceButton me={me} url={`/api/agendas/${agenda.id}/packet.pdf/compliance?summary=1`} title="Summary PDF" label="Check Summary Accessibility" className="btn sm align-start" />
          <PdfComplianceButton me={me} url={`/api/agendas/${agenda.id}/minutes.pdf/compliance`} title="Minutes PDF" label="Check Minutes Accessibility" className="btn sm align-start" />
          <FileButton
            className="btn sm clickable align-start"
            kind="agenda_pdf"
            onChange={async (e) => {
              const file = e.target.files?.[0];
              e.target.value = '';
              close();
              await handleStandalonePdfUpload('packet', file);
            }}
          >
            {agenda.has_uploaded_packet ? 'Replace Uploaded Agenda PDF' : 'Upload Existing Agenda PDF'}
          </FileButton>
          {agenda.has_uploaded_packet && (
            <button
              type="button"
              className="btn sm danger align-start"
              onClick={async () => {
                close();
                await api(`/api/agendas/${agenda.id}/packet-pdf`, { method: 'DELETE' });
                setSaveMsg({ text: 'Reverted to assembled agenda packet.', isError: false });
                await refresh('/api/agendas');
              }}
            >
              Revert to Assembled Agenda ({agenda.uploaded_packet_name || 'PDF'})
            </button>
          )}
          <FileButton
            className="btn sm clickable align-start"
            kind="agenda_pdf"
            onChange={async (e) => {
              const file = e.target.files?.[0];
              e.target.value = '';
              close();
              await handleStandalonePdfUpload('minutes', file);
            }}
          >
            {agenda.has_uploaded_minutes ? 'Replace Uploaded Minutes PDF' : 'Upload Existing Minutes PDF'}
          </FileButton>
          {agenda.has_uploaded_minutes && (
            <button
              type="button"
              className="btn sm danger align-start"
              onClick={async () => {
                close();
                await api(`/api/agendas/${agenda.id}/minutes-pdf`, { method: 'DELETE' });
                setSaveMsg({ text: 'Reverted to generated minutes PDF.', isError: false });
                await refresh('/api/agendas');
              }}
            >
              Revert to Generated Minutes ({agenda.uploaded_minutes_name || 'PDF'})
            </button>
          )}
        </>
      )}
    </HeaderMenu>
  );
}
