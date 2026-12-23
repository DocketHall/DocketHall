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
import { AdoptToCodeForm, ArchiveToRecordsForm, InlineTemplateDocForm, InlineTextDocForm } from '../AgendaItemForms.jsx';
import { IMAGE_DOC_RE } from './ImageDescription.jsx';

/** Ways to add a document to an item: a file, typed text, a template, the city code, or records. */
export default function ItemAttachments({ agenda, item, upload, onAgendaUpdated }) {
  const {
    docTitle, setDocTitle, docErr, docAlt, setDocAlt, pickedImage, setPickedImage,
    uploading, fileInputRef, handleUploadFiles,
  } = upload;
  return (
    <>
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
  );
}
