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
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { AdoptToCodeForm, ArchiveToRecordsForm, InlineTemplateDocForm, InlineTextDocForm } from '../AgendaItemForms.jsx';
import { IMAGE_DOC_RE } from './ImageDescription.jsx';
import type { Agenda, AgendaItem, UpdateAgenda } from '../types.js';
import type useItemUpload from './useItemUpload.js';
import { UPLOAD_TYPES } from '../../../core/uploadTypes.js';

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
  return (
    <>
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
          <label htmlFor={`item-file-${item.id}`} className="small-text">Attachment file (required)</label>
          <input id={`item-file-${item.id}`} ref={fileInputRef} type="file" accept={UPLOAD_TYPES.agendaFile} aria-label={`Attachment file (required) for ${item.title}`} required onChange={(e) => setPickedImage(IMAGE_DOC_RE.test(e.target.files?.[0]?.name || ''))} />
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
        <FormError error={docErr} />
      </form>

      <div className="drop-zone">
        Drag &amp; drop PDF, Word, Excel, PowerPoint, image, or text files onto this item to attach
      </div>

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
    </>
  );
}
