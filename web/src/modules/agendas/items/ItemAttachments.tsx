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
import RequiredMark from '../../../core/RequiredMark.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { AdoptToCodeForm, ArchiveToRecordsForm, InlineTemplateDocForm, InlineTextDocForm } from '../AgendaItemForms.jsx';
import MoreDetails from '../MoreDetails.jsx';
import { isAgendaFinalized } from '../backlog/agendaRules.js';
import { meetingHasCome } from '../postBy.js';
import { IMAGE_DOC_RE } from './ImageDescription.jsx';
import type { Agenda, AgendaItem, UpdateAgenda } from '../types.js';
import type useItemUpload from './useItemUpload.js';
import FileInput from '../../../core/FileInput.jsx';

interface ItemAttachmentsProps {
  agenda: Agenda;
  item: AgendaItem;
  upload: ReturnType<typeof useItemUpload>;
  onAgendaUpdated: UpdateAgenda;
}

/** Ways to add a document to an item: a file, typed text, a template, the city code, or records. */
export default function ItemAttachments({ agenda, item, upload, onAgendaUpdated }: ItemAttachmentsProps) {
  const {
    docTitle, setDocTitle, docErr, docAlt, setDocAlt, pickedImage, setPickedImage,
    uploading, fileInputRef, handleUploadFiles,
  } = upload;
  const final = isAgendaFinalized(agenda);
  return (
    <>
      {(!final || item.added_late) && (
        <MoreDetails label={<>Attach a File<span className="sr-only">: {item.title}</span></>}>
      <form
        className="row gap-above-sm"
        onSubmit={async (e) => {
          e.preventDefault();
          const f = fileInputRef.current?.files?.[0];
          if (!f) return;
          await handleUploadFiles([f], docTitle.trim(), pickedImage ? docAlt.trim() : '');
        }}
      >
        <div className="field field-md">
          <label className="labelled-field">
            <span>Document title (optional)</span>
            <input aria-label={`Document title (optional) for ${item.title}`} placeholder="Document title (optional — defaults to filename)" value={docTitle} onChange={(e) => setDocTitle(e.target.value)} />
          </label>
        </div>
        <div className="field">
          <label htmlFor={`item-file-${item.id}`} className="small-text">Attachment file<RequiredMark /><span className="sr-only"> for {item.title}</span></label>
          <FileInput id={`item-file-${item.id}`} ref={fileInputRef} kind="agenda_file" required onChange={(e) => setPickedImage(IMAGE_DOC_RE.test(e.target.files?.[0]?.name || ''))} />
        </div>
        {pickedImage && (
          <div className="field full-basis">
            <label htmlFor={`item-alt-${item.id}`}>Image description</label>
            <input id={`item-alt-${item.id}`} value={docAlt} maxLength={2000} placeholder="What the picture shows; needed before publishing" onChange={(e) => setDocAlt(e.target.value)} />
          </div>
        )}
        <BusyButton type="submit" className="btn sm" aria-label={`${uploading ? 'Uploading…' : 'Upload Document'}: ${item.title}`} busy={uploading}>
          {uploading ? 'Uploading…' : 'Upload Document'}
        </BusyButton>
      </form>
          <p className="muted small-text">You can also drop files onto the item.</p>
        </MoreDetails>
      )}
      <FormError error={docErr} />

      {!final && (
        <MoreDetails label={<>Write a Document Here<span className="sr-only">: {item.title}</span></>}>
      <details className="gap-above-sm">
        <summary className="small-text">
          Or add inline text / notes as a PDF document
          <span className="sr-only">: {item.title}</span>
        </summary>
        <InlineTextDocForm agendaId={agenda.id} itemId={item.id} onUploaded={onAgendaUpdated} />
      </details>

      <details className="gap-above-sm">
        <summary className="small-text strong">
          Draft Resolution / Ordinance from Template (PDF)
          <span className="sr-only">: {item.title}</span>
        </summary>
        <InlineTemplateDocForm agenda={agenda} item={item} onGenerated={onAgendaUpdated} />
      </details>

        </MoreDetails>
      )}

      {meetingHasCome(agenda) && (
        <MoreDetails label={<>After the Vote: City Code and Records<span className="sr-only">: {item.title}</span></>}>
      <details className="gap-above-sm">
        <summary className="small-text strong text-success">
          Adopt Ordinance &amp; Tag in City Code
          <span className="sr-only">: {item.title}</span>
        </summary>
        <AdoptToCodeForm agenda={agenda} item={item} onCodified={onAgendaUpdated} />
      </details>

      <details className="gap-above-sm">
        <summary className="small-text strong text-link">
          Archive to Public Records &amp; Contracts
          <span className="sr-only">: {item.title}</span>
        </summary>
        <ArchiveToRecordsForm agenda={agenda} item={item} onArchived={onAgendaUpdated} />
      </details>
        </MoreDetails>
      )}
    </>
  );
}
