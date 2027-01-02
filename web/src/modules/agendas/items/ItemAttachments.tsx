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
import FormError from '../../../core/FormError.jsx';
import { useAllBoards } from '../AllBoards.jsx';
import { AdoptToCodeForm, ArchiveToRecordsForm, InlineTemplateDocForm, InlineTextDocForm } from '../AgendaItemForms.jsx';
import AttachFileForm from './AttachFileForm.jsx';
import MoreDetails from '../MoreDetails.jsx';
import { isAgendaFinalized } from '../backlog/agendaRules.js';
import { meetingHasCome } from '../postBy.js';
import type { Agenda, AgendaItem, UpdateAgenda } from '../types.js';
import type useItemUpload from './useItemUpload.js';

interface ItemAttachmentsProps {
  agenda: Agenda;
  item: AgendaItem;
  upload: ReturnType<typeof useItemUpload>;
  /** Why files dropped on the item were refused. */
  dropError: unknown;
  onAgendaUpdated: UpdateAgenda;
}

/** Ways to add a document to an item: a file, typed text, a template, the city code, or records. */
export default function ItemAttachments({ agenda, item, upload, dropError, onAgendaUpdated }: ItemAttachmentsProps) {
  const allBoards = useAllBoards();
  const final = isAgendaFinalized(agenda);
  return (
    <>
      {(!final || item.added_late) && (
        <MoreDetails label={<>Attach a File<span className="sr-only">: {item.title}</span></>}>
          <AttachFileForm item={item} {...upload} />
          <p className="muted small-text">You can also drop files onto the item.</p>
        </MoreDetails>
      )}
      <FormError error={dropError} />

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

      {allBoards && meetingHasCome(agenda) && (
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
